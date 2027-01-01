# PLAN.md — KẾ HOẠCH TỔNG THỂ & NÂNG CẤP DỰ ÁN THỦY VĂN ĐẠI NINH

> **Vị trí thư mục gốc (Workspace Root):** `E:\cac ung dung tu dong cua BC TC\upgrade\thuy_dien_dai_ninh`  
> **Loại dự án:** Trường hợp C — Hệ thống Hybrid (Desktop Windows + Online Web/Actions 24/7 + Supabase)  
> **Ngày cập nhật:** 01/01/2027 (Chuẩn bị v3.0.0 — Online 24/7)

---

## 1. Mục tiêu & Phạm vi (Scope)

### Mục tiêu cốt lõi
Xây dựng, nâng cấp và đóng gói ứng dụng Desktop chạy ổn định 24/7 trên Windows nhằm tự động thu thập số liệu quan trắc thủy văn theo giờ từ Cổng thông tin Hồ chứa Thủy điện EVN (`https://hochuathuydien.evn.com.vn/PageHoChuaThuyDienEmbedEVN.aspx`, mặc định **Hồ Đại Ninh — ID: 45**), đồng bộ tự động lên Google Sheets bằng **Google Service Account** (không hết hạn phiên, không cần đăng nhập trình duyệt), chuyển đổi toàn bộ giao diện sang **IObit UI Kit v16 (Dual-Theme Classic Dark & White Light)** và đóng gói thành **bộ cài đặt `.exe` (Setup Wizard)** cài đặt trực tiếp lên ổ `C:\` cho máy tính khác.

### Môi trường vận hành
- **Hệ điều hành:** Windows 10 / Windows 11 (tích hợp sẵn Microsoft Edge WebView2 Runtime).
- **Chế độ chạy:**
  - **Mã nguồn Python (Dev):** `Chay_Bang_Python.bat`, `Khoi_Dong_An.vbs`, hoặc `Chay_Co_Console_Debug.bat`.
  - **Bản cài đặt `.exe` (Production cho máy khác):** Cài đặt trực tiếp vào ổ `C:\` (mặc định `C:\ThuyVanDaiNinh`, cho phép chọn thư mục khác trên ổ `C:\`) thông qua file `Setup_ThuyVanDaiNinh.exe`, tự tạo Shortcut Desktop & Start Menu, đăng ký gỡ cài đặt trong Windows Apps & Features và tùy chọn tự khởi động cùng Windows (`--minimized`).
  - **System Tray:** Chạy ẩn dưới khay hệ thống với tên **Thủy Văn Đại Ninh**, thông báo tự tắt sau 10 giây.

### Luồng hoạt động chính (Core Workflow)
1. **Khởi động & Xác thực Service Account:** Xác định thư mục tài nguyên (`get_resource_dir()`) và thư mục dữ liệu Sandbox (`get_data_dir()`), kiểm tra/tự đồng bộ đường dẫn Registry Autostart, nạp `config.json`, kiểm tra khóa **Google Service Account (`service_account.json`)** và quyền truy cập Google Sheet bất đồng bộ trên Worker Thread.
2. **Thu thập dữ liệu EVN (`crawler.py`):**
   - Cào song song 10 cột chuẩn (`Thời gian quan trắc`, `Htl`, `Hdbt`, `Hc`, `Qve`, `Qx`, `Qxt`, `Qxm`, `Ncxs`, `Ncxm`) bằng `ThreadPoolExecutor`.
   - Mốc `24:00` ngày $D$ truy vấn bằng `00:00` ngày $D+1$ trên EVN; lọc giờ tương lai; xử lý đúng năm khi chuyển giao đêm giao thừa `31/12` → `01/01`.
   - Cào nhanh 3 mốc lưu trữ (`07:00`, `16:00`, `24:00`) qua `crawl_key_hours()`.
3. **Đồng bộ 2 Sheet Google Sheets (`gsheet_sync.py`):**
   - Xác thực trực tiếp bằng `google.oauth2.service_account.Credentials` từ `service_account.json` (tự động cấp phát Access Token mới mỗi khi cần, vận hành bền bỉ 24/7).
   - **Sheet ngày (`daininh`):** Khuôn mẫu cố định 25 dòng (`A1:J1` tiêu đề freeze, `A2:A25` từ `01:00` → `24:00`), tự reset khi sang ngày mới, xóa dòng dư > 25.
   - **Sheet lưu trữ năm (`data_daininh`):** Tự động ánh xạ `Htl` (B, C, D) & `Qve` (E, F, G) cho `07:00`, `16:00`, `24:00`; tự tạo dòng mới nếu ngày chưa tồn tại; điền bù ngày hôm qua khi auto-sync và điền bù khoảng ngày quá khứ (GUI & CLI `sync_archive.py`).
4. **Giao diện IObit UI Kit (`pywebview` + `ui/`):**
   - App Shell chuẩn IObit Uninstaller v16: Topbar `73px` (Logo + tên app + nút đổi theme Classic Dark / White Light + trạng thái Service Account & Auto-Sync), Left Rail `102px` (4 mục: **Giám sát 24h**, **Lưu trữ năm**, **Nhật ký & Xuất**, **Cài đặt**), Stage Card bo góc `20px`, Pill Buttons, Toast & Modal.
   - Mục **Cài đặt Google Service Account**: Nhập file `service_account.json`, dán JSON thủ công, hiển thị `client_email` + nút **Copy Email 1-click** để Share quyền Editor trên Google Sheet, nút **Kiểm tra quyền truy cập Sheet**, **Xóa khóa**, và **Hướng dẫn tạo Service Account**.
5. **Xuất báo cáo & Đóng gói cài đặt:**
   - Xuất Excel (`.xlsx`) và CSV (`.csv` `utf-8-sig`) theo cơ chế Atomic Write vào `<data_dir>/output/`.
   - Đóng gói ứng dụng bằng PyInstaller (`build_exe.spec`) + Inno Setup 6 (`installer/ThuyVanDaiNinh.iss`) + ký số SHA-256 (`installer/sign_tool.ps1`) + Auto-Updater (`updater.py`).
6. **Vận hành Online 24/7 không cần cài máy (Giai đoạn G — v3.0.0, 0đ/tháng):**
   - **Worker chạy ngầm 24/7 (GitHub Actions):** Repo Public không giới hạn phút; lịch cron mỗi 15 phút lệch đầu giờ UTC (`3,18,33,48 * * * *`), ép múi giờ `Asia/Ho_Chi_Minh`, giữ nguyên logic 2 nguồn `EVN + TDVN` và bộ retry thông minh `TdvnScheduleTracker` (`+15p`, `15p×6 → 60p`), đồng bộ song song lên 3 tab Google Sheets (`daininh`, `daininh_thuydienvn`, `data_daininh`) và lưu bản sao vào Supabase.
   - **Web UI (Render Free + `Dockerfile` portable):** Backend **FastAPI** phục vụ trực tiếp giao diện **IObit UI Kit v16 (`ui/`)** qua lớp cầu nối `ui/web-bridge.js`, khóa toàn bộ trang từ đầu bằng tài khoản/mật khẩu quản trị (`HttpOnly` Session Cookie), ẩn mục Windows-only (System Tray, Autostart, Updater `.exe`), chuyển Xuất Excel/CSV sang tải file trực tiếp qua trình duyệt và tối ưu responsive cho điện thoại.
   - **Bộ nhớ & Dữ liệu chung (Supabase PostgreSQL Free):** Lưu 4 bảng `app_config` (secrets `service_account.json` & `tdvn_password` mã hóa Fernet/AES bằng `APP_ENCRYPTION_KEY`), `tdvn_schedule_state`, `sync_logs` và `hydrology_hourly` (Web tải bảng 24h tức thì); tự duy trì hoạt động liên tục nhờ cron 15p (không bị tạm dừng sau 7 ngày).
   - **Acceptance Criteria (Giai đoạn G):**
     1. Smoke-test GitHub Actions kết nối thành công tới `hochuathuydien.evn.com.vn` và `thuydienvietnam.vn` (không bị chặn IP nước ngoài).
     2. Cron GitHub Actions chạy ổn định 24/7, ghi đủ 3 tab Google Sheets (giữ nguyên cột `H` & ghi chú cột `I` trên `data_daininh`, cột `K = "Nguồn"` trên `daininh`) và ghi `hydrology_hourly` + `sync_logs` vào Supabase.
     3. Web UI Render khóa đăng nhập toàn bộ; sau đăng nhập xem bảng 24h tức thì trên máy tính & điện thoại, đồng bộ tay, bù archive, xuất tải file Excel/CSV và chỉnh cấu hình/secrets mã hóa thành công.
     4. Bản Desktop (`gui.py`) không hồi quy; repo Public không lộ bất kỳ secret/key nào; RLS trên Supabase chặn tuyệt đối `anon`.

---

## 2. Ràng buộc kỹ thuật (Technical Constraints — Desktop App)

- **Ngôn ngữ & UI Framework:** Python 3.12+, giao diện **`pywebview` (Edge WebView2)** + **IObit UI Kit v16** (`iobit-tokens.css`, `iobit-components.css`, `iobit-layout.css`, `iobit-ui.js`), System Tray `pystray` + `Pillow`, xử lý bảng `pandas` + `openpyxl`, Google API `gspread` + `google-auth` (`google.oauth2.service_account`).
- **Cô lập đường dẫn & Lưu trữ cục bộ (Sandbox Isolation):**
  - Tách biệt `get_resource_dir()` (tài nguyên chỉ-đọc: `ui/`, `app_icon.ico`, `app_logo.png`) và `get_data_dir()` (dữ liệu đọc/ghi: `config.json`, `service_account.json`, `output/`).
  - Khi chạy từ mã nguồn: `get_data_dir()` là thư mục dự án.
  - Khi chạy bản đóng gói `.exe` cài trên ổ `C:\`: `get_data_dir()` tự động trỏ vào `%LOCALAPPDATA%\ThuyVanDaiNinh` (chuẩn Windows AppData Sandbox) để tránh tuyệt đối lỗi `PermissionError` khi cài trên ổ `C:\`.
  - **Cấm tuyệt đối** hardcode đường dẫn tuyệt đối ra ổ đĩa cá nhân (như `C:\Users\TMT\...`); toàn bộ dùng `pathlib.Path`.
- **Bảo vệ Main UI Thread & Zero Memory Leak:**
  - Mọi tác vụ mạng (EVN, Google Sheets/Service Account verification) và xuất file chạy trên Worker Thread riêng có `timeout <= 15s`.
  - Vòng lặp `_auto_sync_worker` dùng `threading.Event` (`_stop_event.wait(60)`) để dừng tức thì; hủy toàn bộ timer và `pystray` icon trong `full_quit()`.
- **Toàn vẹn dữ liệu & Bảo mật:**
  - Atomic File Write (`.tmp` → `os.replace`) cho `config.json`, `service_account.json`, `.xlsx`, `.csv`.
  - Ép `encoding="utf-8-sig"` cho CSV tiếng Việt, `encoding="utf-8"` cho JSON/log.
  - Không bao giờ nhúng khóa bí mật (`service_account.json`, `credentials.json`, `token.json`) vào trong file `.exe` hay Git; bổ sung `.gitignore`. Hỗ trợ máy mới tự nhập `service_account.json` trong mục Cài đặt (hoặc tự động nhận nếu người dùng đặt kèm file `service_account.json` cùng thư mục với `Setup_ThuyVanDaiNinh.exe` lúc cài đặt).
- **Ràng buộc tầng Online 24/7 (Hybrid: GitHub Actions + Render Free + Supabase):**
  - **Tách phụ thuộc Linux/Docker (`requirements-web.txt`):** Không cài `pywebview`, `pystray`, `pywin32` trên container Linux/GitHub Actions; dùng chung 100% lõi `crawler.py`, `backup_sources.py`, `gsheet_sync.py`.
  - **Múi giờ chuẩn Việt Nam (`Asia/Ho_Chi_Minh`):** Mọi phép tính ngày, mốc `01/07/13/19`, `24:00` và `TdvnScheduleTracker` trên Linux/UTC phải quy đổi tường minh về `UTC+7` (`zoneinfo.ZoneInfo("Asia/Ho_Chi_Minh")`), không phụ thuộc giờ máy chủ UTC.
  - **Stateless Container & Concurrency:** Không ghi cấu hình/log vào đĩa tạm trên Render/Actions; toàn bộ lưu trên Supabase. Workflow Actions dùng `concurrency` (`cancel-in-progress: false`) tránh 2 lượt cron ghi đè chéo.
  - **Bảo mật Repo Public:** Bật RLS deny-all cho `anon` trên toàn bộ bảng Supabase; backend/Actions chỉ dùng `SUPABASE_SERVICE_ROLE_KEY`. Các bí mật chỉnh được qua Web UI (`service_account.json`, `tdvn_password`) bắt buộc mã hóa bằng `cryptography.fernet` với `APP_ENCRYPTION_KEY` (chỉ tồn tại trong Render Env Vars & GitHub Secrets). Cookie phiên đăng nhập Web bắt buộc ký HMAC + cờ `HttpOnly`, `SameSite=Lax`, `Secure` (trên HTTPS).
  - **Biến môi trường bắt buộc (tên biến, không lưu giá trị):** `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `APP_ENCRYPTION_KEY`, `WEB_ADMIN_USER`, `WEB_ADMIN_PASSWORD`, `SESSION_SECRET_KEY`.

---

## 3. Cấu trúc thư mục & File tác động

```text
E:\cac ung dung tu dong cua BC TC\upgrade\thuy_dien_dai_ninh\
├── PLAN.md                     # [CẬP NHẬT] Kế hoạch tổng thể (B + C + D)
├── .gitignore                  # [TẠO MỚI] Chặn commit service_account.json, credentials.json, token.json, dist/, build/, output/
├── rules/
│   └── architecture-map.md     # [CẬP NHẬT] Bản đồ kiến trúc thực tế & Core Protected Files
├── app_paths.py                # [TẠO MỚI] Quản lý get_resource_dir(), get_data_dir() (AppData khi frozen) & atomic_write_*()
├── crawler.py                  # [SỬA] Sửa lỗi thiếu import os, pathlib.Path + atomic write, xử lý edge-case giao thừa
├── google_auth_manager.py      # [SỬA LỚN] Chuyển từ OAuth 2.0 sang Google Service Account (nạp/validate/lưu/xóa service_account.json, kiểm tra kết nối Sheet)
├── gsheet_sync.py              # [SỬA] Xóa hardcoded path, chuyển xác thực sang Service Account Credentials, atomic write config, đồng bộ data_dir
├── windows_autostart.py        # [SỬA] Dùng pathlib.Path, kiểm tra/tự đồng bộ lại Registry khi đổi thư mục hoặc .exe
├── tray_manager.py             # [SỬA] Tách khỏi Tkinter root để hoạt động mượt với pywebview
├── sync_archive.py             # [KIỂM TRA] Giữ tương thích CLI với gsheet_sync (Service Account) & crawler
├── gui.py                      # [SỬA LỚN] Chuyển sang pywebview + Bridge API nối IObit UI Kit, thread-safe, auto-sync bằng Event
├── ui/                         # [TẠO MỚI] Giao diện IObit UI Kit v16
│   ├── assets/iobit/
│   │   ├── iobit-tokens.css    # [COPY TỪ SKILL] Design tokens Dual-Theme Classic & White
│   │   ├── iobit-components.css# [COPY TỪ SKILL] Component library (.io-btn, .io-modal, .io-toast...)
│   │   ├── iobit-layout.css    # [COPY TỪ SKILL] App Shell, Topbar 73px, Left Rail 102px, Stage Card
│   │   └── iobit-ui.js         # [COPY TỪ SKILL] Runtime API (toggleTheme, toast, confirmDialog...)
│   ├── index.html              # [TẠO MỚI] Giao diện Thủy Văn Đại Ninh theo chuẩn IObit v16
│   ├── app.css                 # [TẠO MỚI] Style bổ sung cho bảng 10 cột, thẻ trạng thái, nhật ký
│   └── app.js                  # [TẠO MỚI] Logic Frontend gọi window.pywebview.api & nhận sự kiện từ Python
├── installer/                  # [TẠO MỚI] Trình cài đặt & gỡ cài đặt cho máy Windows khác
│   ├── setup_wizard.py         # [TẠO MỚI] Setup Wizard GUI cài trực tiếp vào C:\ThuyVanDaiNinh (tạo Shortcut, Registry Uninstall, Autostart, tự nhận service_account.json đặt cạnh bộ cài nếu có)
│   ├── uninstaller.py          # [TẠO MỚI] Trình gỡ cài đặt sạch (xóa Shortcut, Autostart, Registry, thư mục cài đặt)
│   └── build_installer.py      # [TẠO MỚI] Script tự động build app PyInstaller + đóng gói thành 1 file Setup_ThuyVanDaiNinh.exe
├── build_exe.spec              # [CẬP NHẬT] Đóng gói pywebview + ui/ + icon + không nhúng file bí mật
├── requirements.txt            # [CẬP NHẬT] Bổ sung pywebview, gỡ phụ thuộc bắt buộc google-auth-oauthlib
├── config.json                 # [GIỮ NGUYÊN] Cấu hình runtime mặc định
├── app_icon.ico / app_logo.png # [GIỮ NGUYÊN] Tài nguyên thương hiệu
├── dist_installer/             # [ĐẦU RA BUILD] Chứa bộ cài đặt Desktop (gitignored)
├── .github/workflows/          # [TẠO MỚI - GIAI ĐOẠN G]
│   ├── smoke_test_connectivity.yml # [TẠO MỚI] Bước 0: kiểm tra kết nối EVN & TDVN từ IP GitHub Actions
│   └── auto_sync.yml           # [TẠO MỚI] Cron 24/7 mỗi 15p (:03,:18,:33,:48) gọi online_sync.py
├── supabase/migrations/        # [TẠO MỚI - GIAI ĐOẠN G]
│   └── 001_init_online.sql     # [TẠO MỚI] 4 bảng Postgres + RLS khóa anon + index
├── crypto_utils.py             # [TẠO MỚI] Mã hóa/giải mã Fernet bằng APP_ENCRYPTION_KEY
├── supabase_store.py           # [TẠO MỚI] Đọc/ghi app_config, tdvn_schedule_state, sync_logs, hydrology_hourly
├── online_sync.py              # [TẠO MỚI] CLI chạy ngầm 24/7 dùng chung crawler + backup_sources + gsheet_sync
├── web/                        # [TẠO MỚI - GIAI ĐOẠN G] Backend Web FastAPI (Render / Docker)
│   ├── __init__.py             # [TẠO MỚI] Package init
│   ├── auth.py                 # [TẠO MỚI] Đăng nhập Admin (Env Var) + Signed HttpOnly Session Cookie
│   └── server.py               # [TẠO MỚI] FastAPI REST API + tải Excel/CSV + phục vụ ui/ sau khi đăng nhập
├── ui/
│   ├── web-bridge.js           # [TẠO MỚI] Cầu nối ánh xạ window.pywebview.api -> fetch('/api/...') khi chạy trên trình duyệt
│   └── login.html              # [TẠO MỚI] Màn hình đăng nhập phong cách IObit khóa toàn bộ trang Web
├── requirements-web.txt        # [TẠO MỚI] Phụ thuộc nhẹ cho Linux/Docker/Actions (FastAPI, uvicorn, cryptography, supabase/httpx...)
├── Dockerfile                  # [TẠO MỚI] Đóng gói chuẩn chạy trên Render Free / HF Spaces / VPS
├── .dockerignore               # [TẠO MỚI] Loại trừ rác build, secret, file Windows khi build image
└── render.yaml                 # [TẠO MỚI] Blueprint cấu hình deploy 1-click lên Render Free
```

---

## 4. Kế hoạch triển khai từng bước (Checklist)

### Giai đoạn A — Các tính năng cốt lõi đã hoàn thành (Baseline)
- [x] **Baseline 1 — Thu thập dữ liệu EVN 10 cột chuẩn (`crawler.py`)**
- [x] **Baseline 2 — Đồng bộ 2 Sheet Google Sheets (`gsheet_sync.py`, `sync_archive.py`)**
- [x] **Baseline 3 — System Tray, ẩn console & tài nguyên Windows**

### Giai đoạn B — Sửa lỗi lõi, Chuyển đổi sang Service Account & Kiểm tra Autostart
- [x] **Task 1 — Tạo `app_paths.py` & sửa `crawler.py`**
  - *Đầu vào:* `crawler.py` đang thiếu `import os` và có edge-case đêm giao thừa `31/12` → `01/01`.
  - *Hành động:* Tạo `app_paths.py` chuẩn hóa `get_resource_dir()`, `get_data_dir()` (`%LOCALAPPDATA%\ThuyVanDaiNinh` khi frozen `.exe`, thư mục dự án khi chạy mã nguồn) và `atomic_write_*()`. Sửa `export_excel()` & `export_csv()` trong `crawler.py` dùng `pathlib.Path` + Atomic Write với `utf-8-sig`, sửa logic xác định năm trong `crawl_latest()`.
  - *Tiêu chí hoàn thành:* Xuất Excel/CSV không lỗi `NameError`, mở tiếng Việt chuẩn, test unit pass.

- [x] **Task 2 — Chuyển xác thực sang Google Service Account (`google_auth_manager.py`, `gsheet_sync.py`)**
  - *Đầu vào:* `google_auth_manager.py` & `gsheet_sync.py` đang dùng OAuth 2.0 (`credentials.json`/`token.json`) và còn hardcode đường dẫn `C:\Users\TMT\...`.
  - *Hành động:*
    1. Viết lại `GoogleAuthManager` trong `google_auth_manager.py` chuyên biệt cho **Service Account (`service_account.json`)**: nạp từ file JSON, dán JSON thủ công, kiểm tra hợp lệ (`type == "service_account"`, `client_email`, `private_key`), lưu nguyên tử vào `<data_dir>/service_account.json`, xóa khóa, kiểm tra kết nối & quyền mở Spreadsheet (`test_sheet_access(spreadsheet_id)`).
    2. Cập nhật `GoogleSheetSync` trong `gsheet_sync.py`: xóa hoàn toàn `alt_path` hardcode, xác thực qua `service_account.Credentials.from_service_account_file(...)` với scopes Sheets + Drive, áp dụng Atomic Write cho `save_config()`, bổ sung `"notification_timeout_seconds": 10` vào `default_cfg`.
  - *Tiêu chí hoàn thành:* Không còn bất kỳ đường dẫn cứng hay luồng OAuth trình duyệt nào; lỗi thiếu file hoặc chưa share quyền Editor cho `client_email` được báo rõ ràng bằng tiếng Việt.

- [x] **Task 3 — Nâng cấp & Kiểm thử thực tế chức năng Khởi động cùng Windows (`windows_autostart.py`)**
  - *Đầu vào:* `windows_autostart.py` chưa dùng `pathlib.Path`, chưa tự kiểm tra lệch đường dẫn Registry sau khi di chuyển thư mục hoặc cài `.exe`.
  - *Hành động:* Chuyển sang `pathlib.Path`; bổ sung `get_registered_command()`, `is_path_outdated()` và `sync_autostart_if_needed()`; chạy kiểm thử thực tế ghi/đọc/đồng bộ/xóa trên Registry `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` và báo cáo kết quả.
  - *Tiêu chí hoàn thành:* Bật/tắt Autostart hoạt động chính xác cho cả chế độ Python (`pythonw.exe ... gui.py --minimized`) lẫn `.exe` (`"C:\...\ThuyVanDaiNinh.exe" --minimized`), tự phát hiện và sửa lệch đường dẫn.

### Giai đoạn C — Chuyển đổi giao diện sang IObit UI Kit v16 (`pywebview`)
- [x] **Task 4 — Tích hợp IObit UI Kit & xây dựng Frontend (`ui/`)**
  - *Đầu vào:* 4 file lõi trong skill `iobit/resources/`.
  - *Hành động:* Sao chép 4 file lõi vào `ui/assets/iobit/`; xây dựng `ui/index.html`, `ui/app.css`, `ui/app.js` chuẩn IObit v16: Topbar `73px` (nút đổi theme Classic Dark / White Light + badge trạng thái Service Account & Auto-Sync), Left Rail `102px` (4 màn hình: **Giám sát 24h**, **Lưu trữ năm**, **Nhật ký & Xuất**, **Cài đặt**), Stage Card bo góc `20px`, Pill Buttons, thẻ cấu hình **Google Service Account** (nhập file JSON, dán JSON, Copy Email 1-click, Test quyền Sheet, Hướng dẫn tạo Service Account) và nhóm công tắc hệ thống (Autostart, System Tray, Thông báo).
  - *Tiêu chí hoàn thành:* Giao diện đẹp chuẩn IObit trên cả Dark & Light theme, responsive tốt, không lỗi JS Console.

- [x] **Task 5 — Viết lại `gui.py` & `tray_manager.py` chạy `pywebview` + Thread-Safe Bridge**
  - *Đầu vào:* `gui.py` & `tray_manager.py` hiện đang dùng Tkinter.
  - *Hành động:* Xây dựng `DesktopBridgeAPI` trong `gui.py` phơi bày đủ mọi tác vụ lên JS; đẩy toàn bộ I/O mạng & xuất file sang Worker Thread (`timeout <= 15s`); dùng `threading.Event` cho `_auto_sync_worker` (dừng tức thì, tự cập nhật ngày mới qua `00:00`, tự điền bù 3 mốc ngày hôm qua); tách `tray_manager.py` khỏi Tkinter để điều khiển trực tiếp `pywebview` window.
  - *Tiêu chí hoàn thành:* Mở app tức thì kể cả khi mất mạng, đóng cửa sổ thu nhỏ vào System Tray mượt mà, chế độ `--minimized` khởi chạy ngầm chuẩn xác, không rò rỉ luồng khi thoát.

### Giai đoạn D — Đóng gói ứng dụng `.exe` & Tạo Bộ Cài Đặt lên Ổ C (`Setup_ThuyVanDaiNinh.exe`)
- [x] **Task 6 — Cập nhật `build_exe.spec`, `rules/architecture-map.md`, `.gitignore` & build ứng dụng cốt lõi**
  - *Đầu vào:* `build_exe.spec`, `requirements.txt`, `rules/architecture-map.md`.
  - *Hành động:* Tạo `.gitignore`; cập nhật `architecture-map.md` phản ánh đúng 100% kiến trúc mới; cập nhật `build_exe.spec` đóng gói đầy đủ `pywebview` (`pythonnet`, `clr_loader`), `ui/`, `app_icon.ico`, `app_logo.png` (không nhúng khóa bí mật); build `dist/ThuyVanDaiNinh/ThuyVanDaiNinh.exe` và kiểm thử chạy thực tế.
  - *Tiêu chí hoàn thành:* `ThuyVanDaiNinh.exe` khởi chạy độc lập không cần Python, lưu dữ liệu vào `%LOCALAPPDATA%\ThuyVanDaiNinh`.

- [x] **Task 7 — Xây dựng Trình Cài Đặt (`Setup_ThuyVanDaiNinh.exe`) cài trực tiếp lên ổ `C:\` & Kiểm thử toàn diện**
  - *Đầu vào:* Gói ứng dụng đã build từ Task 6 (`dist/ThuyVanDaiNinh/`).
  - *Hành động:* Tạo `installer/setup_wizard.py`, `installer/uninstaller.py` và `installer/build_installer.py`:
    - Nén toàn bộ ứng dụng + `Uninstall.exe` vào payload nhúng bên trong 1 file duy nhất `dist_installer/Setup_ThuyVanDaiNinh.exe` (build bằng PyInstaller `--onefile`, icon `app_icon.ico`).
    - Setup Wizard tiếng Việt: cài trực tiếp lên ổ `C:\` (mặc định `C:\ThuyVanDaiNinh`, có nút đổi thư mục), tùy chọn tạo Shortcut Desktop, Start Menu, bật Khởi động cùng Windows (`--minimized`), tự nhận `service_account.json` nếu đặt cùng thư mục với file Setup, và mở ứng dụng ngay sau khi cài.
    - Đăng ký mục gỡ cài đặt chuẩn vào `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\ThuyVanDaiNinh`.
  - *Tiêu chí hoàn thành:* Xuất ra `dist_installer/Setup_ThuyVanDaiNinh.exe` hoàn chỉnh, sẵn sàng chép sang máy khác cài thẳng lên ổ `C:\` không cần Python.

### Giai đoạn E — Tự Động Cập Nhật Tại Chỗ (In-Place Auto-Updater) & Cài Đặt Lên Ổ `C:\`
- [x] **Task 8 — Xây dựng cơ chế In-Place Auto-Updater (`version.py`, `updater.py`) & nút Cập nhật trên giao diện IObit**
  - *Đầu vào:* Ứng dụng đã đóng gói và cài trên ổ `C:\` (`C:\ThuyVanDaiNinh`).
  - *Hành động:*
    1. Tạo `version.py` quản lý `APP_VERSION`, `BUILD_ID` và `DEFAULT_UPDATE_SOURCE`.
    2. Tạo `updater.py` hỗ trợ kiểm tra & tải cập nhật từ đa nguồn: **Thư mục cục bộ / mạng LAN** (chứa `version.json` + `ThuyVanDaiNinh_update.zip`), **URL Manifest JSON / GitHub Releases API**, hoặc **chọn file `.zip` thủ công**.
    3. Xác minh toàn vẹn `SHA-256` & nội dung gói `.zip`, giải nén vào vùng staging rồi sinh script helper chạy ngầm đợi `ThuyVanDaiNinh.exe` thoát → ghi đè an toàn tại chỗ vào `C:\ThuyVanDaiNinh` (có rollback nếu lỗi, giữ nguyên 100% `config.json`, `service_account.json`, `output/`, Shortcut và Autostart) → cập nhật `DisplayVersion` Registry → tự khởi động lại bản mới.
    4. Thêm nút **"Cập nhật"** nổi bật trên Topbar và thẻ **Cập nhật ứng dụng** đầy đủ trong Tab Cài đặt (xem phiên bản hiện tại, cấu hình nguồn cập nhật, kiểm tra bản mới, bấm 1 nút cập nhật ngay hoặc chọn file `.zip`).
  - *Tiêu chí hoàn thành:* Kiểm tra cập nhật và cập nhật tại chỗ chạy mượt mà không cần gỡ cài đặt cũ.

- [x] **Task 9 — Nâng cấp `build_installer.py`, tạo `Dong_Goi_Cap_Nhat.bat` & cài đặt trực tiếp lên `C:\ThuyVanDaiNinh`**
  - *Đầu vào:* `installer/build_installer.py`, `installer/setup_wizard.py`.
  - *Hành động:*
    1. Cập nhật `installer/build_installer.py` xuất đồng thời `dist_installer/ThuyVanDaiNinh_update.zip`, `dist_installer/version.json` (kèm `version`, `build_id`, `sha256`, `notes`, `file_name`) và `dist_installer/Setup_ThuyVanDaiNinh.exe`.
    2. Tạo `Dong_Goi_Cap_Nhat.bat` để người dùng chỉ cần bấm đúp sau mỗi lần sửa code là sinh sẵn bản cập nhật mới.
    3. Hỗ trợ cờ `--silent` trong `setup_wizard.py` và chạy chính `Setup_ThuyVanDaiNinh.exe --silent` cài đặt ứng dụng lên `C:\ThuyVanDaiNinh` trên máy tính này, kiểm thử khởi chạy & luồng kiểm tra cập nhật.
  - *Tiêu chí hoàn thành:* Ứng dụng được cài hoàn chỉnh tại `C:\ThuyVanDaiNinh`, có Shortcut Desktop & Start Menu, nút tự động cập nhật sẵn sàng hoạt động.

### Giai đoạn F — Đa Nguồn Dự Phòng & Tinh Gọn 2 Nguồn Độc Lập (`v2.4.0` → `v2.4.2`, Đã hoàn thành)
- **Kiến trúc hiện hành (đã chốt & tinh gọn ở `v2.4.2`):**
  - **2 nguồn độc lập:** `EVN` (`hochuathuydien.evn.com.vn` → sheet `daininh`) + `TDVN` (`thuydienvietnam.vn` Bộ Công Thương → sheet `daininh_thuydienvn`). Đã gỡ bỏ `thoitietvn.app` ở `v2.4.2` sau khi xác minh trang này lấy lại từ đúng URL gốc EVN (`hc=45`).
  - **Lịch chạy & Retry TDVN thông minh (`TdvnScheduleTracker`):** EVN chạy hằng giờ như bình thường; TDVN mở mốc sau `+15 phút` (`01:15`, `07:15`, `13:15`, `19:15`), chỉ gọi khi còn mốc đến hạn chưa có số, retry `15 phút/lần` trong `2 giờ` đầu (tối đa `6 lần`), sau đó giãn còn `60 phút/lần`, ngừng gọi ngay khi đủ mốc; thao tác thủ công bỏ qua lịch/retry; tự đồng bộ template cả 2 sheet khi qua ngày mới (chống lệch ngày).
  - **Sheet `daininh` (25 dòng, giữ `A:J` + mở rộng cột `K = "Nguồn"`):** Bù từng giờ trống từ TDVN (`01/07/13/19 → TDVN`, `16:00 ← 13h → TDVN 13h`, `24:00 ← 01h+1 → TDVN 01h+1`), chỉ ghi `B:E`, để trống `""` cột `F:J`; không bao giờ hạ cấp dòng EVN (cả dòng cũ có `B:E` trống cột `K`); tự nâng cấp `B:J + K="EVN"` khi EVN có lại.
  - **Sheet `data_daininh` (`A:G`, không đụng cột `H`, ghi chú nguồn cột `I`):** Ưu tiên `EVN → TDVN`; tự bù `24:00` ngày `D` từ `TDVN 01:00 (D+1)` khi `auto_sync` lấy được mốc `01:00` ngày mới; nút *"Chép từ Sheet ngày sang Lưu trữ"* đọc kèm cột `K` để bảo toàn nhãn nguồn.
- **Checklist triển khai:**
  - [x] **Task 10 — Tạo module `backup_sources.py` (`ThuyDienVNCrawler` + `TdvnScheduleTracker`)**
  - [x] **Task 11 — Mở rộng `gsheet_sync.py` (`daininh_thuydienvn`, bù TDVN vào `daininh` cột `K`, tổng hợp `data_daininh` cột `I`, giữ nguyên cột `H`)**
  - [x] **Task 12 — Tích hợp điều phối 2 nguồn, lịch retry TDVN, WebView2 cache-busting (`v2.4.1`) & API Cài đặt trong `gui.py` + `updater.py` + `build_exe.spec`**
  - [x] **Task 13 — Cập nhật UI (`ui/index.html`, `ui/app.js`, `ui/app.css`) với badge/switcher `EVN | TDVN` và thẻ cấu hình TDVN trong Cài đặt**
  - [x] **Task 14 — Nghiệm thu, push `main`, phát hành `v2.4.2` & dọn sạch workspace**

### Giai đoạn G — Phiên bản Chạy Online 24/7 (GitHub Actions + Render Free + Supabase, v3.0.0)
- [ ] **Task 15 — Bước 0 (Gate): Smoke-test kết nối EVN & TDVN từ GitHub Actions**
  - *Đầu vào:* `crawler.py`, `backup_sources.py`, repo Public `thanhbb86/thuyvan_daininh`.
  - *Hành động:* Tạo `.github/workflows/smoke_test_connectivity.yml` (`workflow_dispatch`, `TZ=Asia/Ho_Chi_Minh`), chạy kiểm tra thực tế DNS/HTTPS/độ trễ/parsing từ IP GitHub Actions tới `hochuathuydien.evn.com.vn` (bóc dòng thực `Đại Ninh`) và endpoint `thuydienvietnam.vn/jaxrs/login/authenticate` (không lộ secret).
  - *Tiêu chí hoàn thành:* Cả 2 nguồn phản hồi hợp lệ (không timeout, không WAF/geo-block); ghi nhận độ trễ thực tế trước khi code các task tiếp theo.

- [ ] **Task 16 — Schema Supabase & lớp lưu trữ mã hóa (`001_init_online.sql`, `crypto_utils.py`, `supabase_store.py`, `backup_sources.py`)**
  - *Đầu vào:* Thiết kế 4 bảng Supabase + `TdvnScheduleTracker` trong `backup_sources.py`.
  - *Hành động:*
    1. Viết migration `supabase/migrations/001_init_online.sql` tạo 4 bảng `app_config`, `tdvn_schedule_state`, `sync_logs`, `hydrology_hourly` kèm RLS bật `ENABLE ROW LEVEL SECURITY` chặn tuyệt đối `anon`.
    2. Bổ sung `to_dict()` / `from_dict()` cho `TdvnScheduleTracker` và chuẩn hóa múi giờ `Asia/Ho_Chi_Minh` trong `crawler.py`/`backup_sources.py` (không ảnh hưởng Windows).
    3. Tạo `crypto_utils.py` (Fernet/AES với `APP_ENCRYPTION_KEY`) và `supabase_store.py` (REST/PostgREST qua `requests` với `SUPABASE_SERVICE_ROLE_KEY`, timeout `<=15s`, xoay vòng giữ gọn `sync_logs` tối đa 1.000 dòng).
  - *Tiêu chí hoàn thành:* Unit test mã hóa/giải mã, serialize `TdvnScheduleTracker`, và đọc/ghi thực tế trên Supabase PASS; xác nhận role `anon` không đọc được bảng nào.

- [ ] **Task 17 — Worker chạy ngầm CLI & GitHub Actions 24/7 (`online_sync.py`, `.github/workflows/auto_sync.yml`, `gsheet_sync.py`)**
  - *Đầu vào:* `crawler.py`, `backup_sources.py`, `gsheet_sync.py`, `supabase_store.py`.
  - *Hành động:*
    1. Cho phép `GoogleSheetSync` khởi tạo từ `service_account_info: dict` trong bộ nhớ (bên cạnh file JSON hiện tại để giữ tương thích 100% bản Desktop).
    2. Tạo `online_sync.py` điều phối 1 chu kỳ đồng bộ chuẩn giờ VN: đọc config + giải mã secrets từ Supabase → kiểm tra `auto_sync_enabled` → cào EVN + kiểm tra `TdvnScheduleTracker` → đồng bộ 3 tab Google Sheets (`daininh`, `daininh_thuydienvn`, `data_daininh`, giữ nguyên cột `H`, ghi chú cột `I`, tự bù `24:00` ngày hôm qua) → lưu bản sao `hydrology_hourly`, state TDVN và `sync_logs` về Supabase.
    3. Tạo `.github/workflows/auto_sync.yml` với `cron: "3,18,33,48 * * * *"`, `workflow_dispatch`, và `concurrency: { group: thuyvan-auto-sync, cancel-in-progress: false }`.
  - *Tiêu chí hoàn thành:* Chạy thủ công `workflow_dispatch` trên GitHub Actions thành công, cập nhật chính xác cả 3 tab Google Sheets và 4 bảng Supabase trong `< 60s`.

- [ ] **Task 18 — Backend FastAPI & Xác thực Admin (`web/auth.py`, `web/server.py`, `requirements-web.txt`)**
  - *Đầu vào:* `gui.py` (`DesktopBridgeAPI`), `supabase_store.py`, `online_sync.py`.
  - *Hành động:*
    1. Tạo `web/auth.py`: đăng nhập bằng `WEB_ADMIN_USER` / `WEB_ADMIN_PASSWORD` (so sánh hằng thời gian `hmac.compare_digest`), cấp cookie phiên ký HMAC (`HttpOnly`, `SameSite=Lax`, `Secure`), khóa middleware chặn mọi route API và tài nguyên UI trừ `/login`, `/api/auth/login`, `/health`.
    2. Tạo `web/server.py` (FastAPI): phơi bày toàn bộ API tương đương `DesktopBridgeAPI` (đọc bảng 24h tức thì từ Supabase hoặc cào tươi, đồng bộ tay, bù khoảng ngày archive, xuất Excel/CSV trả về `StreamingResponse` tải ngay trên trình duyệt, quản lý Service Account & tài khoản TDVN mã hóa Fernet, bật/tắt `auto_sync_enabled`, xem nhật ký 24/7 từ Supabase).
  - *Tiêu chí hoàn thành:* Truy cập chưa đăng nhập bị chuyển về `/login` (`401` cho API); sau đăng nhập mọi chức năng hoạt động đầy đủ không treo Main Thread.

- [ ] **Task 19 — Cầu nối Frontend IObit & Tối ưu Mobile (`ui/web-bridge.js`, `ui/login.html`, `ui/index.html`, `ui/app.css`, `ui/app.js`)**
  - *Đầu vào:* Giao diện `ui/` IObit UI Kit v16 hiện có.
  - *Hành động:*
    1. Tạo `ui/login.html` theo phong cách IObit Dual-Theme (gọn đẹp trên cả máy tính & điện thoại).
    2. Tạo `ui/web-bridge.js`: tự nhận diện khi KHÔNG có `pywebview` native để gắn shim `window.pywebview.api` gọi REST API + polling trạng thái/log; thêm class `is-web-mode` trên `<body>` để ẩn các mục chỉ thuộc Windows (nút Cập Nhật `.exe`, System Tray, Khởi động Windows, Mở thư mục) và hiện nút Đăng xuất.
    3. Bổ sung CSS responsive trong `ui/app.css` (chuyển Left Rail thành thanh điều hướng gọn / cuộn ngang bảng mượt trên màn hình `< 768px`) mà không làm thay đổi bố cục Desktop.
  - *Tiêu chí hoàn thành:* Mở trên trình duyệt Desktop & Mobile không lỗi JS Console; bản Desktop Windows chạy `gui.py` vẫn giữ nguyên 100% tính năng.

- [ ] **Task 20 — Đóng gói Docker & Triển khai Render Free (`Dockerfile`, `.dockerignore`, `render.yaml`)**
  - *Đầu vào:* `web/server.py`, `requirements-web.txt`, `ui/`.
  - *Hành động:* Tạo `Dockerfile` (Python 3.12-slim + `tzdata` + `TZ=Asia/Ho_Chi_Minh`, chạy `uvicorn`), `.dockerignore`, `render.yaml`; kiểm thử build & chạy thực tế; hướng dẫn cấu hình 6 Env Vars trên Render và 3 Secrets trên GitHub Actions.
  - *Tiêu chí hoàn thành:* Container chạy sạch cổng `$PORT`, endpoint `/health` trả `200 OK`, triển khai lên Render Free hoạt động ổn định.

- [ ] **Task 21 — Nghiệm thu & Bàn giao (v3.0.0)**
  - *Đầu vào:* Hệ thống Online hoàn chỉnh (GitHub Actions + Render Free + Supabase).
  - *Hành động:* Kiểm thử E2E theo đủ 4 Acceptance Criteria (đăng nhập Web trên PC & điện thoại, nhập secret mã hóa, cron 24/7 cập nhật 3 tab Google Sheets + Supabase, xuất tải Excel/CSV, kiểm tra hồi quy bản Desktop); rà soát không lộ secret/API key trên repo Public; cập nhật `GEMINI.md` (<=50 dòng) và gợi ý người dùng chạy `/push` lên GitHub.
  - *Tiêu chí hoàn thành:* Mọi kiểm thử E2E PASS, tắt Auto-Sync trên Desktop để bàn giao chạy chính 24/7 trên hệ thống Online.

---

## 5. Rủi ro & Cách phòng tránh

| STT | Rủi ro tiềm ẩn | Mức độ | Cách phòng tránh & Xử lý |
| :-: | :--- | :---: | :--- |
| 1 | **Chưa Share Google Sheet cho email Service Account (`PermissionError` / 403)** | Cao | UI tab Cài đặt hiển thị rõ `client_email` + nút Copy 1-click + nút *"Kiểm tra quyền ghi Sheet"*; bắt riêng `gspread.exceptions.APIError` / `PermissionError` để nhắc người dùng chia sẻ quyền **Người chỉnh sửa (Editor)** cho email đó. |
| 2 | **Lỗi `PermissionError` khi app cài vào ổ `C:\` cố ghi dữ liệu vào thư mục cài đặt** | Cao | `app_paths.get_data_dir()` tự động trỏ vào `%LOCALAPPDATA%\ThuyVanDaiNinh` khi chạy bản `.exe` (Sandbox chuẩn Windows). |
| 3 | **Thiếu DLL của `pywebview` / `pythonnet` trên máy tính đích** | Cao | Dùng `collect_all('webview')`, `collect_all('pythonnet')`, `collect_all('clr_loader')` trong `build_exe.spec` và kiểm thử thực tế file `.exe` đã build trước khi tạo file Setup. |
| 4 | **Rò rỉ khóa riêng (`private_key`) trong `service_account.json`** | Cao | Không bao giờ nhúng `service_account.json` vào mã nguồn, Git (`.gitignore`) hay vào trong file `.exe`; chỉ lưu cục bộ trong `<data_dir>` hoặc cho phép người dùng tự đặt cạnh `Setup_ThuyVanDaiNinh.exe` lúc cài máy mới. |
| 5 | **Lệch đường dẫn Autostart khi chuyển thư mục hoặc cài vào ổ `C:\`** | Trung bình | `windows_autostart.py` tự đối chiếu giá trị Registry với `get_target_command()` hiện tại và đồng bộ lại; Inno Setup đăng ký chính xác `"C:\...\ThuyVanDaiNinh.exe" --minimized`. |
| 6 | **IP nước ngoài (GitHub Actions / Render) bị EVN hoặc TDVN chặn/chậm** | Cao | Chạy **Task 15 (Smoke-test Bước 0)** kiểm chứng thực tế trước khi code; giữ sẵn `Dockerfile` chuẩn để chuyển sang VPS Việt Nam hoặc máy chủ nội bộ + Cloudflare Tunnel trong vài phút nếu bị chặn. |
| 7 | **Lệch múi giờ UTC trên Linux/GitHub Actions/Render** | Cao | Ép biến môi trường `TZ=Asia/Ho_Chi_Minh` kèm `zoneinfo.ZoneInfo("Asia/Ho_Chi_Minh")` trong toàn bộ logic tính ngày, mốc `24:00` và `TdvnScheduleTracker`. |
| 8 | **Lộ khóa bí mật trên repo Public hoặc Supabase `anon`** | Cao | Bật RLS chặn tuyệt đối `anon` trên 4 bảng Supabase; mã hóa Fernet bằng `APP_ENCRYPTION_KEY` trước khi ghi DB; không bao giờ in/log giá trị secret trên GitHub Actions hay commit `.env`. |
| 9 | **GitHub Actions tạm dừng cron sau 60 ngày không có commit** | Trung bình | GitHub gửi email nhắc bật lại 1-click; có thể bổ sung trigger miễn phí từ `cron-job.org` (gọi `workflow_dispatch`) nếu cần miễn dịch hoàn toàn. |
| 10 | **Xung đột ghi đồng thời giữa Desktop Auto-Sync và GitHub Actions** | Trung bình | Tắt chế độ Auto-Sync trên bản Desktop (`C:\ThuyVanDaiNinh`) khi hệ thống Online chạy chính; dùng `concurrency` trên Actions chống chạy chồng phiên. |

---

## Trạng thái bàn giao phiên gần nhất

- **Đã hoàn thành (`v2.4.2`, commit `562ba83`, build `20270101-202233`):** Phát hành GitHub Release `https://github.com/thanhbb86/thuyvan_daininh/releases/tag/v2.4.2` (Inno Setup 6 + ký số nội bộ SHA-256 + DigiCert timestamp `Valid`, 198 tệp / 0 `pandas`/`numpy`/`tkinter`, 5 assets đủ, `updater.check_for_updates` PASS).
- **Tính năng & sửa lỗi trọng tâm:** Tích hợp nguồn dự phòng độc lập `thuydienvietnam.vn` (Bộ Công Thương, 4 mốc `01/07/13/19`), gỡ `thoitietvn.app` (trùng nguồn EVN), bù từng giờ trống sang `daininh` (`B:E`, trống `F:J`, cột `K = "Nguồn"`, chống hạ cấp EVN), đồng bộ template 2 sheet cùng ngày, lịch retry TDVN thông minh (`+15p`, `15p/2h` tối đa 6 lần → `60p`), vá triệt để lỗi cache cũ Edge WebView2 (`v2.4.1`, `docs/LOCKED_BUGS.md`), và thiết lập Global Rule #6 + skill `windows-desktop-packaging`.
- **Trạng thái Workspace & Git:** Đã dọn sạch ~219.3 MB rác build (`build/`, `dist/`, `dist_installer/`, `__pycache__/`), `main` sạch (0 file bí mật), còn ~4.8 MB mã nguồn tinh gọn.
- **Tồn đọng / Cần xác minh trên máy cài:** Bấm **Cập Nhật** trên bản cài `C:\ThuyVanDaiNinh` lên `v2.4.2`, xác minh đăng nhập TDVN cục bộ (trong `%LOCALAPPDATA%\ThuyVanDaiNinh\config.json`), chạy đồng bộ thật kiểm tra 3 sheet (`daininh` cột `K`, `daininh_thuydienvn`, `data_daininh` giữ nguyên cột `H` & ghi chú cột `I`) và quét AV máy đích (do `WinDefend` tắt trên máy dev).
- **Bước tiếp theo ưu tiên:** Xác minh E2E thực tế `v2.4.2` trên máy cài (và xóa thủ công tab `daininh_thoitietvn` cũ trên Google Sheet nếu không dùng nữa), hoặc phát triển tính năng nâng cấp tiếp theo theo yêu cầu.
