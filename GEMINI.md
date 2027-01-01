# GEMINI.md — QUY TẮC DỰ ÁN THỦY VĂN ĐẠI NINH

## 1. Tech Stack & Architecture
- **Desktop Windows App (Python 3.12+):** `pywebview` (Edge WebView2) + IObit UI Kit v16 (`ui/`), `pystray`, `requests`, `openpyxl` + stdlib `csv` (0 `pandas`/`numpy`/`tkinter`), `gspread` + `google-auth` (Service Account).
- **Single-Instance & Sync 2 nguồn:** `single_instance.py` (Windows Named Mutex + Loopback IPC `SHOW`/`QUIT`); `crawler.py` (EVN 10 cột) + `backup_sources.py` (`thuydienvietnam.vn` 4 mốc thực 01/07/13/19 + `TdvnScheduleTracker` quét +15p & retry 15p/2h → 60p); `gsheet_sync.py` đồng bộ 2 sheet nguồn (`daininh` có bù TDVN `B:E` + cột `K = "Nguồn"`, `daininh_thuydienvn`) cùng ngày và tổng hợp vào `data_daininh` (`A:G` ưu tiên EVN → TDVN, **không đụng cột H**, ghi chú nguồn vào **cột I**).
- **Packaging, Signing & Auto-Update:** PyInstaller (`build_exe.spec`, onedir 198 tệp) → ký số nội bộ SHA-256 + DigiCert RFC 3161 (`installer/sign_tool.ps1`, private key nằm trong Windows CNG `Cert:\CurrentUser\My`) → Inno Setup 6 (`installer/ThuyVanDaiNinh.iss`) → In-Place Auto-Updater (`updater.py`, helper `.bat` thuần qua `cmd.exe /c` + `robocopy`) hỗ trợ GitHub Releases (Public/Private Token), LAN và `.zip`.

## 2. Core Directory Map
- `gui.py`, `app_paths.py`, `single_instance.py`, `tray_manager.py`, `windows_autostart.py`: Điều phối UI, Sandbox `%LOCALAPPDATA%\ThuyVanDaiNinh`, Tray, Autostart.
- `crawler.py`, `backup_sources.py`, `gsheet_sync.py`, `google_auth_manager.py`, `sync_archive.py`: Thu thập 2 nguồn (EVN / TDVN) & đồng bộ Google Sheets qua `service_account.json`.
- `version.py`, `updater.py`, `release.ps1`: Quản lý phiên bản, tự cập nhật tại chỗ & phát hành GitHub Release (`thanhbb86/thuyvan_daininh`).
- `ui/`: Frontend IObit (`index.html`, `app.css`, `app.js`, `assets/iobit/*`).
- `installer/`: `build_installer.py`, `ThuyVanDaiNinh.iss`, `sign_tool.ps1`; `certs/`: `ThuyDienDaiNinh_Trust.cer`, `Cai_Chung_Chi_Noi_Bo.bat`.
- `dist_installer/` (gitignored): Đầu ra `ThuyVanDaiNinh_Setup_vX.Y.Z.exe`, `ThuyVanDaiNinh_update.zip`, `.sha256`, `version.json`.

## 3. Standard Commands
- **Kiểm tra cú pháp:** `python -m py_compile gui.py crawler.py backup_sources.py gsheet_sync.py updater.py` & `node --check ui/app.js`
- **Build cục bộ + ký số:** `python installer/build_installer.py --notes "<ghi chú>"`
- **Phát hành GitHub Release:** `.\release.ps1 -Version "X.Y.Z" -Notes "<ghi chú>"` (thêm `-SkipGitPush` nếu đã push)
- **Xác minh chữ ký:** `powershell -NoProfile -ExecutionPolicy Bypass -File ".\installer\sign_tool.ps1" -VerifyOnly -FilePath "C:\ThuyVanDaiNinh\ThuyVanDaiNinh.exe"` (truyền 1 file/lần)

## 4. App-Specific Constraints
- **Không dùng lại `pandas`/`numpy`/`tkinter`:** Giữ gói gọn nhẹ và tránh lỗi thiếu `_ctypes` / kích hoạt cảnh báo AV.
- **UI Bootstrap & Updater:** `ui/app.js` phải giữ idempotent (`initUIOnce` + `bootstrapApiOnce`) và giữ modal `#io-confirm-backdrop`; `updater.py` bắt buộc dùng `.bat` (UTF-8 không BOM + `chcp 65001`) với `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP` + `stdin=DEVNULL` (cấm `CREATE_NO_WINDOW | DETACHED_PROCESS` với PowerShell).
- **Bảo mật:** Tuyệt đối không commit `service_account.json`, `github_token`, `tdvn_password`, `.pfx`/`.key`/`.pwd`, `dist_installer/`.

## 5. Sensitive Areas & Locked Bugs
- Tôn trọng mọi khối `# @FIXED:` / `// @FIXED:` trong `gui.py`, `crawler.py`, `gsheet_sync.py`, `single_instance.py`, `updater.py`, `ui/app.js`, `ui/index.html`.
- Xem đầy đủ lịch sử lỗi đã khóa tại `docs/LOCKED_BUGS.md`.
