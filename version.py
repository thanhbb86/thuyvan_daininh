"""
Module: version.py
Thong tin phien ban va dinh danh ban build cua ung dung Thuy Van Dai Ninh.
Moi lan build bang installer/build_installer.py hoac release.ps1, build_meta.json se duoc tao tu dong
de he thong Auto-Updater nhan dien chinh xac ban moi ke ca khi sua code nho.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

from app_paths import get_install_dir, get_resource_dir

APP_NAME = "Thủy Văn Đại Ninh"
APP_VERSION = "2.2.0"
DEFAULT_BUILD_ID = "20261211-02"
GITHUB_REPO = "thanhbb86/thuyvan_daininh"
DEFAULT_GITHUB_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"


def get_build_info() -> Dict[str, str]:
    """Doc thong tin phien ban & build_id hien tai (uu tien build_meta.json sinh ra khi dong goi)."""
    info = {
        "app_name": APP_NAME,
        "version": APP_VERSION,
        "build_id": DEFAULT_BUILD_ID,
        "built_at": "",
        "notes": "",
        "github_repo": GITHUB_REPO,
    }
    for root in (get_install_dir(), get_resource_dir(), Path(__file__).resolve().parent):
        meta_file = root / "build_meta.json"
        if meta_file.is_file():
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for k in ("version", "build_id", "built_at", "notes"):
                        if data.get(k):
                            info[k] = str(data[k])
                break
            except Exception:
                pass
    return info
