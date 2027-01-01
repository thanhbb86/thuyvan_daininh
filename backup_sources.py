"""
Module: backup_sources.py
Nguon du lieu thuy van du phong doc lap cho Ho Thuy dien Dai Ninh:
  - ThuyDienVNCrawler: CSDL Bo Cong Thuong https://thuydienvietnam.vn/jaxrs/
    (doc lap hoan toan voi EVN, 4 moc thuc 01:00 / 07:00 / 13:00 / 19:00,
    cac cot: Htl, Hdbt, Hc, Qve, Dung tich, Luong mua).
"""

from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

DEFAULT_TDVN_UUID = "401a1c7d-54f7-4c18-a50f-8bd9439d0388"


def _to_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        return float(str(val).replace(",", "."))
    except (ValueError, TypeError):
        return None


def _iso_to_dmy_hour(iso_str: str) -> Optional[Tuple[str, str]]:
    """Chuyen '2026-12-30T07:00' hoac '2026-12-30 07:00:00' -> ('30/12/2026', '07:00')."""
    if not iso_str:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})[T\s](\d{2}):(\d{2})", str(iso_str))
    if not m:
        return None
    yyyy, mm, dd, hh, mi = m.groups()
    return f"{dd}/{mm}/{yyyy}", f"{hh}:{mi}"


def _extract_numeric_metric(row: Dict[str, Any], prefix: str) -> Optional[float]:
    """Trich xuat gia tri so tu cot dong cua thuydienvietnam (VD: mucnuocho_<uuid>_<id>)."""
    pref = prefix.lower()
    for k, v in row.items():
        if k.lower().startswith(pref):
            val = _to_float(v)
            if val is not None:
                return val
    return None


class ThuyDienVNCrawler:
    """
    Nguon du phong: CSDL Bo Cong Thuong (https://thuydienvietnam.vn).
    Doc lap hoan toan voi EVN, 4 moc thuc/ngay: 01:00, 07:00, 13:00, 19:00.
    """

    BASE_HOST = "https://thuydienvietnam.vn"
    LOGIN_URL = f"{BASE_HOST}/jaxrs/login/authenticate"
    JAXRS_BASE = f"{BASE_HOST}/jaxrs"

    # Danh sach 4 moc thuc cua Ho Dai Ninh tren thuydienvietnam.vn
    FIXED_HOURS = ("01:00", "07:00", "13:00", "19:00")

    def __init__(
        self,
        hc_uuid: str = DEFAULT_TDVN_UUID,
        username: str = "",
        password: str = "",
        timeout: int = 12,
    ):
        self.hc_uuid = (hc_uuid or DEFAULT_TDVN_UUID).strip()
        self.username = (username or "").strip()
        self.password = password or ""
        self.timeout = min(max(int(timeout), 3), 15)

        self._lock = threading.Lock()
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                ),
                "Origin": self.BASE_HOST,
                "Referer": f"{self.BASE_HOST}/index.html",
                "X-Requested-With": "XMLHttpRequest",
            }
        )
        self._token: str = ""
        self._token_ts: float = 0.0
        self._specs_cache: Optional[Tuple[Optional[float], Optional[float], str]] = None

    def is_configured(self) -> bool:
        return bool(self.hc_uuid and self.username and self.password)

    def _login_locked(self, force: bool = False) -> Dict[str, Any]:
        """Dang nhap lay JWT token cookie (tu dong lam moi sau 12 gio hoac khi force=True)."""
        if not self.is_configured():
            raise ValueError("Chưa cấu hình tài khoản/mật khẩu thuydienvietnam.vn trong Cài đặt.")

        if not force and self._token and (time.time() - self._token_ts) < 12 * 3600:
            return {"ok": True, "cached": True}

        resp = self._session.post(
            self.LOGIN_URL,
            data={"username": self.username, "password": self.password},
            verify=False,
            timeout=self.timeout,
        )
        if resp.status_code != 200:
            raise PermissionError(f"Đăng nhập thuydienvietnam.vn thất bại (HTTP {resp.status_code}).")

        try:
            data = json.loads(resp.content.decode("utf-8", errors="replace"))
        except Exception as e:
            raise PermissionError("Phản hồi đăng nhập thuydienvietnam.vn không hợp lệ.") from e

        token = str(data.get("token") or "").strip()
        if not token:
            raise PermissionError("Sai tài khoản hoặc mật khẩu thuydienvietnam.vn (không nhận được token).")

        self._token = token
        self._token_ts = time.time()
        self._session.cookies.set("token", token, domain="thuydienvietnam.vn")
        if data.get("mem_id"):
            self._session.cookies.set("usidcookie", str(data.get("mem_id")), domain="thuydienvietnam.vn")
        return {
            "ok": True,
            "username": data.get("mem_username") or self.username,
            "org_name": data.get("cq_ten") or "",
        }

    def _post_jaxrs(self, endpoint: str, data_obj: Dict[str, Any], retry_auth: bool = True) -> Any:
        """
        Goi POST /jaxrs/<endpoint> voi payload boc {"data": ...} va Content-Type: text/plain
        (dung chuan fnshared.js cua thuydienvietnam.vn).
        """
        with self._lock:
            self._login_locked(force=False)
            cookie_snapshot = self._session.cookies.copy()
            headers_snapshot = dict(self._session.headers)

        headers_snapshot["Content-Type"] = "text/plain"
        url = f"{self.JAXRS_BASE}/{endpoint}"
        resp = requests.post(
            url,
            data=json.dumps({"data": data_obj}),
            headers=headers_snapshot,
            cookies=cookie_snapshot,
            verify=False,
            timeout=self.timeout,
        )
        if resp.status_code in (401, 403) and retry_auth:
            with self._lock:
                self._login_locked(force=True)
            return self._post_jaxrs(endpoint, data_obj, retry_auth=False)

        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code} tại {endpoint}: {resp.content.decode('utf-8', errors='replace')[:120]}")
        return json.loads(resp.content.decode("utf-8", errors="replace"))

    def get_specs(self) -> Tuple[Optional[float], Optional[float], str]:
        """Lay thong so co dinh cua ho: (mndbt, mnc, ten_ho)."""
        if self._specs_cache is not None:
            return self._specs_cache
        try:
            res = self._post_jaxrs("HoChua/getThongTinChung", {"maho": self.hc_uuid})
            items = res.get("dtHoChua") or []
            if items and isinstance(items[0], dict):
                hc = items[0]
                mndbt = _to_float(hc.get("mndbt"))
                mnc = _to_float(hc.get("mnc"))
                ten = str(hc.get("ten") or "Đại Ninh")
                self._specs_cache = (mndbt, mnc, ten)
                return self._specs_cache
        except Exception:
            pass
        return 880.0, 860.0, "Đại Ninh"

    def _fetch_metric_rows(
        self,
        mats: str,
        tents: str,
        start_dt: datetime,
        end_dt: datetime,
    ) -> List[Dict[str, Any]]:
        tungay = f"{start_dt.year}-{start_dt.month}-{start_dt.day} 0:0:0"
        denngay = f"{end_dt.year}-{end_dt.month}-{end_dt.day} 23:59:59"
        db_dt = end_dt + timedelta(days=3)
        denngaydb = f"{db_dt.year}-{db_dt.month}-{db_dt.day} 23:59:59"

        payload = {
            "hc_uuid": self.hc_uuid,
            "tents": tents,
            "mats": mats,
            "mact": self.hc_uuid,
            "tungay": tungay,
            "denngay": denngay,
            "denngaydb": denngaydb,
            "kichban": "",
            "nguondb": "",
        }
        res = self._post_jaxrs("QuanTracHoChua/getDataQuanTracPC", payload)
        return res.get("dtDataTable") or []

    def test_login(self) -> Dict[str, Any]:
        """Kiem tra dang nhap & thu lay du lieu gan nhat (khong tra mat khau)."""
        if not self.is_configured():
            return {"ok": False, "error": "Vui lòng nhập đầy đủ hc_uuid, Tên đăng nhập và Mật khẩu."}
        try:
            with self._lock:
                login_info = self._login_locked(force=True)
            mndbt, mnc, ten_ho = self.get_specs()
            today_str = datetime.now().strftime("%d/%m/%Y")
            start_dt = datetime.now() - timedelta(days=2)
            rows = self._fetch_metric_rows("MUCNUOCHO", "Mực nước hồ", start_dt, datetime.now())
            latest_time = ""
            latest_htl = None
            if rows:
                last = rows[-1]
                p = _iso_to_dmy_hour(str(last.get("data_thoigian") or ""))
                latest_time = f"{p[0]} {p[1]}" if p else str(last.get("data_thoigian") or "")
                latest_htl = _extract_numeric_metric(last, "mucnuocho_")
            return {
                "ok": True,
                "username": login_info.get("username", self.username),
                "org_name": login_info.get("org_name", ""),
                "reservoir_name": ten_ho,
                "mndbt": mndbt,
                "mnc": mnc,
                "latest_time": latest_time,
                "latest_htl": latest_htl,
                "checked_date": today_str,
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def crawl_range(self, start_date_str: str, end_date_str: str) -> Dict[str, Any]:
        """
        Lay day du 4 chi so (MUCNUOCHO, QDEN, DUNGTICH, LUONGMUA) trong khoang ngay
        [start_date_str .. end_date_str] (DD/MM/YYYY).
        """
        if not self.is_configured():
            return {
                "ok": False,
                "status": "warn",
                "source": "TDVN",
                "records": [],
                "message": "TDVN chưa cấu hình tài khoản đăng nhập trong Cài đặt.",
            }

        start_dt = datetime.strptime(start_date_str, "%d/%m/%Y")
        end_dt = datetime.strptime(end_date_str, "%d/%m/%Y")

        try:
            with self._lock:
                self._login_locked(force=False)
            mndbt, mnc, _ten = self.get_specs()

            metrics = [
                ("MUCNUOCHO", "Mực nước hồ", "mucnuocho_", "Htl"),
                ("QDEN", "Lưu lượng đến", "qden_", "Qve"),
                ("DUNGTICH", "Dung tích", "dungtich_", "DungTich"),
                ("LUONGMUA", "Lượng mưa", "luongmua", "LuongMua"),
            ]

            merged: Dict[str, Dict[str, Any]] = {}

            def _worker(m_tuple):
                mats, tents, pref, field = m_tuple
                try:
                    rows = self._fetch_metric_rows(mats, tents, start_dt, end_dt)
                    return field, pref, rows, None
                except Exception as ex:
                    return field, pref, [], str(ex)

            with ThreadPoolExecutor(max_workers=4) as ex:
                results = list(ex.map(_worker, metrics))

            critical_errors = []
            for field, pref, rows, err in results:
                if err and field in ("Htl", "Qve"):
                    critical_errors.append(f"{field}: {err}")
                for r in rows:
                    raw_t = str(r.get("data_thoigian") or "").strip()
                    parsed = _iso_to_dmy_hour(raw_t)
                    if not parsed:
                        continue
                    d_part, h_part = parsed
                    key = f"{d_part} {h_part}"
                    if key not in merged:
                        merged[key] = {
                            "gio_yeu_cau": key,
                            "_sort_key": raw_t,
                            "Htl": None,
                            "Hdbt": mndbt,
                            "Hc": mnc,
                            "Qve": None,
                            "DungTich": None,
                            "LuongMua": None,
                            "nguon_so_lieu": str(r.get("data_nguonsolieu") or "daininh"),
                            "source": "TDVN",
                        }
                    val = _extract_numeric_metric(r, pref)
                    if val is not None:
                        merged[key][field] = val

            ordered = sorted(merged.values(), key=lambda x: x["_sort_key"])
            for item in ordered:
                item.pop("_sort_key", None)

            if not ordered and critical_errors:
                return {
                    "ok": False,
                    "status": "err",
                    "source": "TDVN",
                    "records": [],
                    "message": f"Lỗi truy vấn thuydienvietnam.vn: {'; '.join(critical_errors)}",
                }

            latest_time = ordered[-1]["gio_yeu_cau"] if ordered else ""
            return {
                "ok": True,
                "status": "ok" if ordered else "warn",
                "source": "TDVN",
                "records": ordered,
                "latest_time": latest_time,
                "message": (
                    f"TDVN: {len(ordered)} mốc ({start_date_str}→{end_date_str}, mới nhất: {latest_time})"
                    if ordered
                    else f"TDVN chưa có bản ghi từ {start_date_str} đến {end_date_str}"
                ),
            }
        except Exception as e:
            return {
                "ok": False,
                "status": "err",
                "source": "TDVN",
                "records": [],
                "message": f"Lỗi thuydienvietnam.vn: {e}",
            }

    def crawl_date(self, date_str: str, include_next_day_01h: bool = True) -> Dict[str, Any]:
        """
        Lay 4 moc thuc (01:00, 07:00, 13:00, 19:00) cua ngay date_str
        va tuy chon lay kem moc 01:00 ngay D+1 de phuc vu fallback 24:00 <- 01:00(D+1).
        """
        target_dt = datetime.strptime(date_str, "%d/%m/%Y")
        next_dt = target_dt + timedelta(days=1)
        next_date_str = next_dt.strftime("%d/%m/%Y")
        end_query_str = next_date_str if include_next_day_01h else date_str

        res = self.crawl_range(date_str, end_query_str)
        if not res.get("ok"):
            res["date"] = date_str
            res["next_day_01h"] = None
            return res

        day_records: List[Dict[str, Any]] = []
        next_day_01h: Optional[Dict[str, Any]] = None

        for rec in res.get("records") or []:
            gio = str(rec.get("gio_yeu_cau") or "")
            if gio.startswith(f"{date_str} "):
                day_records.append(rec)
            elif gio == f"{next_date_str} 01:00":
                next_day_01h = rec

        latest_time = day_records[-1]["gio_yeu_cau"] if day_records else res.get("latest_time", "")
        status = "ok" if day_records else "warn"
        msg = (
            f"TDVN: {len(day_records)}/4 mốc ngày {date_str} (mới nhất: {latest_time})"
            if day_records
            else f"TDVN chưa có dữ liệu ngày {date_str}"
        )
        return {
            "ok": True,
            "status": status,
            "source": "TDVN",
            "date": date_str,
            "records": day_records,
            "next_day_01h": next_day_01h,
            "latest_time": latest_time,
            "message": msg,
        }


class TdvnScheduleTracker:
    """
    Bo lap lich thong minh & cache trong ngay cho nguon thuydienvietnam.vn (TDVN):
    - 4 moc thuc: 01:00, 07:00, 13:00, 19:00; bat dau quet moi moc sau +15 phut (01:15, 07:15, 13:15, 19:15).
    - Chi goi API khi co it nhat 1 moc da den han ma chua co du lieu; ngung goi ngay khi du moc den han.
    - Retry cap nhat muon: 15 phut/lan trong 2 gio dau (toi da 6 lan lien tiep), sau do giam xuong 60 phut/lan.
    - Luu cache ban ghi trong ngay de dong bo bu sang sheet daininh & data_daininh khong can goi lai API.
    """

    SLOT_HOURS = (1, 7, 13, 19)
    DUE_DELAY_MINUTES = 15
    FAST_RETRY_SECONDS = 15 * 60
    SLOW_RETRY_SECONDS = 60 * 60
    FAST_WINDOW_SECONDS = 2 * 3600
    MAX_FAST_ATTEMPTS = 6

    def __init__(self):
        self._lock = threading.Lock()
        self.current_date: str = ""
        self.records_by_hour: Dict[str, Dict[str, Any]] = {}
        self.slot_attempts: Dict[str, Dict[str, Any]] = {}
        self.yesterday_24h_backfilled: bool = False

    def reset(self, date_str: str = "") -> None:
        with self._lock:
            self._reset_unlocked(date_str)

    def _reset_unlocked(self, date_str: str) -> None:
        self.current_date = date_str
        self.records_by_hour = {}
        self.slot_attempts = {}
        self.yesterday_24h_backfilled = False

    def _ensure_date_unlocked(self, date_str: str) -> None:
        if self.current_date != date_str:
            self._reset_unlocked(date_str)

    @classmethod
    def due_slots(cls, now: datetime) -> List[str]:
        res: List[str] = []
        for h in cls.SLOT_HOURS:
            due_dt = now.replace(hour=h, minute=cls.DUE_DELAY_MINUTES, second=0, microsecond=0)
            if now >= due_dt:
                res.append(f"{h:02d}:00")
        return res

    def missing_due_slots(self, now: datetime) -> List[str]:
        d_str = now.strftime("%d/%m/%Y")
        with self._lock:
            self._ensure_date_unlocked(d_str)
            return [s for s in self.due_slots(now) if s not in self.records_by_hour]

    def should_fetch(self, now: datetime) -> Tuple[bool, List[str], str]:
        """Tra ve (nen_goi, danh_sach_moc_thieu, ly_do)."""
        d_str = now.strftime("%d/%m/%Y")
        now_ts = now.timestamp()
        with self._lock:
            self._ensure_date_unlocked(d_str)
            due = self.due_slots(now)
            if not due:
                return False, [], "Chưa đến khung giờ quét TDVN (01:15 / 07:15 / 13:15 / 19:15)"

            missing = [s for s in due if s not in self.records_by_hour]
            if not missing:
                return False, [], f"Đã đủ các mốc TDVN đến hạn ({', '.join(due)})"

            ready_slots: List[str] = []
            reasons: List[str] = []
            for slot in missing:
                info = self.slot_attempts.get(slot)
                if info is None:
                    ready_slots.append(slot)
                    reasons.append(f"{slot}(lần đầu)")
                    continue

                elapsed = now_ts - float(info["last_try_ts"])
                in_fast_phase = (
                    (now_ts - float(info["first_try_ts"])) < self.FAST_WINDOW_SECONDS
                    and int(info["fast_attempts"]) < self.MAX_FAST_ATTEMPTS
                )
                req_wait = self.FAST_RETRY_SECONDS if in_fast_phase else self.SLOW_RETRY_SECONDS
                if elapsed >= req_wait:
                    ready_slots.append(slot)
                    mode_lbl = "15p" if in_fast_phase else "60p"
                    reasons.append(f"{slot}(retry {mode_lbl} #{int(info['attempts']) + 1})")

            if ready_slots:
                return True, missing, f"Cần quét TDVN: {', '.join(reasons)}"

            return False, missing, f"Đang chờ nhịp retry TDVN cho mốc {', '.join(missing)}"

    def record_fetch_result(
        self,
        now: datetime,
        records: Optional[List[Dict[str, Any]]],
        date_str: Optional[str] = None,
        count_attempt: bool = True,
    ) -> None:
        """Cap nhat cache ban ghi ngay hien tai va bo dem retry cho cac moc con thieu."""
        today_str = now.strftime("%d/%m/%Y")
        target_date = date_str or today_str
        if target_date != today_str:
            # Khong ghi de cache hom nay khi nguoi dung xem ngay qua khu
            return

        now_ts = now.timestamp()
        with self._lock:
            self._ensure_date_unlocked(today_str)
            for rec in records or []:
                if not rec:
                    continue
                if rec.get("Htl") is None and rec.get("Qve") is None:
                    continue
                gio = str(rec.get("gio_yeu_cau") or "").strip()
                parts = gio.split()
                if len(parts) == 2 and parts[0] == today_str and parts[1] in ("01:00", "07:00", "13:00", "19:00"):
                    self.records_by_hour[parts[1]] = rec
                    self.slot_attempts.pop(parts[1], None)

            if not count_attempt:
                return

            for slot in self.due_slots(now):
                if slot in self.records_by_hour:
                    self.slot_attempts.pop(slot, None)
                    continue
                info = self.slot_attempts.get(slot)
                if info is None:
                    self.slot_attempts[slot] = {
                        "first_try_ts": now_ts,
                        "last_try_ts": now_ts,
                        "attempts": 1,
                        "fast_attempts": 1,
                    }
                else:
                    in_fast_phase = (
                        (now_ts - float(info["first_try_ts"])) < self.FAST_WINDOW_SECONDS
                        and int(info["fast_attempts"]) < self.MAX_FAST_ATTEMPTS
                    )
                    info["last_try_ts"] = now_ts
                    info["attempts"] = int(info["attempts"]) + 1
                    if in_fast_phase:
                        info["fast_attempts"] = int(info["fast_attempts"]) + 1

    def get_cached_records(self, date_str: str) -> List[Dict[str, Any]]:
        with self._lock:
            if self.current_date != date_str:
                return []
            return [
                self.records_by_hour[f"{h:02d}:00"]
                for h in self.SLOT_HOURS
                if f"{h:02d}:00" in self.records_by_hour
            ]

    def get_hour_record(self, date_str: str, hh: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            if self.current_date != date_str:
                return None
            return self.records_by_hour.get(hh)

    def mark_yesterday_24h_backfilled(self, date_str: str, done: bool = True) -> None:
        with self._lock:
            self._ensure_date_unlocked(date_str)
            self.yesterday_24h_backfilled = done

    def is_yesterday_24h_backfilled(self, date_str: str) -> bool:
        with self._lock:
            self._ensure_date_unlocked(date_str)
            return self.yesterday_24h_backfilled
