"""
Module: backup_sources.py
Hai nguon du lieu thuy van du phong doc lap cho Ho Thuy dien Dai Ninh:
  1. ThoiTietVNCrawler: JSON API tu https://thoitietvn.app/api/thuy-dien
     (du 10 cot giong EVN, loc chat timestamp 't' de tranh ghi de cache cu).
  2. ThuyDienVNCrawler: CSDL Bo Cong Thuong https://thuydienvietnam.vn/jaxrs/
     (doc lap hoan toan voi EVN, 4 moc thuc 01:00 / 07:00 / 13:00 / 19:00,
     cac cot: Htl, Hdbt, Hc, Qve, Dung tich, Luong mua).
"""

from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

DEFAULT_TDVN_UUID = "401a1c7d-54f7-4c18-a50f-8bd9439d0388"
DEFAULT_TTVN_SLUG = "dai-ninh"

# Anh xa reservoir_id EVN -> slug thoitietvn.app (fallback dai-ninh)
EVN_ID_TO_TTVN_SLUG = {
    45: "dai-ninh",
    46: "don-duong",
    47: "dong-nai-3",
    72: "dong-nai-4",
    59: "ham-thuan",
    44: "tri-an",
    2: "son-la",
    3: "hoa-binh",
}


def _to_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        return float(str(val).replace(",", "."))
    except (ValueError, TypeError):
        return None


def _to_int(val: Any) -> int:
    if val is None or val == "":
        return 0
    try:
        return int(float(str(val).replace(",", ".")))
    except (ValueError, TypeError):
        return 0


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


class ThoiTietVNCrawler:
    """Nguon du phong 1: JSON API thoitietvn.app (du 10 cot, loc chat timestamp tranh cache cu)."""

    DAILY_URL = "https://thoitietvn.app/api/thuy-dien"
    HISTORY_URL = "https://thoitietvn.app/api/thuy-dien/lich-su"

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json",
    }

    def __init__(self, reservoir_id: int = 45, slug: Optional[str] = None, timeout: int = 12):
        self.reservoir_id = reservoir_id
        self.slug = slug or EVN_ID_TO_TTVN_SLUG.get(reservoir_id, DEFAULT_TTVN_SLUG)
        self.timeout = min(max(int(timeout), 3), 15)

    @staticmethod
    def _convert_point(pt: Dict[str, Any], gio_yeu_cau: str) -> Dict[str, Any]:
        return {
            "gio_yeu_cau": gio_yeu_cau,
            "Htl": _to_float(pt.get("h")),
            "Hdbt": _to_float(pt.get("hdbt")),
            "Hc": _to_float(pt.get("hc")),
            "Qve": _to_float(pt.get("qIn")),
            "Qx": _to_float(pt.get("qOut")),
            "Qxt": _to_float(pt.get("qSpill")),
            "Qxm": _to_float(pt.get("qGen")),
            "Ncxs": _to_int(pt.get("nDeep")),
            "Ncxm": _to_int(pt.get("nSurface")),
            "source": "TTVN",
            "actual_t": str(pt.get("t") or ""),
        }

    def _fetch_json(self, url: str, params: Dict[str, Any]) -> Dict[str, Any]:
        resp = requests.get(
            url,
            params=params,
            headers=self.HEADERS,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def crawl_date(self, date_str: str) -> Dict[str, Any]:
        """
        Lay du lieu ngay date_str ('DD/MM/YYYY') tu thoitietvn.app.
        Chi chap nhan ban ghi co truong 't' khop dung ngay date_str (hoac 00:00 ngay D+1 -> 24:00).
        Dong thoi tra ve moc 01:00 ngay D+1 (neu co) de phuc vu fallback 24:00 <- 01:00(D+1).
        """
        target_dt = datetime.strptime(date_str, "%d/%m/%Y")
        next_dt = target_dt + timedelta(days=1)
        next_date_str = next_dt.strftime("%d/%m/%Y")
        iso_date = target_dt.strftime("%Y-%m-%d")

        raw_points: List[Dict[str, Any]] = []
        fetched_at_str = ""
        latest_actual_t = ""
        errors: List[str] = []

        # 1. Lay danh sach lich su 7 ngay (chua nhieu moc hon)
        try:
            hist = self._fetch_json(self.HISTORY_URL, {"ho": self.slug, "kieu": "7d"})
            for pt in hist.get("points") or []:
                if isinstance(pt, dict) and pt.get("t"):
                    raw_points.append(pt)
        except Exception as e:
            errors.append(f"lich-su: {e}")

        # 2. Lay snapshot ngay yeu cau (co them fetchedAt de biet do tuoi cache)
        try:
            daily = self._fetch_json(self.DAILY_URL, {"ngay": iso_date})
            fa = daily.get("fetchedAt")
            if isinstance(fa, (int, float)) and fa > 0:
                dt_fa = datetime.fromtimestamp(fa / 1000.0, tz=timezone(timedelta(hours=7)))
                fetched_at_str = dt_fa.strftime("%d/%m/%Y %H:%M")
            item = (daily.get("items") or {}).get(self.slug)
            if isinstance(item, dict) and item.get("t"):
                raw_points.append(item)
        except Exception as e:
            errors.append(f"ngay: {e}")

        if not raw_points and errors:
            return {
                "ok": False,
                "status": "err",
                "source": "TTVN",
                "date": date_str,
                "records": [],
                "next_day_01h": None,
                "fetched_at": fetched_at_str,
                "latest_time": "",
                "message": f"Lỗi kết nối thoitietvn.app: {'; '.join(errors)}",
            }

        # Loc & gan dung gio (chong cache cu)
        by_hour: Dict[int, Dict[str, Any]] = {}
        next_day_01h: Optional[Dict[str, Any]] = None

        for pt in raw_points:
            t_raw = str(pt.get("t") or "")
            if t_raw > latest_actual_t:
                latest_actual_t = t_raw
            parsed = _iso_to_dmy_hour(t_raw)
            if not parsed:
                continue
            p_date, p_hour = parsed
            h_num = int(p_hour.split(":")[0])

            if p_date == date_str and 1 <= h_num <= 23:
                by_hour[h_num] = self._convert_point(pt, f"{date_str} {h_num:02d}:00")
            elif p_date == next_date_str and h_num == 0:
                by_hour[24] = self._convert_point(pt, f"{date_str} 24:00")
            elif p_date == next_date_str and h_num == 1:
                next_day_01h = self._convert_point(pt, f"{next_date_str} 01:00")

        records = [by_hour[h] for h in sorted(by_hour.keys())]
        latest_disp = ""
        if latest_actual_t:
            p_latest = _iso_to_dmy_hour(latest_actual_t)
            latest_disp = f"{p_latest[0]} {p_latest[1]}" if p_latest else latest_actual_t

        if records:
            return {
                "ok": True,
                "status": "ok",
                "source": "TTVN",
                "date": date_str,
                "records": records,
                "next_day_01h": next_day_01h,
                "fetched_at": fetched_at_str,
                "latest_time": latest_disp,
                "message": f"TTVN: {len(records)} mốc ngày {date_str} (cache: {latest_disp or 'N/A'})",
            }

        return {
            "ok": True,
            "status": "warn",
            "source": "TTVN",
            "date": date_str,
            "records": [],
            "next_day_01h": next_day_01h,
            "fetched_at": fetched_at_str,
            "latest_time": latest_disp,
            "message": f"TTVN chưa có số liệu ngày {date_str} (cache dừng ở {latest_disp or 'trống'})",
        }


class ThuyDienVNCrawler:
    """
    Nguon du phong 2: CSDL Bo Cong Thuong (https://thuydienvietnam.vn).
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
