"""
Module: app_paths.py
Quan ly tap trung duong dan tai nguyen (resource_dir), duong dan du lieu Sandbox (data_dir)
va ghi file nguyen tu (Atomic File Write) cho ca che do ma nguon Python va ban cai dat .EXE.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import uuid
from pathlib import Path
from typing import Any, Union

APP_DATA_FOLDER_NAME = "ThuyVanDaiNinh"


def is_frozen() -> bool:
    """Kiem tra ung dung co dang chay tu ban dong goi PyInstaller (.exe) hay khong."""
    return bool(getattr(sys, "frozen", False))


def get_install_dir() -> Path:
    """Thu muc chua file thuc thi (.exe) hoac thu muc goc ma nguon."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_resource_dir() -> Path:
    """
    Thu muc chua tai nguyen chi-doc (ui/, app_icon.ico, app_logo.png).
    PyInstaller >= 6 dat datas vao sys._MEIPASS (thu muc _internal).
    """
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_data_dir() -> Path:
    """
    Thu muc luu du lieu doc/ghi (config.json, service_account.json, output/).
    - Khi chay ma nguon Python: giu nguyen tai thu muc goc du an.
    - Khi chay ban cai dat .EXE tren o C: luu vao %LOCALAPPDATA%\\ThuyVanDaiNinh
      de tranh loi PermissionError va tuan thu chuan Windows Sandbox.
    """
    if not is_frozen():
        return Path(__file__).resolve().parent

    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        base = Path(local_appdata)
    else:
        base = Path.home() / "AppData" / "Local"

    data_dir = base / APP_DATA_FOLDER_NAME
    data_dir.mkdir(parents=True, exist_ok=True)

    # Seed file cau hinh / khoa tu thu muc cai dat hoac resource neu lan dau chay
    for seed_name in ("config.json", "service_account.json"):
        target = data_dir / seed_name
        if not target.exists():
            for candidate_root in (get_install_dir(), get_resource_dir()):
                src = candidate_root / seed_name
                if src.is_file():
                    try:
                        shutil.copy2(src, target)
                    except Exception:
                        pass
                    break

    return data_dir


def get_app_dir() -> str:
    """Ham tuong thich nguoc: tra ve duong dan thu muc du lieu dang chuoi."""
    return str(get_data_dir())


def get_output_dir(subdir: str = "output") -> Path:
    """Tra ve thu muc xuat Excel/CSV trong vung data_dir va tu dong tao neu chua co."""
    sub = Path(subdir)
    out_dir = sub if sub.is_absolute() else (get_data_dir() / sub)
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def atomic_write_bytes(target_path: Union[str, Path], data: bytes) -> None:
    """Ghi du lieu nhi phan theo co che nguyen tu (.tmp -> os.replace)."""
    target = Path(target_path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with open(tmp_path, "wb") as f:
            f.write(data)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(tmp_path, target)
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise


def atomic_write_text(
    target_path: Union[str, Path],
    content: str,
    encoding: str = "utf-8",
) -> None:
    """Ghi file van ban theo co che nguyen tu (.tmp -> os.replace)."""
    atomic_write_bytes(target_path, content.encode(encoding))


def atomic_write_json(
    target_path: Union[str, Path],
    obj: Any,
    indent: int = 2,
) -> None:
    """Ghi file JSON UTF-8 theo co che nguyen tu."""
    text = json.dumps(obj, ensure_ascii=False, indent=indent)
    atomic_write_text(target_path, text, encoding="utf-8")
