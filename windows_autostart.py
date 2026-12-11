r"""
Module: windows_autostart.py
Quan ly tinh nang Khoi dong cung Windows thong qua Registry:
HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run
Ho tro ca che do ma nguon Python (pythonw.exe) va ban dong goi .EXE,
tu dong phat hien & cap nhat lai duong dan neu ung dung bi di chuyen thu muc.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Optional, Union

try:
    import winreg
    HAS_WINREG = True
except ImportError:
    HAS_WINREG = False

REG_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_APP_NAME = "ThuyVanDaiNinhSyncApp"
LEGACY_REG_APP_NAME = "ThuyDienDaiNinhSyncApp"


def get_target_command(exe_override: Optional[Union[str, Path]] = None) -> str:
    """Xac dinh dong lenh Windows chuan de khoi chay ung dung chay ngam (--minimized)."""
    if exe_override is not None:
        exe_path = Path(exe_override).resolve()
        return f'"{exe_path}" --minimized'

    if getattr(sys, "frozen", False):
        exe_path = Path(sys.executable).resolve()
        return f'"{exe_path}" --minimized'

    base_dir = Path(__file__).resolve().parent
    gui_py = base_dir / "gui.py"
    python_exe = Path(sys.executable).resolve()
    pythonw = python_exe.with_name("pythonw.exe")
    launcher = pythonw if pythonw.is_file() else python_exe
    return f'"{launcher}" "{gui_py}" --minimized'


def get_registered_command() -> Optional[str]:
    """Doc gia tri lenh dang dang ky trong Registry Run (neu co)."""
    if not HAS_WINREG or sys.platform != "win32":
        return None

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_READ) as key:
            for reg_name in (REG_APP_NAME, LEGACY_REG_APP_NAME):
                try:
                    val, _ = winreg.QueryValueEx(key, reg_name)
                    if val and str(val).strip():
                        return str(val).strip()
                except FileNotFoundError:
                    continue
    except Exception:
        return None
    return None


def is_autostart_enabled() -> bool:
    """Kiem tra xem ung dung da duoc dang ky khoi dong cung Windows chua."""
    return bool(get_registered_command())


def get_autostart_status() -> Dict:
    """Tra ve chi tiet trang thai Autostart (bat/tat, lenh dang ky, co khop duong dan hien tai khong)."""
    registered = get_registered_command()
    expected = get_target_command()
    enabled = bool(registered)
    is_synced = enabled and (registered.lower() == expected.lower())
    return {
        "supported": bool(HAS_WINREG and sys.platform == "win32"),
        "enabled": enabled,
        "registered_command": registered,
        "expected_command": expected,
        "is_path_synced": is_synced,
    }


def set_autostart(enable: bool = True, exe_override: Optional[Union[str, Path]] = None) -> bool:
    """Bat hoac tat khoi dong cung Windows (luon don key cu neu ton tai)."""
    if not HAS_WINREG or sys.platform != "win32":
        return False

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enable:
                cmd = get_target_command(exe_override=exe_override)
                winreg.SetValueEx(key, REG_APP_NAME, 0, winreg.REG_SZ, cmd)
                try:
                    winreg.DeleteValue(key, LEGACY_REG_APP_NAME)
                except FileNotFoundError:
                    pass
            else:
                for k in (REG_APP_NAME, LEGACY_REG_APP_NAME):
                    try:
                        winreg.DeleteValue(key, k)
                    except FileNotFoundError:
                        pass
        return True
    except Exception:
        return False


def sync_autostart_if_needed() -> Dict:
    """
    Neu Autostart dang bat nhung tro ve duong dan cu (sau khi doi thu muc hoac cai dat ban .EXE moi),
    tu dong cap nhat lai Registry sang duong dan hien tai.
    """
    st = get_autostart_status()
    if st["enabled"] and not st["is_path_synced"]:
        old_cmd = st["registered_command"]
        ok = set_autostart(True)
        return {
            "updated": ok,
            "old_command": old_cmd,
            "new_command": st["expected_command"] if ok else old_cmd,
        }
    return {
        "updated": False,
        "old_command": st["registered_command"],
        "new_command": st["registered_command"],
    }
