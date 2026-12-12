"""
Module: gsheet_sync.py
Dong bo du lieu thuy van len Google Sheets theo KHUON MAU CO DINH 25 DONG.
Su dung xac thuc Google Service Account (service_account.json) on dinh 24/7.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Union

import gspread
from google.oauth2 import service_account

from app_paths import atomic_write_json, get_app_dir, get_data_dir
from google_auth_manager import SCOPES, SERVICE_ACCOUNT_FILENAME

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def load_config() -> Dict:
    """Doc cau hinh tu data_dir/config.json; tu tao file mac dinh neu chua co."""
    cfg_file = get_data_dir() / "config.json"
    default_cfg = {
        "spreadsheet_url": "https://docs.google.com/spreadsheets/d/1svsI6nDeHqInJ_P0wzIFCv5W1R34ZAK0udFRjKY54K8/edit?gid=0#gid=0",
        "spreadsheet_id": "1svsI6nDeHqInJ_P0wzIFCv5W1R34ZAK0udFRjKY54K8",
        "sheet_name": "daininh",
        "reservoir_id": 45,
        "reservoir_name": "Đại Ninh",
        "sync_interval_minutes": 60,
        "auto_sync_enabled": False,
        "minimize_to_tray_on_close": True,
        "start_with_windows": False,
        "notify_on_success": True,
        "notify_on_error": True,
        "notification_timeout_seconds": 10,
        "archive_sheet_name": "data_daininh",
        "output_dir": "output",
        "theme": "classic",
        "update_source": "",
        "github_token": "",
    }
    if cfg_file.is_file():
        try:
            with open(cfg_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    default_cfg.update(data)
        except Exception as e:
            print(f"[!] Khong the doc config.json (dung mac dinh): {e}")
    else:
        save_config(default_cfg)
    return default_cfg


def save_config(cfg: Dict) -> None:
    """Luu cau hinh vao data_dir/config.json theo co che Atomic File Write."""
    # @FIXED: Dung atomic_write_json + get_data_dir() tranh hong config va tranh loi quyen ghi o C
    cfg_file = get_data_dir() / "config.json"
    try:
        atomic_write_json(cfg_file, cfg, indent=2)
    except Exception as e:
        print(f"[!] Khong the luu config.json: {e}")


class GoogleSheetSync:
    HEADERS = [
        "Thời gian quan trắc",
        "Mực nước thượng lưu Htl (m)",
        "Mực nước dâng BT Hdbt (m)",
        "Mực nước chết Hc (m)",
        "Lưu lượng về hồ Qve (m³/s)",
        "Tổng lượng xả ΣQx (m³/s)",
        "Xả qua tràn Qxt (m³/s)",
        "Xả qua nhà máy Qxm (m³/s)",
        "Số cửa xả sâu",
        "Số cửa xả mặt",
    ]

    def __init__(
        self,
        spreadsheet_id: Optional[str] = None,
        sheet_name: Optional[str] = None,
        archive_sheet_name: Optional[str] = None,
        service_account_path: Optional[Union[str, Path]] = None,
        token_path: Optional[Union[str, Path]] = None,  # Giu tham so tuong thich nguoc
    ):
        cfg = load_config()
        self.spreadsheet_id = spreadsheet_id or cfg.get(
            "spreadsheet_id", "1svsI6nDeHqInJ_P0wzIFCv5W1R34ZAK0udFRjKY54K8"
        )
        self.sheet_name = sheet_name or cfg.get("sheet_name", "daininh")
        self.archive_sheet_name = archive_sheet_name or cfg.get("archive_sheet_name", "data_daininh")
        self._ws_archive = None

        # @FIXED: Go bo duong dan hardcode C:\Users\..., chuyen sang Service Account trong get_data_dir()
        sa_path = Path(service_account_path) if service_account_path else (get_data_dir() / SERVICE_ACCOUNT_FILENAME)
        if not sa_path.is_file():
            raise FileNotFoundError(
                f"Chưa tìm thấy file khóa Google Service Account ({sa_path.name}). "
                "Vui lòng vào mục Cài đặt -> Nhập file JSON Service Account."
            )

        self.service_account_path = sa_path
        self.creds = service_account.Credentials.from_service_account_file(
            str(self.service_account_path),
            scopes=SCOPES,
        )
        self.service_account_email = getattr(self.creds, "service_account_email", "")
        self.gc = gspread.authorize(self.creds)
        if hasattr(self.gc, "set_timeout"):
            try:
                self.gc.set_timeout(15)
            except Exception:
                pass
        self._sh = None
        self._ws = None

    def _open_spreadsheet(self):
        if self._sh is None:
            try:
                self._sh = self.gc.open_by_key(self.spreadsheet_id)
            except (PermissionError, gspread.exceptions.SpreadsheetNotFound) as e:
                raise PermissionError(
                    f"Không thể truy cập Google Sheet (ID: {self.spreadsheet_id}). "
                    f"Hãy chắc chắn bạn đã chia sẻ Sheet cho email Service Account "
                    f"'{self.service_account_email}' với quyền Người chỉnh sửa (Editor)."
                ) from e
            except gspread.exceptions.APIError as e:
                if "403" in str(e) or "PERMISSION_DENIED" in str(e).upper():
                    raise PermissionError(
                        f"Bị từ chối quyền truy cập Google Sheet (403). "
                        f"Hãy chia sẻ Sheet cho '{self.service_account_email}' với quyền Editor."
                    ) from e
                raise
        return self._sh

    @property
    def worksheet(self):
        if self._ws is None:
            sh = self._open_spreadsheet()
            try:
                self._ws = sh.worksheet(self.sheet_name)
            except gspread.WorksheetNotFound:
                self._ws = sh.add_worksheet(title=self.sheet_name, rows=25, cols=10)
        return self._ws

    @property
    def archive_worksheet(self):
        if self._ws_archive is None:
            sh = self._open_spreadsheet()
            try:
                self._ws_archive = sh.worksheet(self.archive_sheet_name)
            except gspread.WorksheetNotFound:
                print(f"[!] Warning: Khong tim thay sheet archive '{self.archive_sheet_name}'")
                self._ws_archive = None
        return self._ws_archive

    def ensure_fixed_template(self, date_str: Optional[str] = None):
        """
        Thiet lap va duy tri bang co dinh 25 dong chuan:
        - Dong 1: Tieu de (co dinh / freeze).
        - A2:A25: Thoi gian co dinh tu 01:00 den 24:00 cua date_str.
        - Xoa bo moi dong du thua sau dong 25.
        """
        if not date_str:
            date_str = datetime.now().strftime("%d/%m/%Y")

        ws = self.worksheet

        # 1. Kiem tra & co dinh dong 1 (freeze row 1)
        first_row = ws.row_values(1)
        if first_row != self.HEADERS:
            print("[GoogleSheet] Khoi tao dong 1 tieu de...")
            ws.update(values=[self.HEADERS], range_name="A1:J1", value_input_option="USER_ENTERED")
            try:
                ws.format(
                    "A1:J1",
                    {
                        "backgroundColor": {"red": 0.12, "green": 0.29, "blue": 0.49},
                        "textFormat": {
                            "foregroundColor": {"red": 1.0, "green": 1.0, "blue": 1.0},
                            "bold": True,
                        },
                        "horizontalAlignment": "CENTER",
                        "verticalAlignment": "MIDDLE",
                    },
                )
                ws.freeze(rows=1)
            except Exception as e:
                print(f"[!] Warning freeze row: {e}")

        # 2. Kiem tra A2:A25
        time_vals = ws.get_values("A2:A25")
        need_template_reset = False

        if len(time_vals) < 24:
            need_template_reset = True
        else:
            first_cell = time_vals[0][0] if time_vals[0] else ""
            if not first_cell.startswith(date_str) or not first_cell.endswith("01:00"):
                need_template_reset = True

        if need_template_reset:
            print(f"[GoogleSheet] Cap nhat vung thoi gian A2:A25 cho ngay {date_str} (01:00 -> 24:00)...")
            fixed_times = [[f"{date_str} {h:02d}:00"] for h in range(1, 25)]
            ws.format(
                "A2:A25",
                {
                    "numberFormat": {"type": "TEXT"},
                    "horizontalAlignment": "CENTER",
                },
            )
            ws.update(values=fixed_times, range_name="A2:A25", value_input_option="USER_ENTERED")

            # Xoa trang cac o du lieu B2:J25 khi sang ngay moi
            blank_grid = [[""] * 9 for _ in range(24)]
            ws.update(values=blank_grid, range_name="B2:J25", value_input_option="USER_ENTERED")

            # Dinh dang so
            ws.format(
                "B2:H25",
                {
                    "numberFormat": {"type": "NUMBER", "pattern": "0.00"},
                    "horizontalAlignment": "RIGHT",
                },
            )
            ws.format(
                "I2:J25",
                {
                    "numberFormat": {"type": "NUMBER", "pattern": "0"},
                    "horizontalAlignment": "CENTER",
                },
            )

        # 3. Xoa moi dong thua sau dong 25
        try:
            total_rows = len(ws.get_all_values())
            if total_rows > 25:
                ws.delete_rows(26, total_rows)
        except Exception:
            pass

    def sync_records(self, records: List[Dict], date_str: Optional[str] = None) -> int:
        """
        Dong bo du lieu vao dung vi tri o trong vung co dinh A2:J25:
        - Gio 01:00 -> Hang 2
        - ...
        - Gio 24:00 -> Hang 25
        Khong bao gio ghi them dong sau hang 25!
        """
        if not records:
            return 0

        if not date_str:
            first_t = records[0].get("gio_yeu_cau", "")
            if first_t and " " in first_t:
                date_str = first_t.split()[0]
            else:
                date_str = datetime.now().strftime("%d/%m/%Y")

        self.ensure_fixed_template(date_str)
        ws = self.worksheet

        hour_data = {}
        for item in records:
            if "error" in item and not item.get("gio_yeu_cau"):
                continue

            gio_yc = item.get("gio_yeu_cau", "").strip()
            if not gio_yc:
                continue

            m = re.search(r"(\d{1,2}):(\d{2})", gio_yc)
            if m:
                h_val = int(m.group(1))
                if h_val == 0 and not gio_yc.startswith(date_str):
                    h_val = 24
                elif h_val == 0:
                    continue

                if 1 <= h_val <= 24:
                    hour_data[h_val] = [
                        item.get("Htl", ""),
                        item.get("Hdbt", ""),
                        item.get("Hc", ""),
                        item.get("Qve", ""),
                        item.get("Qx", ""),
                        item.get("Qxt", ""),
                        item.get("Qxm", ""),
                        item.get("Ncxs", 0),
                        item.get("Ncxm", 0),
                    ]

        batch_data = []
        for h_val, row_vals in sorted(hour_data.items()):
            target_row = h_val + 1
            batch_data.append(
                {
                    "range": f"B{target_row}:J{target_row}",
                    "values": [row_vals],
                }
            )

        if batch_data:
            ws.batch_update(batch_data, value_input_option="USER_ENTERED")
        updated_count = len(batch_data)

        print(f"[GoogleSheet] [OK] Da cap nhat {updated_count} gio vao khuon mau co dinh A2:J25 ngay {date_str}.")

        # Tu dong cap nhat dong bo sang sheet luu tru ca nam data_daininh (07h, 16h, 24h)
        try:
            self.sync_to_data_archive(records, date_str)
        except Exception as e:
            print(f"[!] Warning tu dong cap nhat sang data_daininh: {e}")

        return updated_count

    def sync_to_data_archive(self, records: List[Dict], fallback_date: Optional[str] = None) -> int:
        """
        Luu tru so lieu cua cot B (Htl) va cot E (Qve) vao cac thoi diem 07:00, 16:00, 24:00
        sang sheet data_daininh:
        - 07:00 -> Cot B (Htl) & Cot E (Qve)
        - 16:00 -> Cot C (Htl) & Cot F (Qve)
        - 24:00 -> Cot D (Htl) & Cot G (Qve)
        """
        if not records:
            return 0

        ws_arc = self.archive_worksheet
        if ws_arc is None:
            return 0

        key_hours = {"07:00", "16:00", "24:00"}
        date_data = {}

        for r in records:
            if not r or "gio_yeu_cau" not in r:
                continue
            gio_yc = r["gio_yeu_cau"].strip()
            parts = gio_yc.split()
            if len(parts) != 2:
                continue
            d_str, h_str = parts[0], parts[1]

            if h_str in key_hours:
                htl = r.get("Htl")
                qve = r.get("Qve")
                if htl is not None or qve is not None:
                    if d_str not in date_data:
                        date_data[d_str] = {}
                    date_data[d_str][h_str] = (htl, qve)

        if not date_data:
            return 0

        col_dates = ws_arc.col_values(1)
        date_to_row = {}
        for idx, val in enumerate(col_dates):
            v_clean = val.strip()
            if v_clean:
                date_to_row[v_clean] = idx + 1

        batch_updates = []
        new_rows = []
        for d_str, hours_dict in date_data.items():
            row_idx = date_to_row.get(d_str)
            if not row_idx:
                new_row = [d_str, "", "", "", "", "", ""]
                if "07:00" in hours_dict:
                    htl, qve = hours_dict["07:00"]
                    new_row[1] = htl if htl is not None else ""
                    new_row[4] = qve if qve is not None else ""
                if "16:00" in hours_dict:
                    htl, qve = hours_dict["16:00"]
                    new_row[2] = htl if htl is not None else ""
                    new_row[5] = qve if qve is not None else ""
                if "24:00" in hours_dict:
                    htl, qve = hours_dict["24:00"]
                    new_row[3] = htl if htl is not None else ""
                    new_row[6] = qve if qve is not None else ""
                new_rows.append(new_row)
                continue

            if "07:00" in hours_dict:
                htl, qve = hours_dict["07:00"]
                if htl is not None:
                    batch_updates.append({"range": f"B{row_idx}", "values": [[htl]]})
                if qve is not None:
                    batch_updates.append({"range": f"E{row_idx}", "values": [[qve]]})

            if "16:00" in hours_dict:
                htl, qve = hours_dict["16:00"]
                if htl is not None:
                    batch_updates.append({"range": f"C{row_idx}", "values": [[htl]]})
                if qve is not None:
                    batch_updates.append({"range": f"F{row_idx}", "values": [[qve]]})

            if "24:00" in hours_dict:
                htl, qve = hours_dict["24:00"]
                if htl is not None:
                    batch_updates.append({"range": f"D{row_idx}", "values": [[htl]]})
                if qve is not None:
                    batch_updates.append({"range": f"G{row_idx}", "values": [[qve]]})

        if batch_updates:
            ws_arc.batch_update(batch_updates, value_input_option="USER_ENTERED")
            print(f"[GoogleSheet] [OK] Da cap nhat {len(batch_updates)} o vao sheet '{self.archive_sheet_name}'.")

        if new_rows:
            start_row = len(col_dates) + 1
            ws_arc.append_rows(new_rows, value_input_option="USER_ENTERED")
            try:
                ws_arc.format(
                    f"B{start_row}:G{start_row + len(new_rows) - 1}",
                    {"numberFormat": {"type": "NUMBER", "pattern": "0.00"}},
                )
            except Exception as e:
                print(f"[!] Warning format dong moi archive: {e}")
            print(f"[GoogleSheet] [OK] Da tao moi {len(new_rows)} dong ngay trong sheet '{self.archive_sheet_name}'.")

        new_cells = sum(1 for row in new_rows for v in row[1:] if v != "")
        return len(batch_updates) + new_cells

    def sync_daininh_sheet_to_archive(self) -> int:
        """
        Doc truc tiep du lieu hien tai tren sheet daininh (hang 8: 07h, hang 17: 16h, hang 25: 24h)
        va dong bo sang sheet data_daininh.
        """
        ws = self.worksheet
        rows = ws.get_values("A2:E25")
        if not rows:
            return 0

        target_indices = {6: "07:00", 15: "16:00", 23: "24:00"}
        records_to_sync = []

        def to_num(val):
            if val is None or val == "":
                return None
            try:
                return float(str(val).replace(",", "."))
            except ValueError:
                return None

        for idx, _h_target in target_indices.items():
            if idx < len(rows):
                r = rows[idx]
                time_str = r[0] if len(r) > 0 else ""
                htl_val = to_num(r[1]) if len(r) > 1 else None
                qve_val = to_num(r[4]) if len(r) > 4 else None

                if time_str and (htl_val is not None or qve_val is not None):
                    records_to_sync.append(
                        {
                            "gio_yeu_cau": time_str,
                            "Htl": htl_val,
                            "Qve": qve_val,
                        }
                    )

        if records_to_sync:
            return self.sync_to_data_archive(records_to_sync)
        return 0

    def backfill_archive_range(self, start_date_str: str, end_date_str: str, crawler=None) -> int:
        """
        Dien bu so lieu cac ngay trong qua khu vao sheet data_daininh (chi lay 3 moc 07:00, 16:00, 24:00).
        """
        if crawler is None:
            from crawler import DaiNinhCrawler
            crawler = DaiNinhCrawler()

        start = datetime.strptime(start_date_str, "%d/%m/%Y")
        end = datetime.strptime(end_date_str, "%d/%m/%Y")

        if start > end:
            raise ValueError("Ngay bat dau phai nho hon hoac bang ngay ket thuc!")

        curr = start
        all_records = []
        while curr <= end:
            d_str = curr.strftime("%d/%m/%Y")
            print(f"[Archive Backfill] Dang lay 3 moc gio ngay {d_str}...")
            day_records = crawler.crawl_key_hours(d_str)
            all_records.extend(day_records)
            curr += timedelta(days=1)

        if all_records:
            return self.sync_to_data_archive(all_records)
        return 0
