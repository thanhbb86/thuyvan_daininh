"""
Module: installer/build_installer.py
Script tu dong dong goi tron bo phan phoi & cap nhat tai cho:
    1. dist/ThuyVanDaiNinh/ThuyVanDaiNinh.exe (PyInstaller onedir, KHONG pandas/numpy/tkinter)
    2. dist_installer/ThuyVanDaiNinh_update.zip (+ .sha256)
    3. dist_installer/version.json (manifest co version, build_id, sha256)
    4. dist_installer/Setup_ThuyVanDaiNinh.exe (bien dich bang Inno Setup 6 chuan Windows!)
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
CERTS_DIR = ROOT_DIR / "certs"
ISS_SCRIPT = INSTALLER_DIR / "ThuyVanDaiNinh.iss"
SIGN_SCRIPT = INSTALLER_DIR / "sign_tool.ps1"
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


def find_inno_setup_compiler() -> Path:
    """Tim ISCC.exe cua Inno Setup 6 tren may Windows."""
    from shutil import which

    in_path = which("ISCC.exe") or which("iscc")
    if in_path:
        return Path(in_path)

    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(
        "Khong tim thay Inno Setup 6 (ISCC.exe). "
        "Vui long cai dat bang lenh: winget install JRSoftware.InnoSetup"
    )


def ensure_utf8_bom(file_path: Path) -> None:
    """Inno Setup 6 can UTF-8 BOM de hien thi tieng Viet Unicode chuan."""
    raw = file_path.read_bytes()
    if not raw.startswith(b"\xef\xbb\xbf"):
        file_path.write_bytes(b"\xef\xbb\xbf" + raw)


def sign_executable(exe_path: Path, title: str) -> bool:
    """Ky so tu dong tep .exe bang chung chi tu ky noi bo (installer/sign_tool.ps1)."""
    if not SIGN_SCRIPT.is_file():
        print(f"[WARN] Khong tim thay {SIGN_SCRIPT}, bo qua buoc ky so.")
        return False
    run_step(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SIGN_SCRIPT),
            "-InitCert",
            "-FilePath",
            str(exe_path),
        ],
        title,
    )
    return True


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Dong goi ThuyVanDaiNinh.exe, goi cap nhat .zip va bo cai dat Inno Setup 6 (co tu dong ky so noi bo)"
    )
    parser.add_argument("--skip-main", action="store_true", help="Bo qua build lai ThuyVanDaiNinh.exe neu da co")
    parser.add_argument("--no-sign", action="store_true", help="Bo qua buoc ky so tu dong")
    parser.add_argument(
        "--notes",
        type=str,
        default="Phiên bản mới: gọn nhẹ không cần pandas/numpy, ký số nội bộ và bộ cài chuẩn Inno Setup 6.",
        help="Ghi chu phat hanh",
    )
    args = parser.parse_args()

    iscc = find_inno_setup_compiler()
    print(f"[INFO] Su dung Inno Setup 6: {iscc}")

    main_exe = APP_DIST_DIR / "ThuyVanDaiNinh.exe"
    if not args.skip_main or not main_exe.is_file():
        run_step(
            ["pyinstaller", "--clean", "--noconfirm", str(ROOT_DIR / "build_exe.spec")],
            "Buoc 1: Build ung dung chinh ThuyVanDaiNinh.exe (gon nhe, 0 pandas/numpy)",
        )

    # Bao dam KHONG co file bi mat nao lot vao ban phan phoi
    for secret in ("service_account.json", "credentials.json", "token.json"):
        for p in APP_DIST_DIR.rglob(secret):
            p.unlink()
            print(f"[SECURITY] Da xoa file bi mat khoi dist: {p}")

    # Xoa Uninstall.exe cu neu con sot lai (Inno Setup da tich hop unins000.exe chuan)
    old_uninst = APP_DIST_DIR / "Uninstall.exe"
    if old_uninst.is_file():
        old_uninst.unlink()

    # Ky so ThuyVanDaiNinh.exe TRUOC khi nen .zip va dong goi Inno Setup
    # -> Ca goi Auto-Update (.zip) lan bo cai moi (.exe) deu co chu ky so hop le
    signed_main = False
    if not args.no_sign:
        signed_main = sign_executable(
            main_exe,
            "Buoc 1b: Ky so noi bo ThuyVanDaiNinh.exe (SHA-256 + Timestamp)",
        )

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

    OUT_INSTALLER_DIR.mkdir(parents=True, exist_ok=True)

    # Buoc 2: Nen goi cap nhat In-Place (ThuyVanDaiNinh_update.zip + .sha256 + version.json)
    update_zip = OUT_INSTALLER_DIR / UPDATE_ZIP_NAME
    if update_zip.exists():
        update_zip.unlink()

    print("\n=== Buoc 2: Nen goi cap nhat In-Place (ThuyVanDaiNinh_update.zip) ===")
    file_count = 0
    with zipfile.ZipFile(update_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fpath in APP_DIST_DIR.rglob("*"):
            if fpath.is_file():
                arcname = fpath.relative_to(APP_DIST_DIR)
                zf.write(fpath, arcname)
                file_count += 1

    zip_mb = update_zip.stat().st_size / (1024 * 1024)
    zip_sha = compute_sha256(update_zip)
    sha_path = OUT_INSTALLER_DIR / f"{UPDATE_ZIP_NAME}.sha256"
    sha_path.write_text(f"{zip_sha}  {UPDATE_ZIP_NAME}\n", encoding="utf-8")
    print(f"[OK] Da nen {file_count} tep -> {update_zip.name} ({zip_mb:.1f} MB, SHA256={zip_sha[:12]}...)")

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

    # Buoc 3: Bien dich ThuyVanDaiNinh_Setup_v{APP_VERSION}.exe bang Inno Setup 6 (ISCC.exe)
    setup_exe_name = f"ThuyVanDaiNinh_Setup_v{APP_VERSION}.exe"
    ensure_utf8_bom(ISS_SCRIPT)
    run_step(
        [
            str(iscc),
            f"/DMyAppVersion={APP_VERSION}",
            str(ISS_SCRIPT),
        ],
        f"Buoc 3: Bien dich bo cai dat {setup_exe_name} bang Inno Setup 6",
    )

    final_exe = OUT_INSTALLER_DIR / setup_exe_name
    if not final_exe.is_file():
        raise RuntimeError(f"Khong tim thay file {setup_exe_name} sau khi bien dich Inno Setup!")

    signed_setup = False
    if not args.no_sign:
        signed_setup = sign_executable(
            final_exe,
            f"Buoc 3b: Ky so noi bo {setup_exe_name} (SHA-256 + Timestamp)",
        )

    # Sao chep chung chi cong khai (.cer) & file cai 1-click sang dist_installer/ de tien trien khai may noi bo
    for pub_name in ("ThuyDienDaiNinh_Trust.cer", "Cai_Chung_Chi_Noi_Bo.bat"):
        src_pub = CERTS_DIR / pub_name
        if src_pub.is_file():
            shutil.copy2(src_pub, OUT_INSTALLER_DIR / pub_name)

    size_mb = final_exe.stat().st_size / (1024 * 1024)
    print("\n============================================================")
    print(f"[THANH CONG] Phien ban v{APP_VERSION} (build {build_id}) — Inno Setup 6")
    print(f" - So tep trong goi : {file_count} tep (0 pandas/numpy/tkinter)")
    print(f" - Ky so noi bo     : App={'CO' if signed_main else 'KHONG'} | Setup={'CO' if signed_setup else 'KHONG'}")
    print(f" - File cai dat moi : {final_exe} ({size_mb:.1f} MB)")
    print(f" - Goi cap nhat ZIP : {update_zip} ({zip_mb:.1f} MB)")
    print(f" - Manifest cap nhat: {manifest_path}")
    print("============================================================")


if __name__ == "__main__":
    main()
