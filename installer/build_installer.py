"""
Module: installer/build_installer.py
Script tu dong dong goi tron bo phan phoi & cap nhat tai cho:
    1. dist/ThuyVanDaiNinh/ThuyVanDaiNinh.exe (+ build_meta.json + Uninstall.exe)
    2. dist_installer/ThuyVanDaiNinh_update.zip (goi cap nhat In-Place)
    3. dist_installer/version.json (manifest co version, build_id, sha256)
    4. dist_installer/Setup_ThuyVanDaiNinh.exe (bo cai dat 1-file cho may tinh moi)

Cach dung:
    python installer/build_installer.py                 # Rebuild toan bo
    python installer/build_installer.py --skip-main     # Dung lai dist/ThuyVanDaiNinh co san
    python installer/build_installer.py --notes "Sua giao dien"
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
from version import APP_VERSION  # noqa: E402

INSTALLER_DIR = Path(__file__).resolve().parent
APP_DIST_DIR = ROOT_DIR / "dist" / "ThuyVanDaiNinh"
OUT_INSTALLER_DIR = ROOT_DIR / "dist_installer"
WORK_BUILD_DIR = ROOT_DIR / "build" / "installer_build"
ICON_PATH = ROOT_DIR / "app_icon.ico"
LOGO_PATH = ROOT_DIR / "app_logo.png"
UPDATE_ZIP_NAME = "ThuyVanDaiNinh_update.zip"


def run_step(cmd: list[str], title: str) -> None:
    print(f"\n=== {title} ===")
    print(">>", " ".join(cmd))
    res = subprocess.run(cmd, cwd=str(ROOT_DIR))
    if res.returncode != 0:
        raise RuntimeError(f"That bai o buoc: {title} (exit code {res.returncode})")


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def main() -> None:
    parser = argparse.ArgumentParser(description="Dong goi ThuyVanDaiNinh.exe, goi cap nhat .zip va Setup_ThuyVanDaiNinh.exe")
    parser.add_argument("--skip-main", action="store_true", help="Bo qua build lai ThuyVanDaiNinh.exe neu da co")
    parser.add_argument("--notes", type=str, default="Cập nhật mới nhất (IObit UI v16 + Service Account + Auto-Updater).", help="Ghi chu phat hanh")
    args = parser.parse_args()

    main_exe = APP_DIST_DIR / "ThuyVanDaiNinh.exe"
    if not args.skip_main or not main_exe.is_file():
        run_step(
            ["pyinstaller", "--clean", "--noconfirm", str(ROOT_DIR / "build_exe.spec")],
            "Buoc 1: Build ung dung chinh ThuyVanDaiNinh.exe",
        )

    # Bao dam KHONG co file bi mat nao lot vao goi cai dat / cap nhat
    for secret in ("service_account.json", "credentials.json", "token.json"):
        for p in APP_DIST_DIR.rglob(secret):
            p.unlink()
            print(f"[SECURITY] Da xoa file bi mat khoi dist: {p}")

    # Ghi build_meta.json vao dist/ThuyVanDaiNinh/ de Auto-Updater nhan dien chinh xac ban build
    now = datetime.now()
    build_id = now.strftime("%Y%m%d-%H%M%S")
    built_at = now.strftime("%d/%m/%Y %H:%M:%S")
    build_meta = {
        "version": APP_VERSION,
        "build_id": build_id,
        "built_at": built_at,
        "notes": args.notes,
    }
    (APP_DIST_DIR / "build_meta.json").write_text(
        json.dumps(build_meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Buoc 2: Build Uninstall.exe va dat vao dist/ThuyVanDaiNinh/
    WORK_BUILD_DIR.mkdir(parents=True, exist_ok=True)
    OUT_INSTALLER_DIR.mkdir(parents=True, exist_ok=True)

    run_step(
        [
            "pyinstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--noconsole",
            "--name",
            "Uninstall",
            "--icon",
            str(ICON_PATH),
            "--distpath",
            str(APP_DIST_DIR),
            "--workpath",
            str(WORK_BUILD_DIR / "uninstall"),
            "--specpath",
            str(WORK_BUILD_DIR),
            str(INSTALLER_DIR / "uninstaller.py"),
        ],
        "Buoc 2: Build trinh go cai dat Uninstall.exe",
    )

    # Buoc 3: Nen toan bo dist/ThuyVanDaiNinh/ thanh goi cap nhat ThuyVanDaiNinh_update.zip & payload.zip
    update_zip = OUT_INSTALLER_DIR / UPDATE_ZIP_NAME
    payload_zip = WORK_BUILD_DIR / "payload.zip"
    for z in (update_zip, payload_zip):
        if z.exists():
            z.unlink()

    print("\n=== Buoc 3: Nen goi cap nhat In-Place (ThuyVanDaiNinh_update.zip) ===")
    file_count = 0
    with zipfile.ZipFile(update_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fpath in APP_DIST_DIR.rglob("*"):
            if fpath.is_file():
                arcname = fpath.relative_to(APP_DIST_DIR)
                zf.write(fpath, arcname)
                file_count += 1
    shutil.copy2(update_zip, payload_zip)

    zip_mb = update_zip.stat().st_size / (1024 * 1024)
    zip_sha = compute_sha256(update_zip)
    sha_path = OUT_INSTALLER_DIR / f"{UPDATE_ZIP_NAME}.sha256"
    sha_path.write_text(f"{zip_sha}  {UPDATE_ZIP_NAME}\n", encoding="utf-8")
    print(f"[OK] Da nen {file_count} tep -> {update_zip.name} ({zip_mb:.1f} MB, SHA256={zip_sha[:12]}...)")

    # Xuat manifest version.json cho Auto-Updater
    manifest = {
        "version": APP_VERSION,
        "build_id": build_id,
        "built_at": built_at,
        "file_name": UPDATE_ZIP_NAME,
        "sha256": zip_sha,
        "notes": args.notes,
    }
    manifest_path = OUT_INSTALLER_DIR / "version.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Da xuat manifest cap nhat: {manifest_path}")

    # Buoc 4: Dong goi Setup_ThuyVanDaiNinh.exe (--onefile)
    sep = ";" if os.name == "nt" else ":"
    run_step(
        [
            "pyinstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--noconsole",
            "--name",
            "Setup_ThuyVanDaiNinh",
            "--icon",
            str(ICON_PATH),
            "--add-data",
            f"{payload_zip}{sep}.",
            "--add-data",
            f"{ICON_PATH}{sep}.",
            "--add-data",
            f"{LOGO_PATH}{sep}.",
            "--hidden-import",
            "PIL",
            "--hidden-import",
            "PIL.Image",
            "--hidden-import",
            "PIL.ImageTk",
            "--distpath",
            str(OUT_INSTALLER_DIR),
            "--workpath",
            str(WORK_BUILD_DIR / "setup"),
            "--specpath",
            str(WORK_BUILD_DIR),
            str(INSTALLER_DIR / "setup_wizard.py"),
        ],
        "Buoc 4: Dong goi file cai dat Setup_ThuyVanDaiNinh.exe",
    )

    final_exe = OUT_INSTALLER_DIR / "Setup_ThuyVanDaiNinh.exe"
    if not final_exe.is_file():
        raise RuntimeError("Khong tim thay file Setup_ThuyVanDaiNinh.exe sau khi build!")

    size_mb = final_exe.stat().st_size / (1024 * 1024)
    print("\n============================================================")
    print(f"[THANH CONG] Phien ban v{APP_VERSION} (build {build_id})")
    print(f" - File cai dat moi : {final_exe} ({size_mb:.1f} MB)")
    print(f" - Goi cap nhat ZIP : {update_zip} ({zip_mb:.1f} MB)")
    print(f" - Manifest cap nhat: {manifest_path}")
    print("============================================================")


if __name__ == "__main__":
    main()
