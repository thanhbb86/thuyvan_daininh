"""
Module: google_auth_manager.py
Quan ly xac thuc Google Service Account (service_account.json) cho Google Sheets & Drive API.
Khong het han phien OAuth, khong can dang nhap trinh duyet, phu hop van hanh 24/7.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Optional, Union

import gspread
from google.auth.transport.requests import Request
from google.oauth2 import service_account

from app_paths import atomic_write_json, get_data_dir

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

SERVICE_ACCOUNT_FILENAME = "service_account.json"


class GoogleAuthManager:
    def __init__(self, base_dir: Optional[Union[str, Path]] = None):
        self.base_dir = Path(base_dir).resolve() if base_dir else get_data_dir()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.service_account_path = self.base_dir / SERVICE_ACCOUNT_FILENAME

    @staticmethod
    def _validate_service_account_dict(data: Dict) -> Dict:
        if not isinstance(data, dict):
            raise ValueError("File JSON không hợp lệ: nội dung phải là đối tượng JSON.")
        if data.get("type") != "service_account":
            raise ValueError(
                "File JSON không phải khóa Google Service Account "
                "(trường 'type' phải bằng 'service_account'). "
                "Vui lòng tải đúng file JSON Key từ mục IAM & Admin -> Service Accounts."
            )
        client_email = str(data.get("client_email", "")).strip()
        private_key = str(data.get("private_key", "")).strip()
        if not client_email or "@" not in client_email:
            raise ValueError("File JSON thiếu trường 'client_email' hợp lệ.")
        if not private_key or "PRIVATE KEY" not in private_key:
            raise ValueError("File JSON thiếu trường 'private_key' hợp lệ.")
        if not data.get("token_uri"):
            data["token_uri"] = "https://oauth2.googleapis.com/token"
        return data

    def has_service_account(self) -> bool:
        return self.service_account_path.is_file()

    def get_service_account_info(self) -> Optional[Dict]:
        """Doc metadata an toan cua Service Account (khong bao gio tra private_key ra ngoai)."""
        if not self.service_account_path.is_file():
            return None
        try:
            with open(self.service_account_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            data = self._validate_service_account_dict(raw)
            return {
                "client_email": data.get("client_email"),
                "project_id": data.get("project_id") or "",
                "client_id": data.get("client_id") or "",
                "key_id": data.get("private_key_id") or "",
                "key_path": str(self.service_account_path),
            }
        except Exception:
            return None

    def get_credentials(self) -> service_account.Credentials:
        """Nap doi tuong Credentials cho Service Account."""
        if not self.service_account_path.is_file():
            raise FileNotFoundError(
                "Chưa cấu hình file khóa Google Service Account (service_account.json). "
                "Vui lòng vào mục Cài đặt -> Nhập file JSON Service Account."
            )
        return service_account.Credentials.from_service_account_file(
            str(self.service_account_path),
            scopes=SCOPES,
        )

    def get_connection_status(
        self,
        spreadsheet_id: Optional[str] = None,
        verify_remote: bool = False,
    ) -> Dict:
        """
        Kiem tra trang thai cau hinh va ket noi Google Service Account.
        - verify_remote=False: chi xac minh file JSON & cau truc khoa cuc bo (nhanh, khong chan mang).
        - verify_remote=True: xin Access Token va thu mo Spreadsheet de kiem tra quyen Editor.
        """
        base_resp = {
            "has_key": False,
            "connected": False,
            "verified_remote": False,
            "auth_type": "service_account",
            "client_email": None,
            "project_id": None,
            "key_id": None,
            "key_path": str(self.service_account_path),
            "sheet_title": None,
            "error": None,
        }

        if not self.service_account_path.is_file():
            base_resp["error"] = "Chưa nạp file khóa Service Account (service_account.json)."
            return base_resp

        try:
            with open(self.service_account_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            data = self._validate_service_account_dict(raw)
        except Exception as e:
            base_resp["error"] = f"File service_account.json không hợp lệ: {e}"
            return base_resp

        client_email = data.get("client_email")
        base_resp.update(
            {
                "has_key": True,
                "client_email": client_email,
                "project_id": data.get("project_id") or "",
                "key_id": (data.get("private_key_id") or "")[:16],
            }
        )

        try:
            creds = service_account.Credentials.from_service_account_info(data, scopes=SCOPES)
        except Exception as e:
            base_resp["error"] = f"Không thể khởi tạo khóa Private Key: {e}"
            return base_resp

        if not verify_remote:
            base_resp["connected"] = True
            return base_resp

        try:
            # Kiem tra cap phat token voi Google Auth Server
            creds.refresh(Request())
            gc = gspread.authorize(creds)
            if hasattr(gc, "set_timeout"):
                try:
                    gc.set_timeout(15)
                except Exception:
                    pass

            if spreadsheet_id:
                sh = gc.open_by_key(spreadsheet_id)
                base_resp["sheet_title"] = sh.title
            base_resp["connected"] = True
            base_resp["verified_remote"] = True
            return base_resp
        except gspread.exceptions.SpreadsheetNotFound:
            base_resp["error"] = (
                "Không tìm thấy Google Sheet hoặc chưa chia sẻ quyền cho Service Account. "
                f"Hãy bấm 'Chia sẻ' Google Sheet cho email: {client_email} với quyền 'Người chỉnh sửa (Editor)'."
            )
            return base_resp
        except PermissionError:
            base_resp["error"] = (
                f"Service Account chưa có quyền truy cập Sheet. "
                f"Vui lòng chia sẻ Google Sheet cho '{client_email}' với quyền 'Người chỉnh sửa (Editor)'."
            )
            return base_resp
        except gspread.exceptions.APIError as e:
            msg = str(e)
            if "403" in msg or "PERMISSION_DENIED" in msg.upper():
                base_resp["error"] = (
                    f"Bị từ chối quyền (403). Hãy chia sẻ Google Sheet cho '{client_email}' "
                    "với quyền Editor và đảm bảo đã bật Google Sheets API trong Google Cloud."
                )
            else:
                base_resp["error"] = f"Lỗi Google API: {msg}"
            return base_resp
        except Exception as e:
            base_resp["error"] = f"Không thể kết nối Google API: {e}"
            return base_resp

    def import_service_account_file(self, src_file_path: Union[str, Path]) -> Dict:
        """Nhap file service_account.json tu may tinh va luu nguyen tu vao data_dir."""
        src = Path(src_file_path)
        if not src.is_file():
            raise FileNotFoundError(f"Không tìm thấy file: {src}")
        with open(src, "r", encoding="utf-8") as f:
            raw = json.load(f)
        data = self._validate_service_account_dict(raw)
        # Xac minh tao duoc Credentials tu private_key truoc khi luu
        service_account.Credentials.from_service_account_info(data, scopes=SCOPES)
        atomic_write_json(self.service_account_path, data, indent=2)
        return self.get_service_account_info() or {}

    def import_service_account_json(self, raw_json_text: str) -> Dict:
        """Nhap chuoi JSON Service Account thu cong va luu nguyen tu vao data_dir."""
        text = (raw_json_text or "").strip()
        if not text:
            raise ValueError("Nội dung JSON Service Account không được để trống.")
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as e:
            raise ValueError(f"Chuỗi JSON sai cú pháp: {e}") from e
        data = self._validate_service_account_dict(raw)
        service_account.Credentials.from_service_account_info(data, scopes=SCOPES)
        atomic_write_json(self.service_account_path, data, indent=2)
        return self.get_service_account_info() or {}

    def disconnect(self) -> bool:
        """Xoa file khoa service_account.json da luu."""
        if self.service_account_path.exists():
            try:
                self.service_account_path.unlink()
            except Exception as e:
                raise RuntimeError(f"Không thể xóa file khóa Service Account: {e}") from e
        return True
