"""
Module: gui.py
Giao dien Chuyen nghiep phong cach IObit UI Kit v16 (pywebview + Edge WebView2):
Quan ly & Dong bo So lieu Thuy van Ho Dai Ninh len Google Sheets bang Google Service Account.
"""

from __future__ import annotations

import os
import sys

# Kiem tra cac thu vien Python can thiet truoc khi khoi chay (khi chay tu ma nguon)
if not getattr(sys, "frozen", False):
    REQUIRED_LIBRARIES = {
        "webview": "pywebview",
        "openpyxl": "openpyxl",
        "requests": "requests",
        "gspread": "gspread",
        "google.oauth2": "google-auth",
        "pystray": "pystray",
        "PIL": "pillow",
    }

    missing = []
    for mod_name, pip_name in REQUIRED_LIBRARIES.items():
        try:
            __import__(mod_name)
        except ImportError:
            missing.append(pip_name)

    if missing:
        missing_list = list(dict.fromkeys(missing))
        msg = (
            "Ứng dụng chưa thể khởi chạy vì máy tính thiếu các thư viện Python sau:\n\n"
            f"  • {', '.join(missing_list)}\n\n"
            "CÁCH KHẮC PHỤC:\n"
            "1. Cài đặt thư viện theo danh sách chuẩn: pip install -r requirements.txt\n"
            "2. Hoặc cài từng gói còn thiếu:\n"
            f"   pip install {' '.join(missing_list)}"
        )
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, msg, "Thiếu thư viện Python", 0x10)
        except Exception:
            print(f"\n[!] THIEU THU VIEN: {msg}\n")
        sys.exit(1)

import json
import re
import shutil
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import webview

from app_paths import get_data_dir, get_install_dir, get_output_dir, get_resource_dir
from backup_sources import DEFAULT_TDVN_UUID, TdvnScheduleTracker, ThuyDienVNCrawler
from crawler import DaiNinhCrawler
from google_auth_manager import GoogleAuthManager
from gsheet_sync import GoogleSheetSync, load_config, save_config
from single_instance import SingleInstanceGuard, bring_process_window_to_front
from tray_manager import HAS_PYSTRAY, SystemTrayManager
import updater
from version import get_build_info
import windows_autostart


def hide_console_window() -> None:
    """Tu dong an cua so Console den neu chay bang python.exe thong thuong."""
    if sys.platform == "win32" and "--show-console" not in sys.argv and "--debug" not in sys.argv:
        try:
            import ctypes
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 0)
        except Exception:
            pass


hide_console_window()

if sys.stdout is None:
    try:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    except Exception:
        pass
if sys.stderr is None:
    try:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    except Exception:
        pass
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Thiet lap AppUserModelID de Windows Taskbar hien thi dung icon va ten ung dung
if sys.platform == "win32":
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("evn.daininh.thuyvan.sync.desktop.v2")
    except Exception:
        pass


class ThuyVanDesktopApp:
    """Dieu phoi giao dien IObit (pywebview), Worker Threads, System Tray va Auto-Sync."""

    def __init__(self, start_minimized: bool = False):
        self.start_minimized = start_minimized
        self.cfg = load_config()
        self.data_dir = get_data_dir()
        self.auth_mgr = GoogleAuthManager(self.data_dir)
        self.crawler = DaiNinhCrawler(
            reservoir_id=int(self.cfg.get("reservoir_id", 45)),
            reservoir_name=str(self.cfg.get("reservoir_name", "Đại Ninh")),
        )
        self.tdvn_crawler = ThuyDienVNCrawler(
            hc_uuid=str(self.cfg.get("tdvn_uuid", DEFAULT_TDVN_UUID)),
            username=str(self.cfg.get("tdvn_username", "")),
            password=str(self.cfg.get("tdvn_password", "")),
        )
        self.tdvn_schedule = TdvnScheduleTracker()
        self._evn_day_cache: Dict[str, List[Dict]] = {}

        self._window: Optional[webview.Window] = None
        self._instance_guard: Optional[SingleInstanceGuard] = None
        self._force_quit = False
        self._lock = threading.Lock()
        self._logs: List[Dict[str, str]] = []
        self._latest_records: List[Dict] = []
        self._latest_date_str: str = datetime.now().strftime("%d/%m/%Y")
        self._source_records: Dict[str, List[Dict]] = {"EVN": [], "TDVN": []}
        self._source_status: Dict[str, Dict[str, Any]] = {
            "EVN": {"status": "idle", "message": "Chưa tải", "count": 0},
            "TDVN": {"status": "idle", "message": "Chưa tải", "count": 0},
        }

        # Auto-sync dung threading.Event de dung tuc thi khong bi treo time.sleep(60)
        self._auto_sync_running = False
        self._auto_sync_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._auto_sync_thread: Optional[threading.Thread] = None

        self.tray = SystemTrayManager(
            on_show_window=self.show_window_from_tray,
            on_sync_now=lambda: self.sync_latest(self._latest_date_str),
            on_quit=self.full_quit,
        )

        # Tu dong kiem tra & dong bo lai duong dan Registry Autostart neu thu muc da doi
        try:
            sync_res = windows_autostart.sync_autostart_if_needed()
            if sync_res.get("updated"):
                self._record_log(
                    f"Đã tự cập nhật đường dẫn Khởi động cùng Windows: {sync_res.get('new_command')}",
                    "success",
                )
        except Exception:
            pass

        self._record_log("Hệ thống Thủy Văn Đại Ninh (IObit UI v16 + Service Account) đã sẵn sàng.", "info")

    # ======================================================================
    # THREAD-SAFE UI DISPATCH & LOGGING
    # ======================================================================
    def _emit_js(self, call_expr: str) -> None:
        win = self._window
        if win is None or self._force_quit:
            return
        try:
            win.evaluate_js(f"if (window.AppEvents) {{ {call_expr}; }}")
        except Exception:
            pass

    def _record_log(self, msg: str, level: str = "info") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        with self._lock:
            self._logs.append({"ts": ts, "msg": msg, "level": level})
            if len(self._logs) > 400:
                self._logs.pop(0)
        self._emit_js(
            f"window.AppEvents.onLog({json.dumps(ts)}, {json.dumps(msg)}, {json.dumps(level)})"
        )

    def _notify_tray(self, title: str, message: str, is_error: bool = False) -> None:
        if not HAS_PYSTRAY:
            return
        if is_error and not self.cfg.get("notify_on_error", True):
            return
        if not is_error and not self.cfg.get("notify_on_success", True):
            return
        timeout_sec = int(self.cfg.get("notification_timeout_seconds", 10))
        self.tray.notify(title, message, timeout=timeout_sec)

    def _set_busy(self, busy: bool) -> None:
        self._emit_js(f"window.AppEvents.onBusyChanged({json.dumps(bool(busy))})")

    def _toast(self, msg: str, toast_type: str = "success") -> None:
        self._emit_js(
            f"window.AppEvents.onToast({json.dumps(msg)}, {json.dumps(toast_type)})"
        )

    def _make_gsync(self) -> GoogleSheetSync:
        return GoogleSheetSync(
            spreadsheet_id=self.cfg.get("spreadsheet_id"),
            sheet_name=self.cfg.get("sheet_name", "daininh"),
            archive_sheet_name=self.cfg.get("archive_sheet_name", "data_daininh"),
            tdvn_sheet_name=self.cfg.get("tdvn_sheet_name", "daininh_thuydienvn"),
        )

    def _rebuild_crawlers(self) -> None:
        res_id = int(self.cfg.get("reservoir_id", 45))
        res_name = str(self.cfg.get("reservoir_name", "Đại Ninh"))
        self.crawler = DaiNinhCrawler(reservoir_id=res_id, reservoir_name=res_name)
        self.tdvn_crawler = ThuyDienVNCrawler(
            hc_uuid=str(self.cfg.get("tdvn_uuid", DEFAULT_TDVN_UUID)),
            username=str(self.cfg.get("tdvn_username", "")),
            password=str(self.cfg.get("tdvn_password", "")),
        )
        self.tdvn_schedule = TdvnScheduleTracker()
        self._evn_day_cache: Dict[str, List[Dict]] = {}

    def _crawl_all_sources(
        self,
        date_str: str,
        emit_ui: bool = True,
        run_evn: bool = True,
        run_tdvn: bool = True,
        include_next_day_01h: bool = True,
    ) -> Dict[str, Any]:
        """Chay song song 2 luong EVN va thuydienvietnam.vn (TDVN); ho tro bo qua nguon dung cache khi auto_sync."""
        today_str = datetime.now().strftime("%d/%m/%Y")

        def _run_evn():
            if not run_evn:
                cached_evn = list(self._evn_day_cache.get(date_str) or [])
                latest = cached_evn[-1].get("gio_yeu_cau", "") if cached_evn else ""
                prev_st = self._source_status.get("EVN", {}) if self._latest_date_str == date_str else {}
                return {
                    "ok": bool(cached_evn) or prev_st.get("status") != "err",
                    "status": "ok" if cached_evn else prev_st.get("status", "warn"),
                    "records": cached_evn,
                    "latest_time": latest,
                    "message": prev_st.get("message") or (
                        f"EVN (cache): {len(cached_evn)} mốc ngày {date_str}"
                        if cached_evn
                        else f"EVN chưa có số liệu ngày {date_str}"
                    ),
                }
            try:
                recs = self.crawler.crawl_date(date_str)
                valid = [r for r in recs if r.get("Htl") is not None or r.get("Qve") is not None]
                errs = [r.get("error") for r in recs if r.get("error")]
                if valid:
                    if date_str == today_str:
                        self._evn_day_cache = {date_str: valid}
                    latest = valid[-1].get("gio_yeu_cau", "")
                    return {
                        "ok": True,
                        "status": "ok",
                        "records": valid,
                        "latest_time": latest,
                        "message": f"EVN: {len(valid)} mốc ngày {date_str} (mới nhất: {latest})",
                    }
                if errs:
                    return {
                        "ok": False,
                        "status": "err",
                        "records": [],
                        "latest_time": "",
                        "message": f"EVN lỗi kết nối: {errs[0]}",
                    }
                if date_str == today_str and date_str not in self._evn_day_cache:
                    self._evn_day_cache = {date_str: []}
                return {
                    "ok": True,
                    "status": "warn",
                    "records": [],
                    "latest_time": "",
                    "message": f"EVN chưa có số liệu ngày {date_str}",
                }
            except Exception as ex:
                return {
                    "ok": False,
                    "status": "err",
                    "records": [],
                    "latest_time": "",
                    "message": f"EVN lỗi: {ex}",
                }

        def _run_tdvn():
            if not self.cfg.get("tdvn_enabled", True):
                return {
                    "ok": False,
                    "status": "warn",
                    "records": [],
                    "next_day_01h": None,
                    "latest_time": "",
                    "message": "TDVN đang tắt trong Cài đặt",
                }
            if not self.tdvn_crawler.is_configured():
                return {
                    "ok": False,
                    "status": "warn",
                    "records": [],
                    "next_day_01h": None,
                    "latest_time": "",
                    "message": "TDVN chưa cấu hình tài khoản",
                }
            if not run_tdvn:
                cached_tdvn = self.tdvn_schedule.get_cached_records(date_str)
                latest = cached_tdvn[-1].get("gio_yeu_cau", "") if cached_tdvn else ""
                return {
                    "ok": True,
                    "status": "ok" if cached_tdvn else "warn",
                    "records": cached_tdvn,
                    "next_day_01h": None,
                    "latest_time": latest,
                    "message": (
                        f"TDVN (cache): {len(cached_tdvn)}/4 mốc ngày {date_str} (mới nhất: {latest})"
                        if cached_tdvn
                        else f"TDVN: chờ tới khung giờ quét ngày {date_str}"
                    ),
                }
            try:
                res = self.tdvn_crawler.crawl_date(date_str, include_next_day_01h=include_next_day_01h)
                if date_str == today_str:
                    self.tdvn_schedule.record_fetch_result(
                        datetime.now(),
                        res.get("records") or [],
                        date_str=date_str,
                        count_attempt=True,
                    )
                return res
            except Exception as ex:
                if date_str == today_str:
                    self.tdvn_schedule.record_fetch_result(
                        datetime.now(),
                        [],
                        date_str=date_str,
                        count_attempt=True,
                    )
                return {
                    "ok": False,
                    "status": "err",
                    "records": [],
                    "next_day_01h": None,
                    "latest_time": "",
                    "message": f"TDVN lỗi: {ex}",
                }

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_evn = pool.submit(_run_evn)
            f_tdvn = pool.submit(_run_tdvn)
            res_evn = f_evn.result()
            res_tdvn = f_tdvn.result()

        evn_recs = res_evn.get("records") or []
        tdvn_recs = res_tdvn.get("records") or []

        if emit_ui:
            self._latest_date_str = date_str
            self._latest_records = evn_recs
            self._source_records = {
                "EVN": evn_recs,
                "TDVN": tdvn_recs,
            }
            self._source_status = {
                "EVN": {
                    "status": res_evn.get("status", "err"),
                    "message": res_evn.get("message", ""),
                    "count": len(evn_recs),
                    "latest_time": res_evn.get("latest_time", ""),
                },
                "TDVN": {
                    "status": res_tdvn.get("status", "err"),
                    "message": res_tdvn.get("message", ""),
                    "count": len(tdvn_recs),
                    "latest_time": res_tdvn.get("latest_time", ""),
                },
            }

            payload = {
                "date": date_str,
                "sources": self._source_records,
                "status": self._source_status,
            }
            self._emit_js(f"window.AppEvents.onMultiSourceUpdated({json.dumps(payload)})")

        return {
            "date": date_str,
            "EVN": res_evn,
            "TDVN": res_tdvn,
        }

    def _sync_all_sources_to_sheets(self, gsync: GoogleSheetSync, date_str: str, multi_res: Dict[str, Any]) -> Dict[str, Any]:
        """
        Cap nhat 2 sheet nguon (daininh co bu TDVN + cot K = 'Nguon', daininh_thuydienvn)
        cung ngay date_str (chong lech ngay), roi tong hop vao data_daininh.
        """
        evn_recs = multi_res["EVN"].get("records") or []
        tdvn_recs = multi_res["TDVN"].get("records") or []
        tdvn_next = multi_res["TDVN"].get("next_day_01h")

        # Luon dung lai cache TDVN trong ngay neu nguon TDVN chua duoc goi lai o chu ky nay
        if not tdvn_recs and self.cfg.get("tdvn_enabled", True):
            tdvn_recs = self.tdvn_schedule.get_cached_records(date_str)

        daily_res = gsync.sync_daily_with_fallback(
            evn_records=evn_recs,
            tdvn_records=tdvn_recs,
            tdvn_next_01h=tdvn_next,
            date_str=date_str,
        )
        evn_cnt = int(daily_res.get("evn_rows", 0))
        daininh_tdvn_cnt = int(daily_res.get("tdvn_rows", 0))

        tdvn_cnt = 0
        if self.cfg.get("tdvn_enabled", True) and self.tdvn_crawler.is_configured():
            try:
                tdvn_cnt = gsync.sync_thuydienvn_records(tdvn_recs, date_str)
            except Exception as ex:
                self._record_log(f"Cảnh báo ghi sheet '{self.cfg.get('tdvn_sheet_name', 'daininh_thuydienvn')}': {ex}", "warning")

        arc_res = gsync.merge_and_sync_archive(
            date_str=date_str,
            evn_records=evn_recs,
            tdvn_records=tdvn_recs,
            tdvn_next_01h=tdvn_next,
        )
        return {
            "evn_cnt": evn_cnt,
            "daininh_tdvn_cnt": daininh_tdvn_cnt,
            "tdvn_cnt": tdvn_cnt,
            "archive_cells": arc_res.get("updated_cells", 0),
            "archive_note": arc_res.get("note", ""),
        }

    # ======================================================================
    # WINDOW & TRAY LIFECYCLE
    # ======================================================================
    def attach_window(self, window: webview.Window) -> None:
        self._window = window
        window.events.closing += self._on_window_closing

    def _on_window_closing(self) -> Optional[bool]:
        if self._force_quit:
            return True
        if self.cfg.get("minimize_to_tray_on_close", True) and HAS_PYSTRAY:
            self.tray.start()
            if self._window:
                try:
                    self._window.hide()
                except Exception:
                    pass
            self._notify_tray("Thủy Văn Đại Ninh", "Ứng dụng đang chạy ẩn dưới khay hệ thống.")
            return False
        self.full_quit()
        return True

    def show_window_from_tray(self) -> None:
        # @FIXED: Bat cua so dang an/thu nho len phia truoc khi bam Shortcut hoac Tray - Do not remove
        if self._window:
            try:
                self._window.show()
                self._window.restore()
                bring_process_window_to_front(os.getpid())
                # Nhay on_top ngan de Windows 10/11 luon dua cua so len tren cung
                self._window.on_top = True

                def _clear_on_top():
                    time.sleep(0.15)
                    try:
                        if self._window and not self._force_quit:
                            self._window.on_top = False
                    except Exception:
                        pass

                threading.Thread(target=_clear_on_top, daemon=True).start()
            except Exception:
                pass

    def full_quit(self) -> None:
        if self._force_quit:
            return
        self._force_quit = True
        self._auto_sync_running = False
        self._stop_event.set()
        self.tray.stop()
        if self._instance_guard is not None:
            try:
                self._instance_guard.release()
            except Exception:
                pass
        if self._window:
            try:
                self._window.destroy()
            except Exception:
                pass

    def on_webview_loaded(self) -> None:
        """Chay sau khi pywebview khoi dong thanh cong."""
        if HAS_PYSTRAY and (self.start_minimized or self.cfg.get("minimize_to_tray_on_close", True)):
            self.tray.start()
        if self.start_minimized:
            self.start_auto_sync(persist=False)
            self._record_log("Đã khởi động ở chế độ chạy ẩn (--minimized) và tự bật đồng bộ theo giờ.", "success")
            self._notify_tray("Thủy Văn Đại Ninh", "Đã khởi chạy ngầm cùng Windows và bật tự động đồng bộ.")
        elif self.cfg.get("auto_sync_enabled", False):
            # @FIXED: Tu khoi phuc trang thai che do tu dong da luu trong config.json - Do not remove
            self.start_auto_sync(persist=False)

    # ======================================================================
    # JS BRIDGE API (Exposed via pywebview js_api)
    # ======================================================================
    def get_initial_state(self) -> Dict[str, Any]:
        with self._lock:
            logs_copy = list(self._logs)
        return {
            "config": self.cfg,
            "data_dir": str(self.data_dir),
            "install_dir": str(get_install_dir()),
            "build_info": get_build_info(),
            "service_account": self.auth_mgr.get_connection_status(verify_remote=False),
            "autostart": windows_autostart.get_autostart_status(),
            "auto_sync_running": self._auto_sync_running,
            "source_status": self._source_status,
            "source_records": self._source_records,
            "logs": logs_copy,
        }

    def start_background_bootstrap(self) -> Dict[str, Any]:
        """Tai du lieu ngay hom nay va xac minh Service Account ngam de khong chan UI."""
        def worker():
            d_str = datetime.now().strftime("%d/%m/%Y")
            self._latest_date_str = d_str
            # 1. Kiem tra ket noi Service Account (neu da nap khoa)
            sa_local = self.auth_mgr.get_connection_status(verify_remote=False)
            if sa_local.get("has_key"):
                st_remote = self.auth_mgr.get_connection_status(
                    spreadsheet_id=self.cfg.get("spreadsheet_id"),
                    verify_remote=True,
                )
                self._emit_js(f"window.AppEvents.onServiceAccountStatus({json.dumps(st_remote)})")
                if st_remote.get("connected"):
                    self._record_log(
                        f"Google Service Account kết nối thành công tới '{st_remote.get('sheet_title')}' ({st_remote.get('client_email')}).",
                        "success",
                    )
                else:
                    self._record_log(f"Cảnh báo Service Account: {st_remote.get('error')}", "warning")

            # 2. Cao song song 2 nguon ngay hom nay hien thi len bang
            self._record_log(f"Đang tải số liệu 2 nguồn (EVN / TDVN) ngày {d_str}...", "info")
            try:
                multi = self._crawl_all_sources(d_str)
                self._record_log(
                    f"Kết quả tải: {multi['EVN'].get('message')} | {multi['TDVN'].get('message')}",
                    "info",
                )
                if self.auth_mgr.has_service_account():
                    try:
                        gsync = self._make_gsync()
                        sres = self._sync_all_sources_to_sheets(gsync, d_str, multi)
                        note = f" [{sres['archive_note']}]" if sres.get("archive_note") else ""
                        bu_txt = f" (+{sres['daininh_tdvn_cnt']} bù TDVN)" if sres.get("daininh_tdvn_cnt") else ""
                        self._record_log(
                            f"Tự đồng bộ khởi động ngày {d_str}: daininh={sres['evn_cnt']} EVN{bu_txt}, TDVN={sres['tdvn_cnt']}, Lưu trữ={sres['archive_cells']} ô{note}.",
                            "success",
                        )
                    except Exception as e:
                        self._record_log(f"Chưa thể đồng bộ khởi động lên Google Sheet: {e}", "warning")
            except Exception as e:
                self._record_log(f"Lỗi tải số liệu 2 nguồn ban đầu: {e}", "error")

            # 3. Tu dong kiem tra cap nhat ngam (neu da cau hinh update_source)
            upd_src = (self.cfg.get("update_source") or "").strip()
            gh_tok = (self.cfg.get("github_token") or "").strip()
            if upd_src:
                try:
                    u_res = updater.check_for_updates(upd_src, github_token=gh_tok)
                    if u_res.get("ok"):
                        self._emit_js(f"window.AppEvents.onUpdateCheckResult({json.dumps(u_res)})")
                        if u_res.get("has_update"):
                            self._record_log(
                                f"Phát hiện bản cập nhật mới v{u_res.get('remote_version')} tại nguồn cập nhật!",
                                "success",
                            )
                except Exception:
                    pass

        threading.Thread(target=worker, daemon=True, name="BootstrapWorker").start()
        return {"ok": True}

    def set_theme(self, theme: str) -> Dict[str, Any]:
        if theme in ("classic", "white"):
            self.cfg["theme"] = theme
            save_config(self.cfg)
        return {"ok": True}

    def open_google_sheet(self) -> Dict[str, Any]:
        url = (self.cfg.get("spreadsheet_url") or "").strip()
        if url:
            webbrowser.open(url)
            self._record_log(f"Đã mở Google Sheet trên trình duyệt.", "info")
            return {"ok": True}
        return {"ok": False, "error": "Chưa cấu hình đường dẫn Google Sheet."}

    def open_output_dir(self) -> Dict[str, Any]:
        out_dir = get_output_dir(self.cfg.get("output_dir", "output"))
        try:
            os.startfile(str(out_dir))
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def open_data_dir(self) -> Dict[str, Any]:
        try:
            os.startfile(str(self.data_dir))
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def save_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        try:
            url = str(payload.get("spreadsheet_url", "")).strip()
            sheet_name = str(payload.get("sheet_name", "daininh")).strip() or "daininh"
            archive_name = str(payload.get("archive_sheet_name", "data_daininh")).strip() or "data_daininh"
            tdvn_sheet_name = str(payload.get("tdvn_sheet_name", self.cfg.get("tdvn_sheet_name", "daininh_thuydienvn"))).strip() or "daininh_thuydienvn"
            res_id = int(payload.get("reservoir_id", 45))
            res_name = str(payload.get("reservoir_name", "Đại Ninh")).strip() or "Đại Ninh"

            sp_id = self.cfg.get("spreadsheet_id", "1svsI6nDeHqInJ_P0wzIFCv5W1R34ZAK0udFRjKY54K8")
            sp_match = re.search(r"/d/([a-zA-Z0-9-_]+)", url)
            if sp_match:
                sp_id = sp_match.group(1)

            self.cfg["spreadsheet_url"] = url
            self.cfg["spreadsheet_id"] = sp_id
            self.cfg["sheet_name"] = sheet_name
            self.cfg["archive_sheet_name"] = archive_name
            self.cfg["tdvn_sheet_name"] = tdvn_sheet_name
            self.cfg["reservoir_id"] = res_id
            self.cfg["reservoir_name"] = res_name
            save_config(self.cfg)

            self._rebuild_crawlers()
            self._record_log(
                f"Đã lưu cấu hình: Hồ={res_name} (ID:{res_id}), Sheet={sheet_name}, TDVN={tdvn_sheet_name}, Lưu trữ={archive_name}.",
                "success",
            )
            return {"ok": True, "config": self.cfg}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def save_tdvn_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Luu cau hinh nguon du phong thuydienvietnam.vn cuc bo (khong ghi mat khau ra log)."""
        try:
            self.cfg["tdvn_enabled"] = bool(payload.get("tdvn_enabled", True))
            self.cfg["tdvn_uuid"] = str(payload.get("tdvn_uuid", DEFAULT_TDVN_UUID)).strip() or DEFAULT_TDVN_UUID
            self.cfg["tdvn_username"] = str(payload.get("tdvn_username", "")).strip()
            if "tdvn_password" in payload:
                self.cfg["tdvn_password"] = str(payload.get("tdvn_password") or "")
            if payload.get("tdvn_sheet_name"):
                self.cfg["tdvn_sheet_name"] = str(payload.get("tdvn_sheet_name")).strip() or "daininh_thuydienvn"
            save_config(self.cfg)
            self._rebuild_crawlers()
            self.tdvn_schedule.reset()
            state_txt = "BẬT" if self.cfg["tdvn_enabled"] else "TẮT"
            self._record_log(
                f"Đã lưu cấu hình nguồn dự phòng thuydienvietnam.vn ({state_txt}, user='{self.cfg['tdvn_username'] or 'trống'}').",
                "success",
            )
            return {"ok": True, "config": self.cfg}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def test_tdvn_login(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Kiem tra dang nhap thuydienvietnam.vn tren Worker Thread."""
        if isinstance(payload, dict):
            self.save_tdvn_settings(payload)

        def worker():
            res = self.tdvn_crawler.test_login()
            self._emit_js(f"window.AppEvents.onTdvnTestResult({json.dumps(res)})")
            if res.get("ok"):
                msg = (
                    f"Đăng nhập thuydienvietnam.vn thành công ({res.get('username')}) — "
                    f"Hồ {res.get('reservoir_name')} | Mới nhất: {res.get('latest_time')} (Htl={res.get('latest_htl')}m)."
                )
                self._record_log(msg, "success")
                self._toast(msg, "success")
            else:
                err = res.get("error") or "Không thể đăng nhập thuydienvietnam.vn."
                self._record_log(f"Kiểm tra thuydienvietnam.vn thất bại: {err}", "error")
                self._toast(err, "danger")

        threading.Thread(target=worker, daemon=True, name="TestTDVNWorker").start()
        return {"ok": True}

    def set_option(self, key: str, value: bool) -> Dict[str, Any]:
        allowed = {"minimize_to_tray_on_close", "notify_on_success", "notify_on_error"}
        if key not in allowed:
            return {"ok": False, "error": "Tùy chọn không hợp lệ."}
        self.cfg[key] = bool(value)
        save_config(self.cfg)
        if key == "minimize_to_tray_on_close" and value and HAS_PYSTRAY:
            self.tray.start()
        return {"ok": True}

    def set_autostart(self, enabled: bool) -> Dict[str, Any]:
        ok = windows_autostart.set_autostart(bool(enabled))
        if ok:
            self.cfg["start_with_windows"] = bool(enabled)
            save_config(self.cfg)
            st = windows_autostart.get_autostart_status()
            self._record_log(
                f"Đã {'BẬT' if enabled else 'TẮT'} khởi động cùng Windows.",
                "success",
            )
            return {"ok": True, "autostart": st}
        return {"ok": False, "error": "Không thể ghi thiết lập vào Windows Registry."}

    # ======================================================================
    # SERVICE ACCOUNT ACTIONS
    # ======================================================================
    def import_service_account_dialog(self) -> Dict[str, Any]:
        if not self._window:
            return {"ok": False, "error": "Cửa sổ chưa sẵn sàng."}
        try:
            dialog_type = getattr(webview, "FileDialog", None)
            mode = dialog_type.OPEN if dialog_type else webview.OPEN_DIALOG
            result = self._window.create_file_dialog(
                mode,
                allow_multiple=False,
                file_types=("JSON Files (*.json)", "All files (*.*)"),
            )
            if not result:
                return {"ok": False, "canceled": True}
            file_path = result[0] if isinstance(result, (list, tuple)) else result
            info = self.auth_mgr.import_service_account_file(file_path)
            st = self.auth_mgr.get_connection_status(verify_remote=False)
            self._record_log(
                f"Đã nạp khóa Google Service Account: {info.get('client_email')}.",
                "success",
            )
            # Xac minh quyen Sheet ngam ngay sau khi nap
            self.verify_service_account_remote()
            return {"ok": True, "status": st}
        except Exception as e:
            self._record_log(f"Lỗi nạp file Service Account JSON: {e}", "error")
            return {"ok": False, "error": str(e)}

    def import_service_account_text(self, raw_json: str) -> Dict[str, Any]:
        try:
            info = self.auth_mgr.import_service_account_json(raw_json)
            st = self.auth_mgr.get_connection_status(verify_remote=False)
            self._record_log(
                f"Đã lưu khóa Service Account thủ công: {info.get('client_email')}.",
                "success",
            )
            self.verify_service_account_remote()
            return {"ok": True, "status": st}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def verify_service_account_remote(self) -> Dict[str, Any]:
        def worker():
            st = self.auth_mgr.get_connection_status(
                spreadsheet_id=self.cfg.get("spreadsheet_id"),
                verify_remote=True,
            )
            self._emit_js(f"window.AppEvents.onServiceAccountStatus({json.dumps(st)})")
            if st.get("verified_remote"):
                msg = f"Kết nối thành công tới Google Sheet '{st.get('sheet_title')}'!"
                self._record_log(msg, "success")
                self._toast(msg, "success")
            else:
                err = st.get("error") or "Không thể xác minh kết nối Google Sheet."
                self._record_log(f"Kiểm tra Service Account thất bại: {err}", "error")
                self._toast(err, "danger")

        threading.Thread(target=worker, daemon=True, name="VerifySAWorker").start()
        return {"ok": True}

    def disconnect_service_account(self) -> Dict[str, Any]:
        try:
            self.auth_mgr.disconnect()
            st = self.auth_mgr.get_connection_status(verify_remote=False)
            self._record_log("Đã xóa file khóa Google Service Account trên máy này.", "warning")
            return {"ok": True, "status": st}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ======================================================================
    # IN-PLACE AUTO-UPDATER ACTIONS (PUBLIC & PRIVATE GITHUB REPO)
    # ======================================================================
    def save_update_source(self, source: str, github_token: Optional[str] = None) -> Dict[str, Any]:
        self.cfg["update_source"] = (source or "").strip()
        if github_token is not None:
            self.cfg["github_token"] = str(github_token).strip()
        save_config(self.cfg)
        tok_state = "có GitHub Token" if self.cfg.get("github_token") else "không dùng Token"
        self._record_log(
            f"Đã lưu nguồn cập nhật: {self.cfg['update_source'] or '(trống)'} ({tok_state}).",
            "info",
        )
        return {"ok": True}

    def browse_update_folder(self) -> Dict[str, Any]:
        if not self._window:
            return {"ok": False, "error": "Cửa sổ chưa sẵn sàng."}
        try:
            dialog_type = getattr(webview, "FileDialog", None)
            mode = dialog_type.FOLDER if dialog_type else webview.FOLDER_DIALOG
            result = self._window.create_file_dialog(mode)
            if not result:
                return {"ok": False, "canceled": True}
            folder = result[0] if isinstance(result, (list, tuple)) else result
            self.cfg["update_source"] = str(folder)
            save_config(self.cfg)
            return {"ok": True, "path": str(folder)}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def check_app_update(self, source: str = "", github_token: Optional[str] = None) -> Dict[str, Any]:
        src = (source or self.cfg.get("update_source") or "").strip()
        tok = (
            str(github_token).strip()
            if github_token is not None
            else str(self.cfg.get("github_token") or "").strip()
        )

        def worker():
            res = updater.check_for_updates(src, github_token=tok)
            self._emit_js(f"window.AppEvents.onUpdateCheckResult({json.dumps(res)})")
            if res.get("ok"):
                if res.get("has_update"):
                    self._record_log(
                        f"Có phiên bản mới v{res.get('remote_version')} (build {res.get('remote_build_id')}).",
                        "success",
                    )
                else:
                    self._record_log(
                        f"Đang dùng bản mới nhất v{res.get('current_version')} (build {res.get('current_build_id')}).",
                        "info",
                    )
            else:
                self._record_log(f"Kiểm tra cập nhật: {res.get('error')}", "warning")

        threading.Thread(target=worker, daemon=True, name="CheckUpdateWorker").start()
        return {"ok": True}

    def _run_update_worker(
        self,
        package_source: str,
        is_remote_url: bool,
        expected_sha256: str,
        new_version: str,
        use_octet_stream: bool = False,
    ) -> None:
        def progress_cb(pct: int, msg: str):
            self._emit_js(
                f"window.AppEvents.onUpdateProgress({int(pct)}, {json.dumps(msg)}, false, false)"
            )

        tok = str(self.cfg.get("github_token") or "").strip()
        self._record_log(f"Bắt đầu cập nhật tại chỗ từ: {package_source}", "info")
        res = updater.prepare_and_launch_inplace_update(
            package_source=package_source,
            is_remote_url=is_remote_url,
            expected_sha256=expected_sha256,
            new_version=new_version,
            github_token=tok,
            use_octet_stream=use_octet_stream,
            progress_cb=progress_cb,
        )
        if res.get("ok") and res.get("restarting"):
            self._record_log(res.get("message", "Đang khởi động lại để hoàn tất cập nhật..."), "success")
            self._emit_js(
                f"window.AppEvents.onUpdateProgress(100, {json.dumps(res.get('message', ''))}, false, false)"
            )
            time.sleep(0.8)
            self.full_quit()
        else:
            err = res.get("error") or "Cập nhật thất bại."
            self._record_log(err, "error")
            self._emit_js(
                f"window.AppEvents.onUpdateProgress(0, {json.dumps(err)}, true, true)"
            )

    def apply_app_update(
        self,
        package_source: str,
        is_remote_url: bool = False,
        expected_sha256: str = "",
        new_version: str = "",
        use_octet_stream: bool = False,
    ) -> Dict[str, Any]:
        if not package_source:
            return {"ok": False, "error": "Không có đường dẫn gói cập nhật."}
        threading.Thread(
            target=self._run_update_worker,
            args=(package_source, bool(is_remote_url), expected_sha256, new_version, bool(use_octet_stream)),
            daemon=True,
            name="ApplyUpdateWorker",
        ).start()
        return {"ok": True}

    def apply_update_from_zip_dialog(self) -> Dict[str, Any]:
        if not self._window:
            return {"ok": False, "error": "Cửa sổ chưa sẵn sàng."}
        try:
            dialog_type = getattr(webview, "FileDialog", None)
            mode = dialog_type.OPEN if dialog_type else webview.OPEN_DIALOG
            result = self._window.create_file_dialog(
                mode,
                allow_multiple=False,
                file_types=("Gói cập nhật ZIP (*.zip)", "All files (*.*)"),
            )
            if not result:
                return {"ok": False, "canceled": True}
            zip_path = result[0] if isinstance(result, (list, tuple)) else result
            threading.Thread(
                target=self._run_update_worker,
                args=(str(zip_path), False, "", ""),
                daemon=True,
                name="ManualZipUpdateWorker",
            ).start()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ======================================================================
    # CRAWL & SYNC OPERATIONS (ALL ON WORKER THREADS)
    # ======================================================================
    @staticmethod
    def _validate_date(date_str: str) -> str:
        d = (date_str or "").strip() or datetime.now().strftime("%d/%m/%Y")
        datetime.strptime(d, "%d/%m/%Y")
        return d

    def sync_selected_date(self, date_str: str) -> Dict[str, Any]:
        try:
            d_str = self._validate_date(date_str)
        except ValueError:
            return {"ok": False, "error": "Định dạng ngày phải là dd/mm/yyyy (ví dụ: 11/12/2026)."}

        def worker():
            self._set_busy(True)
            try:
                self._latest_date_str = d_str
                self._record_log(f"Đang cào song song 2 nguồn (EVN / TDVN) cho ngày {d_str}...", "info")
                t0 = time.time()
                multi = self._crawl_all_sources(d_str)
                evn_data = multi["EVN"].get("records") or []
                self._record_log(
                    f"Hoàn tất cào 2 nguồn trong {time.time() - t0:.2f}s — {multi['EVN'].get('message')} | {multi['TDVN'].get('message')}",
                    "info",
                )

                # Xuat Excel & CSV cuc bo (uu tien EVN, fallback TDVN neu EVN trong)
                export_data = evn_data or (multi["TDVN"].get("records") or [])
                if export_data:
                    try:
                        out_dir = get_output_dir(self.cfg.get("output_dir", "output"))
                        clean_date = d_str.replace("/", "-")
                        self.crawler.export_excel(export_data, out_dir / f"ThuyDien_DaiNinh_{clean_date}.xlsx")
                        self.crawler.export_csv(export_data, out_dir / f"ThuyDien_DaiNinh_{clean_date}.csv")
                        self._record_log(f"Đã xuất Excel & CSV vào thư mục output ({clean_date}).", "info")
                    except PermissionError:
                        self._record_log(
                            "Cảnh báo: Không thể ghi đè file Excel/CSV vì file đang mở. Vẫn tiếp tục đồng bộ Google Sheet.",
                            "warning",
                        )
                    except Exception as ex_io:
                        self._record_log(f"Cảnh báo xuất file cục bộ: {ex_io}", "warning")

                self._record_log("Đang đồng bộ 2 sheet nguồn & tổng hợp sang data_daininh...", "info")
                gsync = self._make_gsync()
                sres = self._sync_all_sources_to_sheets(gsync, d_str, multi)
                note = f" | Cột I: {sres['archive_note']}" if sres.get("archive_note") else ""
                bu_txt = f" (+{sres['daininh_tdvn_cnt']} bù TDVN)" if sres.get("daininh_tdvn_cnt") else ""
                msg = (
                    f"Đồng bộ ngày {d_str} xong — daininh: {sres['evn_cnt']} EVN{bu_txt}, "
                    f"TDVN: {sres['tdvn_cnt']}, "
                    f"Lưu trữ: {sres['archive_cells']} ô{note}"
                )
                self._record_log(msg, "success")
                self._toast(msg, "success")
                self._notify_tray("Thủy Văn Đại Ninh", msg)
            except Exception as e:
                err = f"Lỗi đồng bộ ngày {d_str}: {e}"
                self._record_log(err, "error")
                self._toast(err, "danger")
                self._notify_tray("Lỗi Đồng Bộ", str(e), is_error=True)
            finally:
                self._set_busy(False)

        threading.Thread(target=worker, daemon=True, name="SyncDateWorker").start()
        return {"ok": True}

    def sync_latest(self, date_str: str = "") -> Dict[str, Any]:
        try:
            d_str = self._validate_date(date_str)
        except ValueError:
            d_str = datetime.now().strftime("%d/%m/%Y")

        def worker():
            self._set_busy(True)
            try:
                self._record_log(f"Đang cập nhật mới nhất từ 2 nguồn (EVN / TDVN) cho ngày {d_str}...", "info")
                multi = self._crawl_all_sources(d_str)
                gsync = self._make_gsync()
                sres = self._sync_all_sources_to_sheets(gsync, d_str, multi)

                evn_recs = multi["EVN"].get("records") or []
                tdvn_recs = multi["TDVN"].get("records") or []
                latest_item = (evn_recs[-1] if evn_recs else None) or (tdvn_recs[-1] if tdvn_recs else None)
                if latest_item:
                    msg = (
                        f"Đã cập nhật {latest_item.get('gio_yeu_cau')} "
                        f"(Htl={latest_item.get('Htl')}m, Qve={latest_item.get('Qve')} m³/s) — "
                        f"EVN:{sres['evn_cnt']} | TDVN:{sres['tdvn_cnt']}"
                    )
                    self._record_log(msg, "success")
                    self._toast(msg, "success")
                    self._notify_tray("Thủy Văn Đại Ninh", msg)
                else:
                    msg = f"Chưa có dữ liệu mới cho ngày {d_str} ở cả 2 nguồn."
                    self._record_log(msg, "warning")
                    self._toast(msg, "warning")
            except Exception as e:
                err = f"Lỗi đồng bộ giờ mới nhất: {e}"
                self._record_log(err, "error")
                self._toast(err, "danger")
                self._notify_tray("Lỗi Đồng Bộ", str(e), is_error=True)
            finally:
                self._set_busy(False)

        threading.Thread(target=worker, daemon=True, name="SyncLatestWorker").start()
        return {"ok": True}

    def export_local_files(self, date_str: str = "") -> Dict[str, Any]:
        try:
            d_str = self._validate_date(date_str)
        except ValueError:
            return {"ok": False, "error": "Định dạng ngày phải là dd/mm/yyyy."}

        def worker():
            self._set_busy(True)
            try:
                data = self._latest_records if (self._latest_records and self._latest_date_str == d_str) else self.crawler.crawl_date(d_str)
                if not data:
                    self._toast(f"Không có số liệu ngày {d_str} để xuất.", "warning")
                    return
                out_dir = get_output_dir(self.cfg.get("output_dir", "output"))
                clean_date = d_str.replace("/", "-")
                xl = out_dir / f"ThuyDien_DaiNinh_{clean_date}.xlsx"
                cs = out_dir / f"ThuyDien_DaiNinh_{clean_date}.csv"
                self.crawler.export_excel(data, xl)
                self.crawler.export_csv(data, cs)
                msg = f"Đã xuất Excel & CSV ngày {d_str} vào thư mục output!"
                self._record_log(f"{msg} ({xl.name})", "success")
                self._toast(msg, "success")
            except PermissionError:
                err = "File Excel/CSV đang được mở bởi ứng dụng khác. Hãy đóng file rồi thử lại."
                self._record_log(err, "error")
                self._toast(err, "danger")
            except Exception as e:
                self._record_log(f"Lỗi xuất file: {e}", "error")
                self._toast(f"Lỗi xuất file: {e}", "danger")
            finally:
                self._set_busy(False)

        threading.Thread(target=worker, daemon=True, name="ExportWorker").start()
        return {"ok": True}

    def sync_archive_date(self, date_str: str = "") -> Dict[str, Any]:
        try:
            d_str = self._validate_date(date_str)
        except ValueError:
            return {"ok": False, "error": "Định dạng ngày phải là dd/mm/yyyy."}

        def worker():
            self._set_busy(True)
            try:
                arc_name = self.cfg.get("archive_sheet_name", "data_daininh")
                self._record_log(f"Đang đồng bộ 3 mốc (07h, 16h, 24h) ngày {d_str} từ 2 nguồn sang '{arc_name}'...", "info")
                multi = self._crawl_all_sources(d_str)
                gsync = self._make_gsync()
                sres = self._sync_all_sources_to_sheets(gsync, d_str, multi)
                cnt = sres.get("archive_cells", 0)
                if cnt == 0:
                    cnt = gsync.sync_daininh_sheet_to_archive()
                note = f" ({sres['archive_note']})" if sres.get("archive_note") else ""
                msg = f"Đã đồng bộ {cnt} ô ngày {d_str} sang sheet '{arc_name}'{note}!"
                self._record_log(msg, "success")
                self._toast(msg, "success")
            except Exception as e:
                err = f"Lỗi đồng bộ sheet lưu trữ: {e}"
                self._record_log(err, "error")
                self._toast(err, "danger")
            finally:
                self._set_busy(False)

        threading.Thread(target=worker, daemon=True, name="SyncArchiveWorker").start()
        return {"ok": True}

    def sync_archive_from_daily_sheet(self) -> Dict[str, Any]:
        def worker():
            self._set_busy(True)
            try:
                gsync = self._make_gsync()
                cnt = gsync.sync_daininh_sheet_to_archive()
                msg = f"Đã chép {cnt} ô từ sheet ngày sang '{self.cfg.get('archive_sheet_name', 'data_daininh')}'!"
                self._record_log(msg, "success")
                self._toast(msg, "success")
            except Exception as e:
                err = f"Lỗi chép sang sheet lưu trữ: {e}"
                self._record_log(err, "error")
                self._toast(err, "danger")
            finally:
                self._set_busy(False)

        threading.Thread(target=worker, daemon=True, name="SyncFromSheetWorker").start()
        return {"ok": True}

    def run_backfill(self, start_date: str, end_date: str) -> Dict[str, Any]:
        try:
            s_d = self._validate_date(start_date)
            e_d = self._validate_date(end_date)
            if datetime.strptime(s_d, "%d/%m/%Y") > datetime.strptime(e_d, "%d/%m/%Y"):
                return {"ok": False, "error": "Từ ngày không được lớn hơn Đến ngày."}
        except ValueError:
            return {"ok": False, "error": "Định dạng ngày phải là dd/mm/yyyy!"}

        def worker():
            arc_name = self.cfg.get("archive_sheet_name", "data_daininh")
            self._emit_js(
                f"window.AppEvents.onBackfillProgress({json.dumps(f'Đang cào & điền bù từ {s_d} đến {e_d}...')}, false, false)"
            )
            self._record_log(f"Bắt đầu điền bù quá khứ từ {s_d} đến {e_d} sang '{arc_name}'...", "info")
            try:
                gsync = self._make_gsync()
                tdvn_arg = self.tdvn_crawler if self.cfg.get("tdvn_enabled", True) else None
                cnt = gsync.backfill_archive_range(
                    s_d,
                    e_d,
                    crawler=self.crawler,
                    tdvn_crawler=tdvn_arg,
                )
                msg = f"Hoàn thành điền bù! Đã cập nhật {cnt} ô từ {s_d} đến {e_d} sang '{arc_name}'."
                self._record_log(msg, "success")
                self._emit_js(
                    f"window.AppEvents.onBackfillProgress({json.dumps(msg)}, true, false)"
                )
            except Exception as e:
                err = f"Lỗi điền bù: {e}"
                self._record_log(err, "error")
                self._emit_js(
                    f"window.AppEvents.onBackfillProgress({json.dumps(err)}, true, true)"
                )

        threading.Thread(target=worker, daemon=True, name="BackfillWorker").start()
        return {"ok": True}

    # ======================================================================
    # AUTO-SYNC LOOP (threading.Event -> dung tuc thi)
    # ======================================================================
    # @FIXED: Khoa thread-safe + luu trang thai auto_sync_enabled vao config.json de khoi phuc khi mo lai - Do not remove
    def start_auto_sync(self, persist: bool = True) -> None:
        with self._auto_sync_lock:
            if self._auto_sync_running:
                self._emit_js("window.AppEvents.onAutoSyncChanged(true)")
                return
            self._auto_sync_running = True
            self._stop_event.clear()
            if persist:
                self.cfg["auto_sync_enabled"] = True
                save_config(self.cfg)
            self._auto_sync_thread = threading.Thread(
                target=self._auto_sync_worker,
                daemon=True,
                name="AutoSyncWorker",
            )
            self._auto_sync_thread.start()
        self._emit_js("window.AppEvents.onAutoSyncChanged(true)")
        self._record_log("ĐÃ BẬT chế độ tự động đồng bộ theo giờ (theo dõi EVN 24/7).", "success")

    def stop_auto_sync(self, persist: bool = True) -> None:
        with self._auto_sync_lock:
            if not self._auto_sync_running:
                self._emit_js("window.AppEvents.onAutoSyncChanged(false)")
                return
            self._auto_sync_running = False
            self._stop_event.set()
            if persist:
                self.cfg["auto_sync_enabled"] = False
                save_config(self.cfg)
        self._emit_js("window.AppEvents.onAutoSyncChanged(false)")
        self._record_log("ĐÃ TẮT chế độ tự động đồng bộ.", "warning")

    def toggle_auto_sync(self) -> Dict[str, Any]:
        with self._auto_sync_lock:
            should_start = not self._auto_sync_running
        if should_start:
            self.start_auto_sync(persist=True)
        else:
            self.stop_auto_sync(persist=True)
        return {"ok": True, "running": self._auto_sync_running}

    def _auto_sync_worker(self) -> None:
        last_signature: Optional[str] = None
        last_synced_date: Optional[str] = None
        last_evn_time: str = ""
        last_evn_sync_ts: float = 0.0
        while self._auto_sync_running and not self._stop_event.is_set():
            try:
                now = datetime.now()
                now_ts = time.time()
                d_str = now.strftime("%d/%m/%Y")
                interval_sec = max(int(self.cfg.get("sync_interval_minutes", 60)) * 60, 300)
                is_new_day = (d_str != last_synced_date)

                # 1. EVN chay hang gio nhu binh thuong (kiem tra nhanh moc moi)
                evn_item = None
                try:
                    evn_item = self.crawler.crawl_latest()
                except Exception:
                    evn_item = None

                evn_time = evn_item.get("gio_yeu_cau", "") if (evn_item and evn_item.get("Htl") is not None) else ""
                need_evn = (
                    is_new_day
                    or (bool(evn_time) and evn_time != last_evn_time)
                    or ((now_ts - last_evn_sync_ts) >= interval_sec)
                )

                # 2. TDVN chi goi khi co moc den han (+15p) chua co du lieu (retry 15p/2h dau toi da 6 lan -> 60p/lan)
                tdvn_active = bool(self.cfg.get("tdvn_enabled", True) and self.tdvn_crawler.is_configured())
                need_tdvn = False
                tdvn_reason = ""
                if tdvn_active:
                    need_tdvn, _missing_slots, tdvn_reason = self.tdvn_schedule.should_fetch(now)

                if is_new_day or need_evn or need_tdvn:
                    parts_log = []
                    if need_evn:
                        parts_log.append("EVN")
                    if need_tdvn:
                        parts_log.append(f"TDVN ({tdvn_reason})")
                    if is_new_day and not parts_log:
                        parts_log.append("đồng bộ template ngày mới")
                    self._record_log(f"[Tự động] Chu kỳ {d_str}: {', '.join(parts_log)}...", "info")

                    multi = self._crawl_all_sources(
                        d_str,
                        emit_ui=True,
                        run_evn=need_evn,
                        run_tdvn=need_tdvn,
                        include_next_day_01h=False,
                    )
                    if need_evn:
                        last_evn_sync_ts = now_ts
                        evn_latest_now = multi["EVN"].get("latest_time", "")
                        if evn_latest_now:
                            last_evn_time = evn_latest_now

                    evn_recs_now = multi["EVN"].get("records") or []
                    tdvn_recs_now = multi["TDVN"].get("records") or self.tdvn_schedule.get_cached_records(d_str)
                    sig = "|".join(
                        [
                            d_str,
                            f"EVN:{len(evn_recs_now)}:{multi['EVN'].get('latest_time', '')}",
                            f"TDVN:{len(tdvn_recs_now)}:{multi['TDVN'].get('latest_time', '')}",
                        ]
                    )

                    if self.auth_mgr.has_service_account() and (is_new_day or sig != last_signature):
                        gsync = self._make_gsync()
                        sres = self._sync_all_sources_to_sheets(gsync, d_str, multi)
                        bu_txt = f" (+{sres['daininh_tdvn_cnt']} bù TDVN)" if sres.get("daininh_tdvn_cnt") else ""
                        self._record_log(
                            f"[Tự động] Đồng bộ ngày {d_str}: daininh={sres['evn_cnt']} EVN{bu_txt}, TDVN={sres['tdvn_cnt']}, Lưu trữ={sres['archive_cells']} ô.",
                            "success",
                        )
                        last_synced_date = d_str
                        last_signature = sig
                        if evn_recs_now or tdvn_recs_now:
                            self._notify_tray("Thủy Văn Đại Ninh", f"Đã tự động cập nhật dữ liệu ngày {d_str}!")
                    elif is_new_day:
                        last_synced_date = d_str

                    # 3. Tu bu 24:00 ngay hom qua D sang data_daininh ngay khi lay duoc moc 01:00 hom nay (D+1)
                    if self.auth_mgr.has_service_account() and not self.tdvn_schedule.is_yesterday_24h_backfilled(d_str):
                        tdvn_01h_today = self.tdvn_schedule.get_hour_record(d_str, "01:00")
                        if tdvn_01h_today is not None or (evn_recs_now and now.hour >= 1):
                            try:
                                y_str = (now - timedelta(days=1)).strftime("%d/%m/%Y")
                                y_evn_recs = self.crawler.crawl_key_hours(y_str)
                                y_tdvn_recs: List[Dict] = []
                                if tdvn_active:
                                    y_td_res = self.tdvn_crawler.crawl_date(y_str, include_next_day_01h=False)
                                    y_tdvn_recs = y_td_res.get("records") or []
                                gsync_y = self._make_gsync()
                                y_arc = gsync_y.merge_and_sync_archive(
                                    date_str=y_str,
                                    evn_records=y_evn_recs,
                                    tdvn_records=y_tdvn_recs,
                                    tdvn_next_01h=tdvn_01h_today,
                                )
                                if y_arc.get("updated_cells", 0) > 0:
                                    self._record_log(
                                        f"[Tự động] Đã điền bù {y_arc['updated_cells']} ô ngày {y_str} ({y_arc.get('note', '')}).",
                                        "info",
                                    )
                                has_y_evn_24h = any(
                                    str(r.get("gio_yeu_cau", "")).endswith("24:00")
                                    and (r.get("Htl") is not None or r.get("Qve") is not None)
                                    for r in y_evn_recs
                                )
                                if tdvn_01h_today is not None or has_y_evn_24h:
                                    self.tdvn_schedule.mark_yesterday_24h_backfilled(d_str, True)
                            except Exception as e_y:
                                self._record_log(f"[Tự động] Cảnh báo điền bù ngày hôm qua: {e_y}", "warning")
            except Exception as e:
                self._record_log(f"[Tự động lỗi]: {e}", "error")
                self._notify_tray("Lỗi Tự Động Đồng Bộ", str(e), is_error=True)

            # Cho 60s nhung se tinh day ngay lap tuc khi nguoi dung bam Dung / Thoat
            self._stop_event.wait(60)


def main() -> None:
    start_minimized = "--minimized" in sys.argv

    # @FIXED: Khoa Single-Instance; bam shortcut khi app dang chay se bat cua so hien co len thay vi mo them - Do not remove
    instance_guard = SingleInstanceGuard()
    if not instance_guard.acquire():
        if not start_minimized:
            instance_guard.notify_existing_instance()
        sys.exit(0)

    app = ThuyVanDesktopApp(start_minimized=start_minimized)
    app._instance_guard = instance_guard
    instance_guard.start_listener(
        on_activate=app.show_window_from_tray,
        on_quit=app.full_quit,
    )

    res_dir = get_resource_dir()
    ui_index = res_dir / "ui" / "index.html"
    ico_path = res_dir / "app_icon.ico"
    webview_storage = get_data_dir() / "webview_cache"
    webview_storage.mkdir(parents=True, exist_ok=True)

    # @FIXED: pywebview phuc vu UI tren cong co dinh 127.0.0.1:42001 nen Edge WebView2 cache cung index.html/app.js/app.css cu sau khi auto-update - Do not remove
    try:
        cur_build = get_build_info()
        cur_sig = f"{cur_build.get('version', '')}|{cur_build.get('build_id', '')}"
        marker_file = webview_storage / ".last_build_id"
        prev_sig = marker_file.read_text(encoding="utf-8").strip() if marker_file.is_file() else ""
        if prev_sig != cur_sig:
            eb_default = webview_storage / "EBWebView" / "Default"
            for sub in ("Cache", "Code Cache", "Service Worker"):
                target = eb_default / sub
                if target.exists():
                    shutil.rmtree(target, ignore_errors=True)
            marker_file.write_text(cur_sig, encoding="utf-8")
    except Exception:
        pass

    if not ui_index.is_file():
        msg = f"Không tìm thấy giao diện ứng dụng tại: {ui_index}"
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, msg, "Lỗi khởi động", 0x10)
        except Exception:
            print(msg)
        sys.exit(1)

    window = webview.create_window(
        title="Thủy Văn Đại Ninh — Giám Sát & Đồng Bộ EVN",
        url=str(ui_index),
        js_api=app,
        width=1160,
        height=740,
        min_size=(960, 640),
        resizable=True,
        hidden=start_minimized,
        background_color="#0A0A0A",
    )
    app.attach_window(window)

    try:
        webview.start(
            func=app.on_webview_loaded,
            gui="edgechromium",
            http_server=True,
            private_mode=False,
            storage_path=str(webview_storage),
            icon=str(ico_path) if ico_path.is_file() else None,
            debug="--debug" in sys.argv,
        )
    except Exception as e:
        err_msg = (
            f"Không thể khởi chạy giao diện Edge WebView2:\n{e}\n\n"
            "Nếu máy tính Windows 10 chưa có Microsoft Edge WebView2 Runtime, "
            "vui lòng tải miễn phí từ Microsoft (Evergreen Bootstrapper) và cài đặt lại."
        )
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, err_msg, "Lỗi WebView2 Runtime", 0x10)
        except Exception:
            print(err_msg)
        sys.exit(1)
    finally:
        app.full_quit()


if __name__ == "__main__":
    main()
