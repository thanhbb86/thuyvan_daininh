"""
Module: installer/uninstaller.py
Trinh go cai dat sach (Uninstall.exe) cho ung dung Thuy Van Dai Ninh.
Xoa Shortcut Desktop/Start Menu, Registry Autostart, Registry Uninstall,
tuy chon xoa du lieu %LOCALAPPDATA%\\ThuyVanDaiNinh va tu xoa thu muc cai dat.
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
import winreg

APP_NAME = "Thủy Văn Đại Ninh"
UNINSTALL_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ThuyVanDaiNinh"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAMES = ("ThuyVanDaiNinhSyncApp", "ThuyDienDaiNinhSyncApp")
DATA_FOLDER_NAME = "ThuyVanDaiNinh"


def get_install_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_data_dir() -> Path:
    local_appdata = os.environ.get("LOCALAPPDATA")
    base = Path(local_appdata) if local_appdata else (Path.home() / "AppData" / "Local")
    return base / DATA_FOLDER_NAME


def remove_shortcuts() -> None:
    # Desktop shortcut (dung Win32 API SHGetFolderPathW de bat dung E:\Desktop / OneDrive\Desktop)
    candidates = [
        Path.home() / "Desktop",
        Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop",
    ]
    try:
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(0, 0x0010, 0, 0, buf) == 0 and buf.value:
            candidates.insert(0, Path(buf.value))
    except Exception:
        pass
    if os.environ.get("OneDrive"):
        candidates.append(Path(os.environ["OneDrive"]) / "Desktop")

    for desk in candidates:
        if desk and desk.is_dir():
            lnk = desk / f"{APP_NAME}.lnk"
            if lnk.exists():
                try:
                    lnk.unlink()
                except OSError:
                    pass

    # Start Menu folder
    appdata = os.environ.get("APPDATA")
    if appdata:
        sm_dir = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME
        if sm_dir.exists():
            shutil.rmtree(sm_dir, ignore_errors=True)


def remove_registry_entries() -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            for name in RUN_VALUE_NAMES:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
    except OSError:
        pass

    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_PATH)
    except OSError:
        pass


def stop_running_app() -> None:
    """Gui lenh IPC QUIT lich su qua instance.json de app dang chay an tu thoat (khong dung taskkill /F)."""
    # @FIXED: Dung IPC QUIT qua loopback 127.0.0.1 tranh False Positive Kaspersky PDM
    inst_file = get_data_dir() / "instance.json"
    if inst_file.is_file():
        try:
            info = json.loads(inst_file.read_text(encoding="utf-8"))
            port = int(info.get("port") or 0)
            pid = int(info.get("pid") or 0)
            if port > 0:
                with socket.create_connection(("127.0.0.1", port), timeout=1.5) as s:
                    s.settimeout(1.5)
                    s.sendall(b"QUIT\n")
                    s.recv(32)
                if pid:
                    SYNCHRONIZE = 0x00100000
                    h = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, pid)
                    if h:
                        try:
                            ctypes.windll.kernel32.WaitForSingleObject(h, 5000)
                        finally:
                            ctypes.windll.kernel32.CloseHandle(h)
                time.sleep(0.5)
        except Exception:
            pass


def schedule_self_delete(install_dir: Path) -> None:
    """Chay cmd an de doi Uninstall.exe thoat roi xoa sach thu muc cai dat."""
    # An toan: chi cho phep xoa neu khong phai thu muc goc o dia hoac thu muc he thong
    resolved = install_dir.resolve()
    if len(resolved.parts) <= 1 or resolved.name.lower() in ("windows", "system32", "users", "program files", "program files (x86)"):
        return
    cmd = f'ping 127.0.0.1 -n 3 > nul & rmdir /S /Q "{resolved}"'
    try:
        subprocess.Popen(
            ["cmd.exe", "/C", cmd],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass


class UninstallerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Gỡ cài đặt — {APP_NAME}")
        self.geometry("480x270")
        self.resizable(False, False)
        self.configure(bg="#0A0A0A")

        self.install_dir = get_install_dir()
        self.data_dir = get_data_dir()
        self.var_remove_data = tk.BooleanVar(value=False)

        self._build_ui()

    def _build_ui(self) -> None:
        card = tk.Frame(self, bg="#191919", padx=24, pady=20)
        card.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        tk.Label(
            card,
            text=f"Gỡ cài đặt {APP_NAME}",
            font=("Segoe UI", 14, "bold"),
            fg="#FFFFFF",
            bg="#191919",
        ).pack(anchor=tk.W)

        tk.Label(
            card,
            text=f"Thư mục cài đặt: {self.install_dir}",
            font=("Segoe UI", 9),
            fg="#989898",
            bg="#191919",
            wraplength=400,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(6, 14))

        chk = tk.Checkbutton(
            card,
            text="Xóa luôn dữ liệu cấu hình, khóa Service Account và tệp xuất trong AppData",
            variable=self.var_remove_data,
            font=("Segoe UI", 9),
            fg="#D9D9D9",
            bg="#191919",
            activebackground="#191919",
            activeforeground="#FFFFFF",
            selectcolor="#0A0A0A",
            wraplength=390,
            justify=tk.LEFT,
        )
        chk.pack(anchor=tk.W, pady=(0, 18))

        btn_row = tk.Frame(card, bg="#191919")
        btn_row.pack(fill=tk.X, side=tk.BOTTOM)

        tk.Button(
            btn_row,
            text="Hủy",
            font=("Segoe UI", 10, "bold"),
            bg="#333333",
            fg="#D9D9D9",
            activebackground="#3B3B3B",
            relief=tk.FLAT,
            padx=18,
            pady=7,
            cursor="hand2",
            command=self.destroy,
        ).pack(side=tk.RIGHT, padx=(10, 0))

        tk.Button(
            btn_row,
            text="Gỡ cài đặt ngay",
            font=("Segoe UI", 10, "bold"),
            bg="#FF0054",
            fg="#FFFFFF",
            activebackground="#D90047",
            relief=tk.FLAT,
            padx=18,
            pady=7,
            cursor="hand2",
            command=self.run_uninstall,
        ).pack(side=tk.RIGHT)

    def run_uninstall(self) -> None:
        if not messagebox.askyesno("Xác nhận", f"Bạn có chắc chắn muốn gỡ cài đặt {APP_NAME}?"):
            return
        stop_running_app()
        remove_shortcuts()
        remove_registry_entries()

        if self.var_remove_data.get() and self.data_dir.exists():
            shutil.rmtree(self.data_dir, ignore_errors=True)

        messagebox.showinfo("Hoàn tất", f"Đã gỡ cài đặt {APP_NAME} thành công!")
        if getattr(sys, "frozen", False):
            schedule_self_delete(self.install_dir)
        self.destroy()


if __name__ == "__main__":
    app = UninstallerApp()
    app.mainloop()
