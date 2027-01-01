"""
Module: updater.py
Co che Tu Dong Cap Nhat Tai Cho (In-Place Auto-Updater) khong can go bo ung dung cu:
- Ho tro 3 nguon cap nhat linh hoat:
  1. GitHub Releases API (Public Repo & Private Repo voi Fine-Grained Token)
  2. Thu muc cuc bo / Mang LAN hoac URL `version.json` tuy chinh
  3. Chon truc tiep file goi cap nhat `.zip` tu may tinh / USB
- Kiem tra toan ven SHA-256 & cau truc ZIP truoc khi ap dung.
- Sinh script PowerShell chay an doi ung dung thoat -> ghi de tai cho vao thu muc cai dat
  (co sao luu rollback neu loi, giu nguyen 100% config.json, service_account.json, output/, Shortcut & Autostart)
  -> cap nhat Registry DisplayVersion -> tu khoi dong lai ban moi!
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple, Union

from app_paths import get_data_dir, get_install_dir, is_frozen
from version import DEFAULT_GITHUB_RELEASE_API, get_build_info

MAIN_EXE_NAME = "ThuyVanDaiNinh.exe"
UPDATE_ZIP_DEFAULT_NAME = "ThuyVanDaiNinh_update.zip"
UNINSTALL_REG_PATHS = (
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{B4E9A5D2-7C11-4F8A-9E3B-6D2F1A8E9C41}_is1",
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ThuyVanDaiNinh",
)
USER_AGENT = "ThuyVanDaiNinh-Updater/2.3"


def parse_version_tuple(ver: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", str(ver or "0"))
    return tuple(int(n) for n in nums) if nums else (0,)


def is_newer_release(
    current_version: str,
    current_build_id: str,
    remote_version: str,
    remote_build_id: str = "",
) -> bool:
    """Tra ve True neu phien ban moi cao hon HOAC cung phien ban nhung build_id moi hon."""
    cur_t = parse_version_tuple(current_version)
    rem_t = parse_version_tuple(remote_version)
    if rem_t > cur_t:
        return True
    if rem_t == cur_t and remote_build_id and current_build_id and remote_build_id != current_build_id:
        return remote_build_id > current_build_id
    return False


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def _is_github_api_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    return parsed.netloc.lower() in ("api.github.com", "uploads.github.com")


def _build_headers(
    github_token: str = "",
    accept: str = "application/vnd.github+json, application/json, */*",
    is_github_api: bool = False,
) -> Dict[str, str]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": accept,
    }
    if is_github_api:
        headers["X-GitHub-Api-Version"] = "2022-11-28"
    tok = (github_token or "").strip()
    if tok and is_github_api:
        headers["Authorization"] = f"Bearer {tok}"
    return headers


def _http_get_bytes(
    url: str,
    github_token: str = "",
    accept: str = "application/vnd.github+json, application/json, */*",
    timeout: int = 15,
) -> bytes:
    is_gh = _is_github_api_url(url)
    req = urllib.request.Request(
        url,
        headers=_build_headers(github_token=github_token, accept=accept, is_github_api=is_gh),
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
        return resp.read()


class _NoAuthRedirectHandler(urllib.request.HTTPRedirectHandler):
    """
    Khi tai asset tu GitHub Private Repo qua API (Accept: application/octet-stream),
    GitHub redirect 302 sang Amazon S3 pre-signed URL. Go bo header Authorization
    khi chuyen host de tranh loi 400 Bad Request tu S3.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None:
            orig_host = urllib.parse.urlparse(req.full_url).netloc.lower()
            new_host = urllib.parse.urlparse(newurl).netloc.lower()
            if orig_host != new_host:
                new_req.remove_header("Authorization")
                new_req.remove_header("X-GitHub-Api-Version")
                new_req.add_header("Accept", "*/*")
        return new_req


def _download_file(
    url: str,
    dest_path: Path,
    github_token: str = "",
    use_octet_stream: bool = False,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    timeout: int = 15,
) -> None:
    is_gh = _is_github_api_url(url)
    accept = "application/octet-stream" if use_octet_stream else "*/*"
    req = urllib.request.Request(
        url,
        headers=_build_headers(github_token=github_token, accept=accept, is_github_api=is_gh),
    )
    ctx = ssl.create_default_context()
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ctx),
        _NoAuthRedirectHandler(),
    )

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")
    try:
        with opener.open(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            with open(tmp_path, "wb") as out:
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb and total > 0:
                        pct = min(85, 10 + int((downloaded / total) * 75))
                        mb_done = downloaded / (1024 * 1024)
                        mb_tot = total / (1024 * 1024)
                        progress_cb(pct, f"Đang tải bản cập nhật ({mb_done:.1f} / {mb_tot:.1f} MB)...")
        os.replace(tmp_path, dest_path)
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise


def _extract_sha256_from_text(text: str) -> str:
    m = re.search(r"(?:sha-?256\s*[:=]?\s*)?([0-9a-fA-F]{64})\b", text or "")
    return m.group(1).lower() if m else ""


def _parse_manifest(
    raw_data: Dict,
    source_base: str,
    github_token: str = "",
) -> Dict:
    """Chuan hoa manifest tu GitHub Releases API (Public/Private) hoac file version.json."""
    # Truong hop 1: GitHub Releases API (/releases/latest)
    if "tag_name" in raw_data and "assets" in raw_data:
        ver = str(raw_data.get("tag_name", "")).lstrip("vV").strip()
        notes = str(raw_data.get("body", "")).strip()
        published_at = str(raw_data.get("published_at", "")).strip()
        assets = raw_data.get("assets") or []

        zip_asset = None
        sha_asset = None
        for asset in assets:
            name = str(asset.get("name", ""))
            lname = name.lower()
            if lname.endswith(".zip") and zip_asset is None:
                zip_asset = asset
            elif (lname.endswith(".sha256") or lname == "checksums.txt") and sha_asset is None:
                sha_asset = asset

        if not zip_asset:
            raise ValueError("GitHub Release mới nhất không có tệp gói cập nhật .zip.")

        has_token = bool((github_token or "").strip())
        if has_token and zip_asset.get("url"):
            download_url = str(zip_asset["url"])
            use_octet = True
        else:
            download_url = str(zip_asset.get("browser_download_url") or zip_asset.get("url") or "")
            use_octet = _is_github_api_url(download_url)

        sha256_val = ""
        if sha_asset:
            try:
                sha_url = (
                    str(sha_asset["url"])
                    if (has_token and sha_asset.get("url"))
                    else str(sha_asset.get("browser_download_url") or sha_asset.get("url") or "")
                )
                if sha_url:
                    sha_bytes = _http_get_bytes(
                        sha_url,
                        github_token=github_token,
                        accept="application/octet-stream" if _is_github_api_url(sha_url) else "*/*",
                        timeout=15,
                    )
                    sha256_val = _extract_sha256_from_text(sha_bytes.decode("utf-8", errors="ignore"))
            except Exception:
                pass
        if not sha256_val:
            sha256_val = _extract_sha256_from_text(notes)

        return {
            "version": ver,
            "build_id": published_at or ver,
            "notes": notes,
            "package_source": download_url,
            "file_name": str(zip_asset.get("name", UPDATE_ZIP_DEFAULT_NAME)),
            "sha256": sha256_val,
            "is_remote_url": True,
            "use_octet_stream": use_octet,
            "html_url": str(raw_data.get("html_url", "")),
        }

    # Truong hop 2: Manifest version.json chuan cua du an / mang LAN
    ver = str(raw_data.get("version", "")).strip()
    if not ver:
        raise ValueError("File version.json thiếu trường 'version'.")
    build_id = str(raw_data.get("build_id", "")).strip()
    notes = str(raw_data.get("notes", "")).strip()
    sha256 = str(raw_data.get("sha256", "")).strip().lower()
    file_name = str(raw_data.get("file_name") or UPDATE_ZIP_DEFAULT_NAME).strip()
    download_url = str(raw_data.get("download_url", "")).strip()

    is_url = source_base.lower().startswith(("http://", "https://"))
    if download_url:
        pkg_src = download_url
        pkg_is_url = pkg_src.lower().startswith(("http://", "https://"))
    elif is_url:
        pkg_src = urllib.parse.urljoin(source_base.rsplit("/", 1)[0] + "/", file_name)
        pkg_is_url = True
    else:
        base_path = Path(source_base)
        base_dir = base_path if base_path.is_dir() else base_path.parent
        pkg_src = str((base_dir / file_name).resolve())
        pkg_is_url = False

    return {
        "version": ver,
        "build_id": build_id,
        "notes": notes,
        "package_source": pkg_src,
        "file_name": file_name,
        "sha256": sha256,
        "is_remote_url": pkg_is_url,
        "use_octet_stream": False,
        "html_url": "",
    }


def check_for_updates(
    update_source: str = "",
    github_token: str = "",
) -> Dict:
    """
    Kiem tra ban cap nhat tu thu muc cuc bo/LAN hoac URL (version.json / GitHub Releases API Public & Private).
    """
    cur = get_build_info()
    src = (update_source or DEFAULT_GITHUB_RELEASE_API).strip()

    result = {
        "ok": False,
        "current_version": cur["version"],
        "current_build_id": cur["build_id"],
        "has_update": False,
        "can_apply_in_place": is_frozen(),
        "install_dir": str(get_install_dir()),
        "remote_version": None,
        "remote_build_id": None,
        "notes": "",
        "package_source": None,
        "sha256": "",
        "is_remote_url": False,
        "use_octet_stream": False,
        "html_url": "",
        "error": None,
    }

    if not src:
        result["error"] = (
            "Chưa cấu hình Nguồn cập nhật (đường dẫn thư mục dist_installer / mạng LAN "
            "hoặc URL version.json / GitHub Releases)."
        )
        return result

    try:
        if src.lower().startswith(("http://", "https://")):
            manifest_url = src
            if not manifest_url.lower().endswith(".json") and "/releases" not in manifest_url.lower():
                manifest_url = manifest_url.rstrip("/") + "/version.json"
            raw_bytes = _http_get_bytes(manifest_url, github_token=github_token, timeout=15)
            raw_data = json.loads(raw_bytes.decode("utf-8"))
            parsed = _parse_manifest(raw_data, manifest_url, github_token=github_token)
        else:
            p = Path(src)
            manifest_file = p if p.is_file() else (p / "version.json")
            if not manifest_file.is_file():
                raise FileNotFoundError(
                    f"Không tìm thấy tệp 'version.json' tại nguồn cập nhật: {manifest_file}"
                )
            with open(manifest_file, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
            parsed = _parse_manifest(raw_data, str(manifest_file))
            if not parsed["is_remote_url"] and not Path(parsed["package_source"]).is_file():
                raise FileNotFoundError(
                    f"Không tìm thấy gói cập nhật '{parsed['file_name']}' tại: {parsed['package_source']}"
                )

        has_upd = is_newer_release(
            cur["version"],
            cur["build_id"],
            parsed["version"],
            parsed["build_id"],
        )

        result.update(
            {
                "ok": True,
                "has_update": has_upd,
                "remote_version": parsed["version"],
                "remote_build_id": parsed["build_id"],
                "notes": parsed["notes"],
                "package_source": parsed["package_source"],
                "sha256": parsed["sha256"],
                "is_remote_url": parsed["is_remote_url"],
                "use_octet_stream": parsed["use_octet_stream"],
                "html_url": parsed["html_url"],
            }
        )
        return result
    except urllib.error.HTTPError as e:
        if e.code == 404:
            result["error"] = (
                "Không tìm thấy bản phát hành (HTTP 404). "
                "Kiểm tra đã tạo GitHub Release chưa; nếu là Repo Private hãy nhập GitHub Token (Contents: Read-only)."
            )
        elif e.code in (401, 403):
            result["error"] = (
                f"Bị từ chối truy cập GitHub API (HTTP {e.code}). "
                "Kiểm tra lại GitHub Token (hết hạn hoặc thiếu quyền Contents: Read-only)."
            )
        else:
            result["error"] = f"Lỗi HTTP {e.code} khi kiểm tra cập nhật: {e.reason}"
        return result
    except Exception as e:
        result["error"] = f"Không thể kiểm tra cập nhật: {e}"
        return result


def validate_update_zip(zip_path: Path, expected_sha256: str = "") -> None:
    """Xac minh tinh toan ven va cau truc hop le cua goi cap nhat .zip."""
    if not zip_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy gói cập nhật: {zip_path}")

    if expected_sha256:
        actual = compute_sha256(zip_path)
        if actual != expected_sha256.lower():
            raise ValueError(
                f"Mã kiểm tra SHA-256 không khớp (tệp có thể bị lỗi khi tải). "
                f"Kỳ vọng: {expected_sha256[:12]}..., thực tế: {actual[:12]}..."
            )

    if not zipfile.is_zipfile(zip_path):
        raise ValueError("Tệp cập nhật không phải định dạng ZIP hợp lệ.")

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = [n.replace("\\", "/") for n in zf.namelist()]
        if MAIN_EXE_NAME not in names:
            raise ValueError(
                f"Gói cập nhật không hợp lệ: thiếu tệp thực thi '{MAIN_EXE_NAME}' ở thư mục gốc gói ZIP."
            )
        bad = zf.testzip()
        if bad is not None:
            raise ValueError(f"Gói cập nhật bị hỏng ở tệp: {bad}")


def prepare_and_launch_inplace_update(
    package_source: Union[str, Path],
    is_remote_url: bool = False,
    expected_sha256: str = "",
    new_version: str = "",
    github_token: str = "",
    use_octet_stream: bool = False,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Dict:
    """
    Tai / sao chep goi .zip -> kiem tra toan ven -> giai nen vao vung staging
    -> khoi chay PowerShell Updater Helper ghi de truc tiep vao thu muc cai dat
    va khoi dong lai ung dung sau khi ban cu thoat.
    """
    if not is_frozen():
        return {
            "ok": False,
            "error": (
                "Bạn đang chạy từ mã nguồn Python (chế độ phát triển). "
                "Tính năng cập nhật tại chỗ chỉ áp dụng cho bản đã cài đặt (.exe) trên ổ C."
            ),
        }

    install_dir = get_install_dir()
    data_dir = get_data_dir()
    staging_root = data_dir / "update_staging"
    zip_local = staging_root / "update_package.zip"
    extract_dir = staging_root / "extracted"

    try:
        if staging_root.exists():
            shutil.rmtree(staging_root, ignore_errors=True)
        staging_root.mkdir(parents=True, exist_ok=True)

        if is_remote_url:
            if progress_cb:
                progress_cb(10, "Đang tải gói cập nhật từ GitHub / máy chủ...")
            _download_file(
                str(package_source),
                zip_local,
                github_token=github_token,
                use_octet_stream=use_octet_stream,
                progress_cb=progress_cb,
                timeout=15,
            )
        else:
            src_path = Path(package_source)
            if not src_path.is_file():
                raise FileNotFoundError(f"Không tìm thấy tệp gói cập nhật: {src_path}")
            if progress_cb:
                progress_cb(25, "Đang sao chép gói cập nhật vào vùng đệm...")
            shutil.copy2(src_path, zip_local)

        if progress_cb:
            progress_cb(86, "Đang kiểm tra toàn vẹn (SHA-256 & cấu trúc ZIP)...")
        validate_update_zip(zip_local, expected_sha256=expected_sha256)

        if progress_cb:
            progress_cb(92, "Đang giải nén vào vùng đệm an toàn...")
        extract_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_local, "r") as zf:
            zf.extractall(extract_dir)

        if not (extract_dir / MAIN_EXE_NAME).is_file():
            raise FileNotFoundError(f"Không tìm thấy {MAIN_EXE_NAME} sau khi giải nén.")

        meta_in_pkg = extract_dir / "build_meta.json"
        if not new_version and meta_in_pkg.is_file():
            try:
                meta = json.loads(meta_in_pkg.read_text(encoding="utf-8"))
                new_version = str(meta.get("version", "")).strip()
            except Exception:
                pass

        if progress_cb:
            progress_cb(98, "Đang kích hoạt trình cập nhật tại chỗ và khởi động lại ứng dụng...")

        # @FIXED: Dung cmd.exe (.bat) + CREATE_NO_WINDOW|CREATE_NEW_PROCESS_GROUP + stdin=DEVNULL
        # Khong dung CREATE_NO_WINDOW|DETACHED_PROCESS voi powershell.exe vi khien PS chet ngay sau Event 40961 tren Windows 11 GUI app - Do not remove
        helper_bat = Path(tempfile.gettempdir()) / f"thuyvan_apply_update_{os.getpid()}.bat"
        cur_pid = os.getpid()
        main_exe_target = install_dir / MAIN_EXE_NAME
        backup_dir = data_dir / "update_backup_prev"
        log_file = data_dir / "last_update.log"
        wv_cache_default = data_dir / "webview_cache" / "EBWebView" / "Default"

        def bat_esc(s: Union[str, Path]) -> str:
            return str(s).replace("%", "%%")

        reg_inno = f"HKCU\\{UNINSTALL_REG_PATHS[0]}"
        reg_legacy = f"HKCU\\{UNINSTALL_REG_PATHS[1]}"

        bat_content = (
            "@echo off\r\n"
            "chcp 65001 >nul\r\n"
            "setlocal EnableExtensions\r\n"
            f'set "APP_PID={cur_pid}"\r\n'
            f'set "INSTALL_DIR={bat_esc(install_dir)}"\r\n'
            f'set "EXTRACT_DIR={bat_esc(extract_dir)}"\r\n'
            f'set "STAGING_ROOT={bat_esc(staging_root)}"\r\n'
            f'set "BACKUP_DIR={bat_esc(backup_dir)}"\r\n'
            f'set "MAIN_EXE={bat_esc(main_exe_target)}"\r\n'
            f'set "NEW_VERSION={bat_esc(new_version)}"\r\n'
            f'set "LOG_FILE={bat_esc(log_file)}"\r\n'
            f'set "WV_DEFAULT={bat_esc(wv_cache_default)}"\r\n'
            "\r\n"
            'echo [%DATE% %TIME%] Bat dau cap nhat tai cho vao "%INSTALL_DIR%" (cho PID=%APP_PID% thoat)...>>"%LOG_FILE%"\r\n'
            "\r\n"
            "for /L %%I in (1,1,20) do (\r\n"
            '    tasklist /FI "PID eq %APP_PID%" /NH 2>nul | findstr /R /C:" %APP_PID% " >nul\r\n'
            "    if errorlevel 1 goto :pid_exited\r\n"
            "    ping 127.0.0.1 -n 2 >nul\r\n"
            ")\r\n"
            'taskkill /PID %APP_PID% /T /F >nul 2>&1\r\n'
            ":pid_exited\r\n"
            "ping 127.0.0.1 -n 2 >nul\r\n"
            "\r\n"
            'if exist "%BACKUP_DIR%" rmdir /S /Q "%BACKUP_DIR%" >nul 2>&1\r\n'
            'mkdir "%BACKUP_DIR%" >nul 2>&1\r\n'
            'robocopy "%INSTALL_DIR%" "%BACKUP_DIR%" /E /R:2 /W:1 /NFL /NDL /NJH /NJS /NC /NS /NP >nul\r\n'
            "\r\n"
            'robocopy "%EXTRACT_DIR%" "%INSTALL_DIR%" /E /IS /IT /R:5 /W:1 /NFL /NDL /NJH /NJS /NC /NS /NP >>"%LOG_FILE%" 2>&1\r\n'
            'set "RC=%ERRORLEVEL%"\r\n'
            "if %RC% GEQ 8 (\r\n"
            '    echo [%DATE% %TIME%] LOI CAP NHAT: Robocopy ma loi %RC%. Dang khoi phuc ban cu...>>"%LOG_FILE%"\r\n'
            '    robocopy "%BACKUP_DIR%" "%INSTALL_DIR%" /E /IS /IT /R:3 /W:1 /NFL /NDL /NJH /NJS /NC /NS /NP >nul\r\n'
            "    goto :launch_app\r\n"
            ")\r\n"
            "\r\n"
            'if not "%NEW_VERSION%"=="" (\r\n'
            f'    reg query "{reg_inno}" >nul 2>&1 && reg add "{reg_inno}" /v DisplayVersion /t REG_SZ /d "%NEW_VERSION%" /f >nul 2>&1\r\n'
            f'    reg query "{reg_legacy}" >nul 2>&1 && reg add "{reg_legacy}" /v DisplayVersion /t REG_SZ /d "%NEW_VERSION%" /f >nul 2>&1\r\n'
            ")\r\n"
            "\r\n"
            'echo [%DATE% %TIME%] Cap nhat thanh cong len v%NEW_VERSION%! Khoi dong lai "%MAIN_EXE%"...>>"%LOG_FILE%"\r\n'
            'if exist "%BACKUP_DIR%" rmdir /S /Q "%BACKUP_DIR%" >nul 2>&1\r\n'
            'if exist "%STAGING_ROOT%" rmdir /S /Q "%STAGING_ROOT%" >nul 2>&1\r\n'
            'if exist "%WV_DEFAULT%\\Cache" rmdir /S /Q "%WV_DEFAULT%\\Cache" >nul 2>&1\r\n'
            'if exist "%WV_DEFAULT%\\Code Cache" rmdir /S /Q "%WV_DEFAULT%\\Code Cache" >nul 2>&1\r\n'
            'if exist "%WV_DEFAULT%\\Service Worker" rmdir /S /Q "%WV_DEFAULT%\\Service Worker" >nul 2>&1\r\n'
            "\r\n"
            ":launch_app\r\n"
            'if exist "%MAIN_EXE%" (\r\n'
            '    start "" /D "%INSTALL_DIR%" "%MAIN_EXE%"\r\n'
            ")\r\n"
            "ping 127.0.0.1 -n 2 >nul\r\n"
            'del /F /Q "%~f0" >nul 2>&1\r\n'
            "exit /b 0\r\n"
        )
        # Ghi UTF-8 KHONG BOM de cmd.exe doc dung dong @echo off
        helper_bat.write_text(bat_content, encoding="utf-8")

        subprocess.Popen(
            ["cmd.exe", "/c", str(helper_bat)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )

        return {
            "ok": True,
            "restarting": True,
            "new_version": new_version,
            "message": "Đã chuẩn bị xong bản cập nhật. Ứng dụng đang tự động cài đè và khởi động lại...",
        }
    except Exception as e:
        return {"ok": False, "error": f"Cập nhật thất bại: {e}"}
