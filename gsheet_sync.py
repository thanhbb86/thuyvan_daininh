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
from typing import Any, Dict, List, Optional, Tuple, Union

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
        "tdvn_sheet_name": "daininh_thuydienvn",
        "tdvn_enabled": True,
        "tdvn_uuid": "401a1c7d-54f7-4c18-a50f-8bd9439d0388",
        "tdvn_username": "",
        "tdvn_password": "",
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

    DAILY_HEADERS = HEADERS + ["Nguồn"]

    TDVN_HEADERS = [
        "Thời gian quan trắc",
        "Mực nước thượng lưu Htl (m)",
        "Mực nước dâng BT Hdbt (m)",
        "Mực nước chết Hc (m)",
        "Lưu lượng về hồ Qve (m³/s)",
        "Dung tích hồ (tr.m³)",
        "Lượng mưa (mm)",
    ]

    TDVN_FIXED_HOURS = ("01:00", "07:00", "13:00", "19:00")

    SOURCE_TAG_RANK = {
        "EVN": 6,
        "TDVN": 4,
        "TDVN 13h": 2,
        "TDVN 01h+1": 2,
    }

    def __init__(
        self,
        spreadsheet_id: Optional[str] = None,
        sheet_name: Optional[str] = None,
        archive_sheet_name: Optional[str] = None,
        tdvn_sheet_name: Optional[str] = None,
        service_account_path: Optional[Union[str, Path]] = None,
        token_path: Optional[Union[str, Path]] = None,  # Giu tham so tuong thich nguoc
    ):
        cfg = load_config()
        self.spreadsheet_id = spreadsheet_id or cfg.get(
            "spreadsheet_id", "1svsI6nDeHqInJ_P0wzIFCv5W1R34ZAK0udFRjKY54K8"
        )
        self.sheet_name = sheet_name or cfg.get("sheet_name", "daininh")
        self.archive_sheet_name = archive_sheet_name or cfg.get("archive_sheet_name", "data_daininh")
        self.tdvn_sheet_name = tdvn_sheet_name or cfg.get("tdvn_sheet_name", "daininh_thuydienvn")
        self._ws_archive = None
        self._ws_tdvn = None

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
                self._ws = sh.add_worksheet(title=self.sheet_name, rows=25, cols=11)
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

    @property
    def tdvn_worksheet(self):
        if self._ws_tdvn is None:
            sh = self._open_spreadsheet()
            try:
                self._ws_tdvn = sh.worksheet(self.tdvn_sheet_name)
            except gspread.WorksheetNotFound:
                self._ws_tdvn = sh.add_worksheet(title=self.tdvn_sheet_name, rows=5, cols=7)
        return self._ws_tdvn

    def _ensure_25row_template(self, ws, date_str: Optional[str] = None, header_rgb: Optional[Dict[str, float]] = None):
        """Thiet lap va duy tri bang co dinh 25 dong chuan (A1:K1 freeze voi cot K = 'Nguon', A2:A25 01:00 -> 24:00)."""
        if not date_str:
            date_str = datetime.now().strftime("%d/%m/%Y")

        bg_color = header_rgb or {"red": 0.12, "green": 0.29, "blue": 0.49}

        # Dam bao cot K (11 cot) ton tai tren sheet ngay
        try:
            if ws.col_count < 11:
                ws.add_cols(11 - ws.col_count)
        except Exception as e:
            print(f"[!] Warning mo rong cot K cho '{ws.title}': {e}")

        # 1. Kiem tra & co dinh dong 1 (freeze row 1)
        first_row = ws.row_values(1)
        if first_row[:11] != self.DAILY_HEADERS:
            print(f"[GoogleSheet] Khoi tao dong 1 tieu de A1:K1 cho '{ws.title}'...")
            ws.update(values=[self.DAILY_HEADERS], range_name="A1:K1", value_input_option="USER_ENTERED")
            try:
                ws.format(
                    "A1:K1",
                    {
                        "backgroundColor": bg_color,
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
                print(f"[!] Warning freeze row '{ws.title}': {e}")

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
            print(f"[GoogleSheet] Cap nhat vung thoi gian A2:A25 tren '{ws.title}' cho ngay {date_str}...")
            fixed_times = [[f"{date_str} {h:02d}:00"] for h in range(1, 25)]
            ws.format(
                "A2:A25",
                {
                    "numberFormat": {"type": "TEXT"},
                    "horizontalAlignment": "CENTER",
                },
            )
            ws.update(values=fixed_times, range_name="A2:A25", value_input_option="USER_ENTERED")

            # Xoa trang cac o du lieu B2:K25 khi sang ngay moi (gom ca cot K = Nguon)
            blank_grid = [[""] * 10 for _ in range(24)]
            ws.update(values=blank_grid, range_name="B2:K25", value_input_option="USER_ENTERED")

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
            ws.format(
                "K2:K25",
                {
                    "numberFormat": {"type": "TEXT"},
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

    def ensure_fixed_template(self, date_str: Optional[str] = None):
        """Thiet lap va duy tri bang co dinh 25 dong chuan cho sheet chinh daininh."""
        self._ensure_25row_template(self.worksheet, date_str=date_str)

    def _sync_25row_records(
        self,
        ws,
        records: List[Dict],
        date_str: Optional[str] = None,
        header_rgb: Optional[Dict[str, float]] = None,
    ) -> int:
        if not records:
            return 0

        if not date_str:
            first_t = records[0].get("gio_yeu_cau", "")
            if first_t and " " in first_t:
                date_str = first_t.split()[0]
            else:
                date_str = datetime.now().strftime("%d/%m/%Y")

        self._ensure_25row_template(ws, date_str=date_str, header_rgb=header_rgb)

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
                        "" if item.get("Htl") is None else item.get("Htl"),
                        "" if item.get("Hdbt") is None else item.get("Hdbt"),
                        "" if item.get("Hc") is None else item.get("Hc"),
                        "" if item.get("Qve") is None else item.get("Qve"),
                        "" if item.get("Qx") is None else item.get("Qx"),
                        "" if item.get("Qxt") is None else item.get("Qxt"),
                        "" if item.get("Qxm") is None else item.get("Qxm"),
                        item.get("Ncxs", 0),
                        item.get("Ncxm", 0),
                        "EVN",
                    ]

        batch_data = []
        for h_val, row_vals in sorted(hour_data.items()):
            target_row = h_val + 1
            batch_data.append(
                {
                    "range": f"B{target_row}:K{target_row}",
                    "values": [row_vals],
                }
            )

        if batch_data:
            ws.batch_update(batch_data, value_input_option="USER_ENTERED")
        updated_count = len(batch_data)
        print(f"[GoogleSheet] [OK] Da cap nhat {updated_count} gio vao '{ws.title}' ngay {date_str}.")
        return updated_count

    def sync_records(self, records: List[Dict], date_str: Optional[str] = None, sync_archive: bool = True) -> int:
        """
        Dong bo du lieu EVN vao sheet chinh daininh (vung co dinh A2:K25).
        Dat sync_archive=False khi goi tu bo dieu phoi 2 nguon (merge_and_sync_archive).
        """
        updated_count = self._sync_25row_records(self.worksheet, records, date_str=date_str)
        if updated_count and sync_archive:
            try:
                self.sync_to_data_archive(records, date_str)
            except Exception as e:
                print(f"[!] Warning tu dong cap nhat sang data_daininh: {e}")
        return updated_count

    def sync_daily_with_fallback(
        self,
        evn_records: Optional[List[Dict]] = None,
        tdvn_records: Optional[List[Dict]] = None,
        tdvn_next_01h: Optional[Dict] = None,
        date_str: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Dong bo sheet daininh (25 dong, A:J giu nguyen + cot K = 'Nguon') theo uu tien EVN -> TDVN:
        - Luon dam bao template A2:A25 dung ngay date_str (ke ca khi EVN/TDVN trong -> khong lech ngay).
        - Bu theo tung moc gio bi trong; KHONG BAO GIO ha cap dong da co EVN (dong cu co B:E nhung cot K trong -> coi la EVN).
        - Khi EVN co so lai -> tu nang cap de len dong TDVN (B:J + K='EVN').
        - Anh xa TDVN: 01/07/13/19 -> 'TDVN'; 16:00 <- TDVN 13:00 -> 'TDVN 13h'; 24:00 <- TDVN 01:00 D+1 -> 'TDVN 01h+1'.
        - Ghi bu TDVN chi ghi B:E (Htl, Hdbt, Hc, Qve), de trong '' cac cot F:J.
        """
        d_str = date_str or datetime.now().strftime("%d/%m/%Y")
        ws = self.worksheet
        self._ensure_25row_template(ws, date_str=d_str)

        def _has_val(item: Optional[Dict]) -> bool:
            return bool(item and (item.get("Htl") is not None or item.get("Qve") is not None))

        def _evn_row_bj(item: Dict) -> List[Any]:
            return [
                "" if item.get("Htl") is None else item.get("Htl"),
                "" if item.get("Hdbt") is None else item.get("Hdbt"),
                "" if item.get("Hc") is None else item.get("Hc"),
                "" if item.get("Qve") is None else item.get("Qve"),
                "" if item.get("Qx") is None else item.get("Qx"),
                "" if item.get("Qxt") is None else item.get("Qxt"),
                "" if item.get("Qxm") is None else item.get("Qxm"),
                item.get("Ncxs", 0),
                item.get("Ncxm", 0),
            ]

        def _tdvn_row_bj(item: Dict) -> List[Any]:
            # Chi ghi B:E (Htl, Hdbt, Hc, Qve), de trong '' F:J tranh hieu nham la 0
            return [
                "" if item.get("Htl") is None else item.get("Htl"),
                "" if item.get("Hdbt") is None else item.get("Hdbt"),
                "" if item.get("Hc") is None else item.get("Hc"),
                "" if item.get("Qve") is None else item.get("Qve"),
                "",
                "",
                "",
                "",
                "",
            ]

        evn_by_hour: Dict[int, Tuple[List[Any], str, int]] = {}
        for item in evn_records or []:
            if not _has_val(item):
                continue
            gio_yc = str(item.get("gio_yeu_cau") or "").strip()
            if not gio_yc:
                continue
            m = re.search(r"(\d{1,2}):(\d{2})", gio_yc)
            if not m:
                continue
            h_val = int(m.group(1))
            if h_val == 0 and not gio_yc.startswith(d_str):
                h_val = 24
            elif h_val == 0:
                continue
            if 1 <= h_val <= 24:
                evn_by_hour[h_val] = (_evn_row_bj(item), "EVN", self.SOURCE_TAG_RANK["EVN"])

        tdvn_by_hour: Dict[int, Tuple[List[Any], str, int]] = {}
        for item in tdvn_records or []:
            if not _has_val(item):
                continue
            gio_yc = str(item.get("gio_yeu_cau") or "").strip()
            if not gio_yc.startswith(f"{d_str} "):
                continue
            hh = gio_yc.split()[-1]
            if hh in self.TDVN_FIXED_HOURS:
                h_num = int(hh.split(":")[0])
                tdvn_by_hour[h_num] = (_tdvn_row_bj(item), "TDVN", self.SOURCE_TAG_RANK["TDVN"])
                if hh == "13:00":
                    tdvn_by_hour[16] = (_tdvn_row_bj(item), "TDVN 13h", self.SOURCE_TAG_RANK["TDVN 13h"])

        if _has_val(tdvn_next_01h):
            tdvn_by_hour[24] = (_tdvn_row_bj(tdvn_next_01h), "TDVN 01h+1", self.SOURCE_TAG_RANK["TDVN 01h+1"])

        target_by_hour: Dict[int, Tuple[List[Any], str, int]] = {}
        for h in range(1, 25):
            if h in evn_by_hour:
                target_by_hour[h] = evn_by_hour[h]
            elif h in tdvn_by_hour:
                target_by_hour[h] = tdvn_by_hour[h]

        if not target_by_hour:
            return {"updated_rows": 0, "evn_rows": 0, "tdvn_rows": 0}

        existing_rows = ws.get_values("B2:K25")
        batch_data = []
        evn_written = 0
        tdvn_written = 0

        for h_val, (vals_bj, tag, rank) in sorted(target_by_hour.items()):
            row_i = h_val - 1
            cur = existing_rows[row_i] if row_i < len(existing_rows) else []
            has_existing_be = any(str(cur[c]).strip() != "" for c in range(min(4, len(cur))))
            cur_tag = str(cur[9]).strip() if len(cur) > 9 else ""

            if has_existing_be:
                # Dong cu co B:E nhung cot K trong -> coi la EVN (rank 6), tuyet doi khong ha cap
                cur_rank = self.SOURCE_TAG_RANK.get(cur_tag, 6) if cur_tag else 6
                if rank < cur_rank:
                    continue

            target_row = h_val + 1
            batch_data.append(
                {
                    "range": f"B{target_row}:K{target_row}",
                    "values": [vals_bj + [tag]],
                }
            )
            if tag == "EVN":
                evn_written += 1
            else:
                tdvn_written += 1

        if batch_data:
            ws.batch_update(batch_data, value_input_option="USER_ENTERED")
            print(
                f"[GoogleSheet] [OK] Da dong bo '{ws.title}' ngay {d_str}: "
                f"EVN={evn_written} gio, TDVN bu={tdvn_written} gio."
            )

        return {
            "updated_rows": len(batch_data),
            "evn_rows": evn_written,
            "tdvn_rows": tdvn_written,
        }

    def ensure_tdvn_template(self, date_str: Optional[str] = None):
        """Thiet lap va duy tri bang 5 dong chuan tren daininh_thuydienvn (A1:G1 freeze, A2:A5 = 01/07/13/19)."""
        if not date_str:
            date_str = datetime.now().strftime("%d/%m/%Y")
        ws = self.tdvn_worksheet

        first_row = ws.row_values(1)
        if first_row != self.TDVN_HEADERS:
            print(f"[GoogleSheet] Khoi tao dong 1 tieu de cho '{ws.title}'...")
            ws.update(values=[self.TDVN_HEADERS], range_name="A1:G1", value_input_option="USER_ENTERED")
            try:
                ws.format(
                    "A1:G1",
                    {
                        "backgroundColor": {"red": 0.35, "green": 0.24, "blue": 0.52},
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
                print(f"[!] Warning freeze row '{ws.title}': {e}")

        time_vals = ws.get_values("A2:A5")
        need_reset = len(time_vals) < 4
        if not need_reset:
            first_cell = time_vals[0][0] if time_vals[0] else ""
            if not first_cell.startswith(date_str) or not first_cell.endswith("01:00"):
                need_reset = True

        if need_reset:
            fixed_times = [[f"{date_str} {hh}"] for hh in self.TDVN_FIXED_HOURS]
            ws.format("A2:A5", {"numberFormat": {"type": "TEXT"}, "horizontalAlignment": "CENTER"})
            ws.update(values=fixed_times, range_name="A2:A5", value_input_option="USER_ENTERED")
            blank_grid = [[""] * 6 for _ in range(4)]
            ws.update(values=blank_grid, range_name="B2:G5", value_input_option="USER_ENTERED")
            ws.format("B2:G5", {"numberFormat": {"type": "NUMBER", "pattern": "0.00"}, "horizontalAlignment": "RIGHT"})

        try:
            total_rows = len(ws.get_all_values())
            if total_rows > 5:
                ws.delete_rows(6, total_rows)
        except Exception:
            pass

    def sync_thuydienvn_records(self, records: List[Dict], date_str: Optional[str] = None) -> int:
        """Dong bo 4 moc thuc (01:00, 07:00, 13:00, 19:00) tu thuydienvietnam.vn vao sheet daininh_thuydienvn."""
        d_str = date_str or datetime.now().strftime("%d/%m/%Y")
        self.ensure_tdvn_template(d_str)
        if not records:
            return 0

        hour_to_row = {"01:00": 2, "07:00": 3, "13:00": 4, "19:00": 5}
        batch_data = []
        for item in records:
            gio = str(item.get("gio_yeu_cau") or "").strip()
            if not gio.startswith(f"{d_str} "):
                continue
            hh = gio.split()[-1]
            target_row = hour_to_row.get(hh)
            if not target_row:
                continue
            row_vals = [
                "" if item.get("Htl") is None else item.get("Htl"),
                "" if item.get("Hdbt") is None else item.get("Hdbt"),
                "" if item.get("Hc") is None else item.get("Hc"),
                "" if item.get("Qve") is None else item.get("Qve"),
                "" if item.get("DungTich") is None else item.get("DungTich"),
                "" if item.get("LuongMua") is None else item.get("LuongMua"),
            ]
            batch_data.append({"range": f"B{target_row}:G{target_row}", "values": [row_vals]})

        if batch_data:
            self.tdvn_worksheet.batch_update(batch_data, value_input_option="USER_ENTERED")
        print(f"[GoogleSheet] [OK] Da cap nhat {len(batch_data)} moc vao '{self.tdvn_sheet_name}' ngay {d_str}.")
        return len(batch_data)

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
        kem cot K ('Nguon') va dong bo sang sheet data_daininh (bao toan nhan nguon cot I, khong dung cot H).
        """
        ws = self.worksheet
        rows = ws.get_values("A2:K25")
        if not rows:
            return 0

        target_indices = {6: "07:00", 15: "16:00", 23: "24:00"}

        def to_num(val):
            if val is None or val == "":
                return None
            try:
                return float(str(val).replace(",", "."))
            except ValueError:
                return None

        chosen_by_date: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for idx, slot_hh in target_indices.items():
            if idx >= len(rows):
                continue
            r = rows[idx]
            time_str = str(r[0]).strip() if len(r) > 0 else ""
            htl_val = to_num(r[1]) if len(r) > 1 else None
            qve_val = to_num(r[4]) if len(r) > 4 else None
            src_tag = str(r[10]).strip() if len(r) > 10 else ""
            if not src_tag:
                src_tag = "EVN"

            if time_str and (htl_val is not None or qve_val is not None):
                parts = time_str.split()
                if len(parts) >= 1:
                    d_str = parts[0]
                    chosen_by_date.setdefault(d_str, {})[slot_hh] = {
                        "Htl": htl_val,
                        "Qve": qve_val,
                        "tag": src_tag,
                        "rank": self.SOURCE_TAG_RANK.get(src_tag, 6),
                    }

        total_updated = 0
        for d_str, chosen in chosen_by_date.items():
            res = self._write_chosen_slots_to_archive(d_str, chosen)
            total_updated += int(res.get("updated_cells", 0))
        return total_updated

    @classmethod
    def _parse_source_note(cls, note_str: str) -> Dict[str, str]:
        """Parse cot I (VD: '07h:EVN | 16h:TDVN 13h | 24h:TDVN 01h+1') -> {'07:00': 'EVN', ...}."""
        res: Dict[str, str] = {}
        if not note_str:
            return res
        for part in str(note_str).split("|"):
            p = part.strip()
            m = re.match(r"^(07|16|24)h\s*:\s*(.+)$", p, re.I)
            if m:
                res[f"{m.group(1)}:00"] = m.group(2).strip()
        return res

    @classmethod
    def _format_source_note(cls, tags: Dict[str, str]) -> str:
        parts = []
        for hh, lbl in (("07:00", "07h"), ("16:00", "16h"), ("24:00", "24h")):
            val = (tags.get(hh) or "").strip()
            if val:
                parts.append(f"{lbl}:{val}")
        return " | ".join(parts)

    @classmethod
    def resolve_archive_day_slots(
        cls,
        date_str: str,
        evn_records: Optional[List[Dict]] = None,
        tdvn_records: Optional[List[Dict]] = None,
        tdvn_next_01h: Optional[Dict] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Chon du lieu tot nhat cho 3 moc (07:00, 16:00, 24:00) cua date_str theo dung thu tu uu tien:
          - 07:00: EVN 07:00 (6) > TDVN 07:00 (4)
          - 16:00: EVN 16:00 (6) > TDVN 13:00 (2)
          - 24:00: EVN 24:00 (6) > TDVN 01:00 D+1 (2)
        """
        def _index_by_hour(recs: Optional[List[Dict]]) -> Dict[str, Dict]:
            idx: Dict[str, Dict] = {}
            for r in recs or []:
                if not r:
                    continue
                if r.get("Htl") is None and r.get("Qve") is None:
                    continue
                gio = str(r.get("gio_yeu_cau") or "").strip()
                parts = gio.split()
                if len(parts) == 2 and parts[0] == date_str:
                    idx[parts[1]] = r
            return idx

        def _valid_rec(rec: Optional[Dict]) -> Optional[Dict]:
            if rec and (rec.get("Htl") is not None or rec.get("Qve") is not None):
                return rec
            return None

        evn_map = _index_by_hour(evn_records)
        tdvn_map = _index_by_hour(tdvn_records)

        candidates = {
            "07:00": [
                (evn_map.get("07:00"), "EVN"),
                (tdvn_map.get("07:00"), "TDVN"),
            ],
            "16:00": [
                (evn_map.get("16:00"), "EVN"),
                (tdvn_map.get("13:00"), "TDVN 13h"),
            ],
            "24:00": [
                (evn_map.get("24:00"), "EVN"),
                (_valid_rec(tdvn_next_01h), "TDVN 01h+1"),
            ],
        }

        chosen: Dict[str, Dict[str, Any]] = {}
        for slot, opts in candidates.items():
            for rec, tag in opts:
                if rec is not None:
                    chosen[slot] = {
                        "Htl": rec.get("Htl"),
                        "Qve": rec.get("Qve"),
                        "tag": tag,
                        "rank": cls.SOURCE_TAG_RANK.get(tag, 1),
                    }
                    break
        return chosen

    def merge_and_sync_archive(
        self,
        date_str: str,
        evn_records: Optional[List[Dict]] = None,
        tdvn_records: Optional[List[Dict]] = None,
        tdvn_next_01h: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        """
        Tong hop 2 nguon vao sheet data_daininh:
        - Giu nguyen A:G, TUYET DOI KHONG DUNG COT H.
        - Ghi chu nguon vao cot I (VD: '07h:TDVN | 16h:TDVN 13h | 24h:TDVN 01h+1').
        - Chi nang cap hoac lam moi cung bac uu tien (EVN > TDVN), khong bao gio ha cap so EVN da co.
        """
        chosen = self.resolve_archive_day_slots(
            date_str=date_str,
            evn_records=evn_records,
            tdvn_records=tdvn_records,
            tdvn_next_01h=tdvn_next_01h,
        )
        return self._write_chosen_slots_to_archive(date_str, chosen)

    def _write_chosen_slots_to_archive(
        self,
        date_str: str,
        chosen: Dict[str, Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Ghi cac moc da chon vao sheet data_daininh (giu A:G, KHONG DUNG cot H, ghi nhan nguon cot I, chong ha cap)."""
        if not chosen:
            return {"updated_cells": 0, "slots": {}, "note": ""}

        ws_arc = self.archive_worksheet
        if ws_arc is None:
            return {"updated_cells": 0, "slots": chosen, "note": ""}

        # Dam bao cot I ton tai va co tieu de 'Ghi chu nguon' (khong dung cot H!)
        try:
            if ws_arc.col_count < 9:
                ws_arc.add_cols(9 - ws_arc.col_count)
            i1_val = ws_arc.acell("I1").value
            if not i1_val or not str(i1_val).strip():
                ws_arc.update(values=[["Ghi chú nguồn"]], range_name="I1", value_input_option="USER_ENTERED")
        except Exception as e:
            print(f"[!] Warning kiem tra tieu de cot I '{self.archive_sheet_name}': {e}")

        col_dates = ws_arc.col_values(1)
        row_idx = None
        for idx, val in enumerate(col_dates):
            if val.strip() == date_str:
                row_idx = idx + 1
                break

        slot_cols = {
            "07:00": ("B", "E", 1, 4),
            "16:00": ("C", "F", 2, 5),
            "24:00": ("D", "G", 3, 6),
        }

        if row_idx is None:
            # Tao dong moi A:G (KHONG cham cot H), roi ghi rieng o cot I
            new_row = [date_str, "", "", "", "", "", ""]
            final_tags: Dict[str, str] = {}
            for slot, info in chosen.items():
                _, _, idx_h, idx_q = slot_cols[slot]
                if info["Htl"] is not None:
                    new_row[idx_h] = info["Htl"]
                if info["Qve"] is not None:
                    new_row[idx_q] = info["Qve"]
                final_tags[slot] = info["tag"]

            start_row = len(col_dates) + 1
            ws_arc.append_rows([new_row], value_input_option="USER_ENTERED")
            note_str = self._format_source_note(final_tags)
            try:
                ws_arc.format(
                    f"B{start_row}:G{start_row}",
                    {"numberFormat": {"type": "NUMBER", "pattern": "0.00"}},
                )
            except Exception:
                pass
            if note_str:
                ws_arc.update(values=[[note_str]], range_name=f"I{start_row}", value_input_option="USER_ENTERED")

            new_cells = sum(1 for v in new_row[1:] if v != "")
            print(f"[GoogleSheet] [OK] Da tao dong moi ngay {date_str} trong '{self.archive_sheet_name}' ({note_str}).")
            return {"updated_cells": new_cells, "slots": chosen, "note": note_str}

        # Dong da ton tai -> doc A..G va I (bo qua H) de quyet dinh nang cap an toan
        existing_ag = ws_arc.get_values(f"A{row_idx}:G{row_idx}")
        row_ag = existing_ag[0] if existing_ag else []
        existing_i_vals = ws_arc.get_values(f"I{row_idx}")
        existing_note = existing_i_vals[0][0] if (existing_i_vals and existing_i_vals[0]) else ""
        existing_tags = self._parse_source_note(existing_note)

        batch_updates = []
        final_tags = dict(existing_tags)

        for slot, info in chosen.items():
            col_h, col_q, idx_h, idx_q = slot_cols[slot]
            cur_h = row_ag[idx_h].strip() if idx_h < len(row_ag) else ""
            cur_q = row_ag[idx_q].strip() if idx_q < len(row_ag) else ""
            has_existing_val = bool(cur_h or cur_q)

            if has_existing_val:
                cur_tag = existing_tags.get(slot)
                # Neu da co so nhung chua co tag o cot I -> coi la du lieu EVN cu (rank 6), khong ha cap
                cur_rank = self.SOURCE_TAG_RANK.get(cur_tag, 6) if cur_tag else 6
                if info["rank"] < cur_rank:
                    continue

            wrote_slot = False
            if info["Htl"] is not None:
                batch_updates.append({"range": f"{col_h}{row_idx}", "values": [[info["Htl"]]]})
                wrote_slot = True
            if info["Qve"] is not None:
                batch_updates.append({"range": f"{col_q}{row_idx}", "values": [[info["Qve"]]]})
                wrote_slot = True

            if wrote_slot:
                final_tags[slot] = info["tag"]

        note_str = self._format_source_note(final_tags)
        if batch_updates:
            if note_str and note_str != existing_note:
                batch_updates.append({"range": f"I{row_idx}", "values": [[note_str]]})
            ws_arc.batch_update(batch_updates, value_input_option="USER_ENTERED")
            print(f"[GoogleSheet] [OK] Da cap nhat {len(batch_updates)} o ngay {date_str} vao '{self.archive_sheet_name}' ({note_str}).")

        return {"updated_cells": len(batch_updates), "slots": chosen, "note": note_str}

    def backfill_archive_range(
        self,
        start_date_str: str,
        end_date_str: str,
        crawler=None,
        tdvn_crawler=None,
    ) -> int:
        """
        Dien bu so lieu cac ngay trong qua khu vao sheet data_daininh (07:00, 16:00, 24:00).
        Ho tro fallback 2 nguon (EVN -> TDVN) + ghi chu nguon o cot I, khong dung cot H.
        """
        if crawler is None:
            from crawler import DaiNinhCrawler
            crawler = DaiNinhCrawler()

        start = datetime.strptime(start_date_str, "%d/%m/%Y")
        end = datetime.strptime(end_date_str, "%d/%m/%Y")

        if start > end:
            raise ValueError("Ngay bat dau phai nho hon hoac bang ngay ket thuc!")

        # Tai truoc TDVN ca khoang ngay (cong them 1 ngay de lay 01:00 D+1 cho ngay cuoi) trong 1 lan goi
        tdvn_by_date: Dict[str, List[Dict]] = {}
        tdvn_01h_by_date: Dict[str, Dict] = {}
        if tdvn_crawler is not None and tdvn_crawler.is_configured():
            end_plus_1 = (end + timedelta(days=1)).strftime("%d/%m/%Y")
            td_res = tdvn_crawler.crawl_range(start_date_str, end_plus_1)
            for rec in td_res.get("records") or []:
                gio = str(rec.get("gio_yeu_cau") or "")
                parts = gio.split()
                if len(parts) == 2:
                    tdvn_by_date.setdefault(parts[0], []).append(rec)
                    if parts[1] == "01:00":
                        tdvn_01h_by_date[parts[0]] = rec

        curr = start
        total_cells = 0
        while curr <= end:
            d_str = curr.strftime("%d/%m/%Y")
            next_str = (curr + timedelta(days=1)).strftime("%d/%m/%Y")
            print(f"[Archive Backfill] Dang lay 3 moc gio ngay {d_str}...")
            evn_records = crawler.crawl_key_hours(d_str)

            res = self.merge_and_sync_archive(
                date_str=d_str,
                evn_records=evn_records,
                tdvn_records=tdvn_by_date.get(d_str),
                tdvn_next_01h=tdvn_01h_by_date.get(next_str),
            )
            total_cells += int(res.get("updated_cells", 0))
            curr += timedelta(days=1)

        return total_cells
