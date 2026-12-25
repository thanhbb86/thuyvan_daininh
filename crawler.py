"""
Module: crawler.py
Thu thap so lieu thuy van theo gio cho ho thuy dien tu Cong thong tin EVN.
Nguon: https://hochuathuydien.evn.com.vn/PageHoChuaThuyDienEmbedEVN.aspx
"""

import csv
import os
import sys
import re
import ssl
import time
import uuid
import urllib.request
import urllib.parse
from pathlib import Path
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, List, Dict, Optional, Union

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


class DaiNinhCrawler:
    """Crawler chuyen biet cho ho chua thuy dien (Mac dinh: Dai Ninh - ID: 45)"""

    BASE_URL = "https://hochuathuydien.evn.com.vn/PageHoChuaThuyDienEmbedEVN.aspx"
    DEFAULT_RESERVOIR_ID = 45
    DEFAULT_RESERVOIR_NAME = "Đại Ninh"

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
    }

    # Danh sach 10 cot chuan sau khi da LOAI BO cac cot A, C, M thua
    COLUMNS_MAP = {
        "gio_yeu_cau": "Thời gian quan trắc",
        "Htl": "Mực nước thượng lưu Htl (m)",
        "Hdbt": "Mực nước dâng BT Hdbt (m)",
        "Hc": "Mực nước chết Hc (m)",
        "Qve": "Lưu lượng về hồ Qve (m³/s)",
        "Qx": "Tổng lượng xả ΣQx (m³/s)",
        "Qxt": "Xả qua tràn Qxt (m³/s)",
        "Qxm": "Xả qua nhà máy Qxm (m³/s)",
        "Ncxs": "Số cửa xả sâu",
        "Ncxm": "Số cửa xả mặt",
    }

    def __init__(self, reservoir_id: int = 45, reservoir_name: str = "Đại Ninh", timeout: int = 12, retries: int = 3):
        self.reservoir_id = reservoir_id
        self.reservoir_name = reservoir_name
        self.timeout = timeout
        self.retries = retries
        self.ssl_context = ssl.create_default_context()
        self.ssl_context.check_hostname = False
        self.ssl_context.verify_mode = ssl.CERT_NONE

    def _parse_row(self, html_text: str, req_time_str: str) -> Optional[Dict]:
        """
        Boc tach du lieu dong cua ho chua tu HTML.
        Kiem tra xac thuc moc gio thuc te tra ve tu EVN:
        Neu EVN tra ve ban ghi cua gio khac (do lay fallback ban ghi cu khi gio yeu cau chua toi),
        se bo qua de tranh gia mao so lieu tuong lai.
        """
        rows = re.findall(r"<tr\b[^>]*>.*?</tr>", html_text, re.I | re.S)
        for r in rows:
            if self.reservoir_name in r:
                cells = re.findall(r"<(?:td|th)\b[^>]*>(.*?)</(?:td|th)>", r, re.I | re.S)
                if len(cells) < 10:
                    continue

                clean = [re.sub(r"<[^>]+>", " ", c).strip() for c in cells]
                clean = [re.sub(r"\s+", " ", c) for c in clean]

                actual_time = clean[1].strip()  # Vi du: "02/11 21:00"
                actual_hour = actual_time.split()[-1] if " " in actual_time else ""
                req_hour = req_time_str.split()[-1] if " " in req_time_str else ""

                # Neu moc gio tra ve tu EVN khong khop voi moc gio yeu cau -> Mua gio do chua dien ra
                if actual_hour and req_hour:
                    if req_hour == "24:00" and actual_hour == "00:00":
                        pass
                    elif actual_hour != req_hour:
                        return None

                def to_float(val):
                    try:
                        return float(val.replace(",", ".")) if val else None
                    except ValueError:
                        return None

                def to_int(val):
                    try:
                        return int(val) if val else 0
                    except ValueError:
                        return 0

                return {
                    "gio_yeu_cau": req_time_str,
                    "Htl": to_float(clean[2]),
                    "Hdbt": to_float(clean[3]),
                    "Hc": to_float(clean[4]),
                    "Qve": to_float(clean[5]),
                    "Qx": to_float(clean[6]),
                    "Qxt": to_float(clean[7]),
                    "Qxm": to_float(clean[8]),
                    "Ncxs": to_int(clean[9]),
                    "Ncxm": to_int(clean[10]) if len(clean) > 10 else 0,
                }
        return None

    def crawl_hour(self, date_str: str, hour_str: str) -> Optional[Dict]:
        """
        Lay so lieu tai 1 gio cu the.
        :param date_str: 'DD/MM/YYYY' (vi du: '02/11/2026')
        :param hour_str: 'HH:00' (vi du: '20:00', '24:00')
        """
        if hour_str == "24:00":
            next_day = datetime.strptime(date_str, "%d/%m/%Y") + timedelta(days=1)
            td_param = f"{next_day.strftime('%d/%m/%Y')} 00:00"
        else:
            td_param = f"{date_str} {hour_str}"

        params = {
            "td": td_param,
            "vm": "",
            "lv": "",
            "hc": str(self.reservoir_id),
        }
        url = f"{self.BASE_URL}?{urllib.parse.urlencode(params)}"

        for attempt in range(1, self.retries + 1):
            try:
                req = urllib.request.Request(url, headers=self.HEADERS)
                with urllib.request.urlopen(req, context=self.ssl_context, timeout=self.timeout) as resp:
                    html_content = resp.read().decode("utf-8", errors="replace")
                    data = self._parse_row(html_content, f"{date_str} {hour_str}")
                    if data:
                        return data
                    # Neu _parse_row tra ve None do gio chua dien ra, khong can thu lai
                    break
            except Exception as e:
                if attempt == self.retries:
                    return {
                        "gio_yeu_cau": f"{date_str} {hour_str}",
                        "Htl": None,
                        "Hdbt": None,
                        "Hc": None,
                        "Qve": None,
                        "Qx": None,
                        "Qxt": None,
                        "Qxm": None,
                        "Ncxs": 0,
                        "Ncxm": 0,
                        "error": str(e),
                    }
                time.sleep(0.8)
        return None

    def crawl_date(self, date_str: str, max_workers: int = 6) -> List[Dict]:
        """
        Cao so lieu cua mot ngay:
        - Neu la ngay HOM NAY: Chi cao tu 00:00 den gio hien tai (tranh cao gio tuong lai).
        - Neu la ngay QUA KHU: Cao tron ven 24 gio (00:00 -> 23:00).
        """
        now = datetime.now()
        is_today = (date_str == now.strftime("%d/%m/%Y"))

        if is_today:
            # Gio hien tai (vi du 21h thi chi lay tu 00h den 21h)
            max_hour = now.hour
            hours = [f"{h:02d}:00" for h in range(max_hour + 1)]
        else:
            # Ngay qua khu: cao du 24 gio + moc 24:00 (tuc 00:00 ngay ke tiep)
            hours = [f"{h:02d}:00" for h in range(24)] + ["24:00"]

        results_dict = {}

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_hour = {
                executor.submit(self.crawl_hour, date_str, h): h for h in hours
            }
            for future in as_completed(future_to_hour):
                h = future_to_hour[future]
                try:
                    res = future.result()
                    if res and res.get("Htl") is not None:
                        results_dict[h] = res
                except Exception as e:
                    pass

        # Sap xep lai theo thu tu gio
        ordered_results = [results_dict[h] for h in hours if h in results_dict]
        return ordered_results

    def crawl_date_range(self, start_date_str: str, end_date_str: str, max_workers: int = 6) -> List[Dict]:
        """Cao so lieu theo gio trong mot khoang ngay"""
        start = datetime.strptime(start_date_str, "%d/%m/%Y")
        end = datetime.strptime(end_date_str, "%d/%m/%Y")

        if start > end:
            raise ValueError("Ngay bat dau khong duoc lon hon ngay ket thuc!")

        all_results = []
        current = start
        while current <= end:
            d_str = current.strftime("%d/%m/%Y")
            print(f"[...] Dang cao du lieu ngay {d_str}...")
            day_data = self.crawl_date(d_str, max_workers=max_workers)
            all_results.extend(day_data)
            current += timedelta(days=1)

        return all_results

    def crawl_latest(self) -> Optional[Dict]:
        """
        Lay so lieu moi nhat thuc te dang duoc EVN publish.
        Truy van EVN truc tiep (khong td) de lay ban ghi gio vua duoc cap nhat.
        Co fallback thong minh sang cac gio truoc neu EVN dang cap nhat cham.
        """
        now = datetime.now()
        # 1. Thu lay ban ghi moi nhat truc tiep tu trang web EVN
        url = f"{self.BASE_URL}?hc={self.reservoir_id}"
        try:
            req = urllib.request.Request(url, headers=self.HEADERS)
            with urllib.request.urlopen(req, context=self.ssl_context, timeout=self.timeout) as resp:
                html_content = resp.read().decode("utf-8", errors="replace")
                rows = re.findall(r"<tr\b[^>]*>.*?</tr>", html_content, re.I | re.S)
                for r in rows:
                    if self.reservoir_name in r:
                        cells = re.findall(r"<(?:td|th)\b[^>]*>(.*?)</(?:td|th)>", r, re.I | re.S)
                        if len(cells) >= 10:
                            clean = [re.sub(r"<[^>]+>", " ", c).strip() for c in cells]
                            clean = [re.sub(r"\s+", " ", c) for c in clean]
                            raw_time = clean[1].strip()
                            parts = raw_time.split()
                            if len(parts) == 2:
                                d_part, h_part = parts
                                year_val = now.year
                                # @FIXED: Xu ly edge-case giao thua 31/12 -> 01/01 tranh gan nham nam tuong lai
                                try:
                                    candidate = datetime.strptime(f"{d_part}/{year_val}", "%d/%m/%Y")
                                    if candidate > now + timedelta(days=1):
                                        year_val -= 1
                                except ValueError:
                                    pass
                                full_time_str = f"{d_part}/{year_val} {h_part}"
                            else:
                                full_time_str = raw_time

                            def to_float(val):
                                try:
                                    return float(val.replace(",", ".")) if val else None
                                except ValueError:
                                    return None

                            def to_int(val):
                                try:
                                    return int(val) if val else 0
                                except ValueError:
                                    return 0

                            parsed_data = {
                                "gio_yeu_cau": full_time_str,
                                "Htl": to_float(clean[2]),
                                "Hdbt": to_float(clean[3]),
                                "Hc": to_float(clean[4]),
                                "Qve": to_float(clean[5]),
                                "Qx": to_float(clean[6]),
                                "Qxt": to_float(clean[7]),
                                "Qxm": to_float(clean[8]),
                                "Ncxs": to_int(clean[9]),
                                "Ncxm": to_int(clean[10]) if len(clean) > 10 else 0,
                            }
                            if parsed_data.get("Htl") is not None:
                                return parsed_data
        except Exception as e:
            print(f"[!] Warning crawl_latest direct: {e}")

        # 2. Fallback: Thu lay tu gio hien tai lui dan ve 3 gio truoc
        date_str = now.strftime("%d/%m/%Y")
        for delta_h in [0, 1, 2]:
            chk_time = now - timedelta(hours=delta_h)
            d_str = chk_time.strftime("%d/%m/%Y")
            h_str = f"{chk_time.hour:02d}:00"
            item = self.crawl_hour(d_str, h_str)
            if item and item.get("Htl") is not None:
                return item

        return None

    def to_dataframe(self, data: List[Dict]) -> Any:
        """Tuy chon: Chuyen doi danh sach sang pandas DataFrame (lazy import de khong keo pandas vao ban .exe)."""
        import pandas as pd  # Lazy import

        df = pd.DataFrame(data)
        cols = [c for c in self.COLUMNS_MAP.keys() if c in df.columns]
        return df[cols].rename(columns=self.COLUMNS_MAP)

    def _records_to_table(self, data: Any) -> tuple[List[str], List[List[Any]]]:
        """Chuan hoa List[Dict] (hoac DataFrame) thanh (headers, rows) 10 cot chuan khong can pandas."""
        if isinstance(data, list):
            keys = list(self.COLUMNS_MAP.keys())
            headers = [self.COLUMNS_MAP[k] for k in keys]
            rows = [[item.get(k, "") if item.get(k) is not None else "" for k in keys] for item in data]
            return headers, rows
        # Tuong thich nguoc neu caller truyen pandas DataFrame
        if hasattr(data, "columns") and hasattr(data, "values"):
            headers = [str(c) for c in data.columns]
            rows = [[("" if v is None else v) for v in row] for row in data.values.tolist()]
            return headers, rows
        return list(self.COLUMNS_MAP.values()), []

    def crawl_key_hours(self, date_str: str, hours: Optional[List[str]] = None) -> List[Dict]:
        """
        Cao cac moc gio quan trong (mac dinh: ['07:00', '16:00', '24:00']).
        Dung ThreadPoolExecutor de lay cuc nhanh song song.
        """
        if hours is None:
            hours = ["07:00", "16:00", "24:00"]

        now = datetime.now()
        is_today = (date_str == now.strftime("%d/%m/%Y"))

        valid_hours = []
        for h in hours:
            if is_today:
                h_val = int(h.split(":")[0])
                if h_val == 24 and now.hour < 24:
                    continue
                if h_val > now.hour and h_val != 24:
                    continue
            valid_hours.append(h)

        results = {}
        with ThreadPoolExecutor(max_workers=3) as executor:
            future_to_h = {executor.submit(self.crawl_hour, date_str, h): h for h in valid_hours}
            for fut in as_completed(future_to_h):
                h = future_to_h[fut]
                try:
                    res = fut.result()
                    if res and res.get("Htl") is not None:
                        results[h] = res
                except Exception:
                    pass

        return [results[h] for h in valid_hours if h in results]

    def export_excel(self, data: Union[List[Dict], Any], output_path: Union[str, Path]):
        """Xuat file Excel 10 cot chuan dep mat bang openpyxl thuan (khong can pandas/numpy, Atomic File Write)."""
        # @FIXED: Dung openpyxl thuan + pathlib.Path + ghi nguyen tu (.tmp -> os.replace), loai bo phu thuoc pandas/numpy
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

        out_path = Path(output_path).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        headers, rows = self._records_to_table(data)

        tmp_path = out_path.with_name(f".{out_path.stem}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp.xlsx")
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "ThuyVan"

            header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
            header_fill = PatternFill(start_color="1F497D", end_color="1F497D", fill_type="solid")
            align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
            align_right = Alignment(horizontal="right", vertical="center")
            border_thin = Side(border_style="thin", color="D9D9D9")
            cell_border = Border(left=border_thin, right=border_thin, top=border_thin, bottom=border_thin)

            ws.append(headers)
            ws.row_dimensions[1].height = 28
            for col_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=1, column=col_idx)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = align_center

            for r_offset, row_vals in enumerate(rows, start=2):
                ws.append(row_vals)
                ws.row_dimensions[r_offset].height = 20
                for col_idx in range(1, len(headers) + 1):
                    cell = ws.cell(row=r_offset, column=col_idx)
                    cell.border = cell_border
                    if col_idx == 1:
                        cell.alignment = align_center
                    else:
                        cell.alignment = align_right

            for col in ws.columns:
                max_len = max((len(str(cell.value or "")) for cell in col), default=10)
                col_letter = col[0].column_letter
                ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

            wb.save(tmp_path)
            wb.close()
            os.replace(tmp_path, out_path)
            print(f"[OK] Da xuat file Excel (10 cot): {out_path}")
        except Exception:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise

    def export_csv(self, data: Union[List[Dict], Any], output_path: Union[str, Path]):
        """Xuat file CSV 10 cot chuan UTF-8 BOM bang thu vien csv tich hop (Atomic File Write)."""
        # @FIXED: Dung csv thuan + pathlib.Path + ghi nguyen tu (.tmp -> os.replace) voi encoding utf-8-sig
        out_path = Path(output_path).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        headers, rows = self._records_to_table(data)

        tmp_path = out_path.with_name(f".{out_path.stem}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp.csv")
        try:
            with open(tmp_path, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(headers)
                writer.writerows(rows)
            os.replace(tmp_path, out_path)
            print(f"[OK] Da xuat file CSV (10 cot): {out_path}")
        except Exception:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise
