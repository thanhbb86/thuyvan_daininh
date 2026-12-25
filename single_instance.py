"""
Module: single_instance.py
Dam bao ung dung chi chay duy nhat 1 phien ban (Single-Instance) tren Windows.
Khi nguoi dung bam Shortcut Desktop luc app dang chay (hoac dang an duoi System Tray),
instance moi se gui tin hieu IPC 'SHOW' + trao quyen AllowSetForegroundWindow
de bat cua so dang chay len phia truoc roi thoat ngay lap tuc.
"""

from __future__ import annotations

import ctypes
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from app_paths import atomic_write_json, get_data_dir

MUTEX_NAME = "Local\\ThuyVanDaiNinh_SingleInstance_Mutex_v1"
ERROR_ALREADY_EXISTS = 183
INSTANCE_FILE_NAME = "instance.json"


def _allow_foreground_for_pid(pid: int) -> None:
    """Trao quyen dua cua so len phia truoc cho tien trinh dang chay (Windows 10/11)."""
    if sys.platform != "win32" or not pid:
        return
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(int(pid))
    except Exception:
        pass


def bring_process_window_to_front(pid: int, title_keyword: str = "Thủy Văn Đại Ninh") -> bool:
    """Tim cua so chinh cua tien trinh (theo PID hoac tieu de) va dua len phia truoc."""
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        SW_RESTORE = 9
        SW_SHOW = 5
        found_hwnds: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def enum_cb(hwnd, _lparam):
            proc_id = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(proc_id))
            if pid and proc_id.value != pid:
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if title_keyword in buf.value:
                    found_hwnds.append(hwnd)
            return True

        user32.EnumWindows(enum_cb, 0)
        for hwnd in found_hwnds:
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
            else:
                user32.ShowWindow(hwnd, SW_SHOW)
            user32.SetForegroundWindow(hwnd)
        return bool(found_hwnds)
    except Exception:
        return False


class SingleInstanceGuard:
    """Quan ly Windows Named Mutex va Loopback IPC listener cho Single-Instance."""

    def __init__(self, mutex_name: str = MUTEX_NAME, data_dir: Optional[Path] = None):
        self.mutex_name = mutex_name
        self.data_dir = Path(data_dir) if data_dir else get_data_dir()
        self.instance_file = self.data_dir / INSTANCE_FILE_NAME
        self._mutex_handle = None
        self._server_sock: Optional[socket.socket] = None
        self._stop_event = threading.Event()
        self._listener_thread: Optional[threading.Thread] = None
        self._is_owner = False

    def acquire(self) -> bool:
        """
        Thu chiem quyen Single-Instance.
        - Tra ve True neu day la instance duy nhat.
        - Tra ve False neu da co mot instance khac dang chay.
        """
        if sys.platform != "win32":
            self._is_owner = True
            return True

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p

        handle = kernel32.CreateMutexW(None, False, self.mutex_name)
        last_err = ctypes.get_last_error()
        if not handle:
            # Khong chan khoi dong neu OS tu choi tao mutex la
            self._is_owner = True
            return True

        if last_err == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            self._is_owner = False
            return False

        self._mutex_handle = handle
        self._is_owner = True
        return True

    def start_listener(
        self,
        on_activate: Callable[[], None],
        on_quit: Optional[Callable[[], None]] = None,
    ) -> int:
        """Mo cong loopback 127.0.0.1 de nhan lenh SHOW (bat cua so) hoac QUIT (thoat sach khi cai/go)."""
        if not self._is_owner or self._server_sock is not None:
            return 0

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 0))
        sock.listen(5)
        sock.settimeout(0.5)
        port = int(sock.getsockname()[1])
        self._server_sock = sock

        try:
            atomic_write_json(
                self.instance_file,
                {"port": port, "pid": os.getpid()},
                indent=2,
            )
        except Exception:
            pass

        def _serve() -> None:
            while not self._stop_event.is_set():
                try:
                    conn, _addr = sock.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                try:
                    with conn:
                        conn.settimeout(1.5)
                        raw = conn.recv(128).decode("utf-8", errors="ignore").strip().upper()
                        if raw.startswith("SHOW"):
                            conn.sendall(b"OK\n")
                            threading.Thread(
                                target=on_activate,
                                daemon=True,
                                name="SingleInstanceActivate",
                            ).start()
                        elif raw.startswith("QUIT") and on_quit is not None:
                            conn.sendall(b"OK\n")
                            threading.Thread(
                                target=on_quit,
                                daemon=True,
                                name="SingleInstanceQuit",
                            ).start()
                except Exception:
                    pass

        self._listener_thread = threading.Thread(
            target=_serve,
            daemon=True,
            name="SingleInstanceIPC",
        )
        self._listener_thread.start()
        return port

    def notify_existing_instance(self, retries: int = 4, timeout: float = 1.5) -> bool:
        """Gui lenh SHOW den instance dang chay de bat cua so hien co len phia truoc."""
        info: dict = {}
        for attempt in range(retries):
            if self.instance_file.is_file():
                try:
                    info = json.loads(self.instance_file.read_text(encoding="utf-8"))
                except Exception:
                    info = {}

            pid = int(info.get("pid") or 0)
            port = int(info.get("port") or 0)

            if pid:
                _allow_foreground_for_pid(pid)

            if port > 0:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s:
                        s.settimeout(timeout)
                        s.sendall(b"SHOW\n")
                        resp = s.recv(32).decode("utf-8", errors="ignore").strip()
                        if resp == "OK":
                            return True
                except OSError:
                    pass

            if attempt < retries - 1:
                time.sleep(0.15)

        # Fallback Win32 neu instance cu chua kip mo socket
        return bring_process_window_to_front(int(info.get("pid") or 0))

    def release(self) -> None:
        """Giai phong socket, xoa instance.json va dong handle Mutex khi thoat han."""
        self._stop_event.set()
        if self._server_sock is not None:
            try:
                self._server_sock.close()
            except OSError:
                pass
            self._server_sock = None

        if self._is_owner and self.instance_file.is_file():
            try:
                data = json.loads(self.instance_file.read_text(encoding="utf-8"))
                if int(data.get("pid") or 0) == os.getpid():
                    self.instance_file.unlink()
            except Exception:
                pass

        if self._mutex_handle is not None and sys.platform == "win32":
            try:
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.CloseHandle(self._mutex_handle)
            except Exception:
                pass
            self._mutex_handle = None
        self._is_owner = False
