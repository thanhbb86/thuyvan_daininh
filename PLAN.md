# PLAN.md — KẾ HOẠCH TỔNG THỂ & NÂNG CẤP DỰ ÁN THỦY VĂN ĐẠI NINH

> **Vị trí thư mục gốc (Workspace Root):** `E:\cac ung dung tu dong cua BC TC\upgrade\thuy_dien_dai_ninh`  
> **Loại dự án:** Trường hợp A — Ứng dụng Máy tính (Desktop App — Windows)  
> **Ngày cập nhật:** 27/12/2026 (v2.3.2)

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
   - Đóng gói ứng dụng bằng PyInstaller (`build_exe.spec`) + tạo bộ cài đặt 1-file `dist_installer/Setup_ThuyVanDaiNinh.exe` cài trực tiếp lên ổ `C:\`.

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
└── dist_installer/             # [ĐẦU RA BUILD] Chứa file cài đặt cuối cùng Setup_ThuyVanDaiNinh.exe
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

### Giai đoạn F — Đa Nguồn Dự Phòng 3 Tầng (Chờ duyệt trước khi code)
- **Kiến trúc chốt qua `/grill-me`:**
  - **Thứ tự ưu tiên:** `EVN` (`hochuathuydien.evn.com.vn` → sheet `daininh`) → `TTVN` (`thoitietvn.app` JSON API → sheet `daininh_thoitietvn`) → `TDVN` (`thuydienvietnam.vn` Bộ Công Thương → sheet `daininh_thuydienvn`).
  - **Chiến lược chạy:** Luôn chạy song song cả 3 luồng mỗi chu kỳ đồng bộ (`timeout <= 15s`/request) để cập nhật đủ cả 3 sheet nguồn phục vụ đối chiếu chéo, sau đó tổng hợp vào `data_daininh`.
  - **Bố cục 2 sheet dự phòng (tự tạo nếu chưa có):**
    - `daininh_thoitietvn`: khuôn cố định 25 dòng (`A1:J1` freeze, `A2:A25` `01:00 → 24:00`), đủ 10 cột giống `daininh`; chỉ ghi bản ghi khi trường `t` khớp đúng ngày/giờ (loại bỏ cache cũ).
    - `daininh_thuydienvn`: giữ nguyên 4 mốc thực/ngày (`01:00`, `07:00`, `13:00`, `19:00`), gồm 7 cột: `Thời gian quan trắc`, `Htl (m)`, `Hdbt (m)`, `Hc (m)`, `Qve (m³/s)`, `Dung tích (tr.m³)`, `Lượng mưa (mm)`.
  - **Quy tắc tổng hợp vào `data_daininh` (giữ nguyên `A:G`, tuyệt đối KHÔNG đụng cột `H`, ghi `"Ghi chú nguồn"` vào cột `I`):**
    - `07:00` → `EVN 07:00` > `TTVN 07:00` > `TDVN 07:00`
    - `16:00` → `EVN 16:00` > `TTVN 16:00` > `TTVN 13:00` > `TDVN 13:00`
    - `24:00` → `EVN 24:00` > `TTVN 24:00` > `TTVN 01:00 (D+1)` > `TDVN 01:00 (D+1)` (chỉ điền khi ngày `D+1` đã có mốc `01:00`)
    - Tự động ghi đè nâng cấp nguồn (bậc ưu tiên `EVN 3 > TTVN 2 > TDVN 1`, đúng giờ > lệch giờ) dựa trên tag đọc từ cột `I` (VD: `07h:EVN | 16h:TDVN 13h | 24h:TDVN 01h+1`).
- **Checklist triển khai:**
  - [x] **Task 10 — Tạo module `backup_sources.py` (2 nguồn dự phòng `TTVN` & `TDVN`)**
    - *Hành động:* Xây dựng `ThoiTietVNCrawler` (`/api/thuy-dien?ngay=...` + `/api/thuy-dien/lich-su?ho=dai-ninh&kieu=7d`, lọc chặt timestamp `t` chống cache cũ) và `ThuyDienVNCrawler` (`POST /jaxrs/login/authenticate`, cookie `token`, body `{"data": ...}` với `Content-Type: text/plain`, lấy `MUCNUOCHO`, `QDEN`, `DUNGTICH`, `LUONGMUA`, `mndbt`, `mnc`, tự login lại khi hết hạn).
    - *Tiêu chí hoàn thành:* Targeted test live cho cả 2 class pass, trả đúng schema chuẩn, không hardcode mật khẩu.
  - [x] **Task 11 — Mở rộng `gsheet_sync.py` (2 sheet mới + bộ tổng hợp 3 tầng & ghi chú cột `I`)**
    - *Hành động:* Bổ sung `sync_thoitietvn_records()` (`daininh_thoitietvn`), `sync_thuydienvn_records()` (`daininh_thuydienvn`), `merge_and_sync_archive()` (chọn nguồn theo thứ tự ưu tiên + ánh xạ `16h←13h`, `24h←01h(D+1)`, parse tag cột `I` để chỉ nâng cấp không hạ cấp, **không đụng cột `H`**), và cấu hình mới trong `load_config()` (`ttvn_sheet_name`, `tdvn_sheet_name`, `tdvn_enabled`, `tdvn_uuid`, `tdvn_username`, `tdvn_password`).
    - *Tiêu chí hoàn thành:* Unit test merge logic pass đầy đủ (đúng giờ/lệch giờ, nâng cấp nguồn, bỏ qua cột `H`, chờ `01h(D+1)`).
  - [x] **Task 12 — Tích hợp điều phối song song 3 luồng & API Cài đặt trong `gui.py` + `build_exe.spec`**
    - *Hành động:* Chạy song song EVN + TTVN + TDVN trong `sync_latest()` và auto-sync; giữ tương thích hoàn toàn các vùng `# @FIXED:`; thêm API `test_tdvn_login()`, lưu cấu hình TDVN cục bộ vào `config.json` Sandbox (không trả mật khẩu thô ra log), trả trạng thái 3 nguồn (`ok` / `warn` / `err`) và dữ liệu từng nguồn cho UI; thêm `"backup_sources"` vào `hiddenimports` của `build_exe.spec`.
    - *Tiêu chí hoàn thành:* `py_compile` pass, test đồng bộ không treo UI khi EVN timeout.
  - [x] **Task 13 — Cập nhật UI (`ui/index.html`, `ui/app.js`, `ui/app.css`)**
    - *Hành động:* Tab **Giám sát 24h**: thêm 3 badge trạng thái nhỏ (`EVN` / `TTVN` / `TDVN`) + bộ chọn nguồn xem bảng (`EVN | TTVN | TDVN`). Tab **Cài đặt**: thêm thẻ cấu hình **Nguồn dự phòng `thuydienvietnam.vn`** (bật/tắt, `hc_uuid`, `username`, `password` ẩn, nút **Kiểm tra đăng nhập**). Giữ nguyên cơ chế `initUIOnce`/`bootstrapApiOnce` và modal `#io-confirm-backdrop`.
    - *Tiêu chí hoàn thành:* `node --check ui/app.js` pass, không lỗi JS console, cả 2 theme Classic/White hiển thị chuẩn.
  - [x] **Task 14 — Nghiệm thu & Bàn giao**
    - *Hành động:* Kiểm thử live TDVN/TTVN + kiểm thử E2E luồng tổng hợp 5 sheet (xác nhận cột `H` nguyên vẹn, cột `I` ghi chú nguồn đúng chuẩn, nâng cấp/chống hạ cấp), rà soát 0 secret/password trong repo, cập nhật `GEMINI.md` dự án và gợi ý người dùng chạy `/push` (hoặc đóng gói phát hành bản mới).

---

## 5. Rủi ro & Cách phòng tránh

| STT | Rủi ro tiềm ẩn | Mức độ | Cách phòng tránh & Xử lý |
| :-: | :--- | :---: | :--- |
| 1 | **Chưa Share Google Sheet cho email Service Account (`PermissionError` / 403)** | Cao | UI tab Cài đặt hiển thị rõ `client_email` + nút Copy 1-click + nút *"Kiểm tra quyền ghi Sheet"*; bắt riêng `gspread.exceptions.APIError` / `PermissionError` để nhắc người dùng chia sẻ quyền **Người chỉnh sửa (Editor)** cho email đó. |
| 2 | **Lỗi `PermissionError` khi app cài vào ổ `C:\` cố ghi dữ liệu vào thư mục cài đặt** | Cao | `app_paths.get_data_dir()` tự động trỏ vào `%LOCALAPPDATA%\ThuyVanDaiNinh` khi chạy bản `.exe` (Sandbox chuẩn Windows). |
| 3 | **Thiếu DLL của `pywebview` / `pythonnet` trên máy tính đích** | Cao | Dùng `collect_all('webview')`, `collect_all('pythonnet')`, `collect_all('clr_loader')` trong `build_exe.spec` và kiểm thử thực tế file `.exe` đã build trước khi tạo file Setup. |
| 4 | **Rò rỉ khóa riêng (`private_key`) trong `service_account.json`** | Cao | Không bao giờ nhúng `service_account.json` vào mã nguồn, Git (`.gitignore`) hay vào trong file `.exe`; chỉ lưu cục bộ trong `<data_dir>` hoặc cho phép người dùng tự đặt cạnh `Setup_ThuyVanDaiNinh.exe` lúc cài máy mới. |
| 5 | **Lệch đường dẫn Autostart khi chuyển thư mục hoặc cài vào ổ `C:\`** | Trung bình | `windows_autostart.py` tự đối chiếu giá trị Registry với `get_target_command()` hiện tại và đồng bộ lại; Inno Setup đăng ký chính xác `"C:\...\ThuyVanDaiNinh.exe" --minimized`. |

---

## Trạng thái bàn giao phiên gần nhất

- **Đã hoàn thành (`v2.3.2`, commit `a0af7b4`):** Phát hành GitHub Release `https://github.com/thanhbb86/thuyvan_daininh/releases/tag/v2.3.2` và cài đặt thành công lên `C:\ThuyVanDaiNinh\` (chữ ký số `Valid` + timestamp DigiCert).
- **Kiến trúc hiện tại:** Gỡ bỏ hoàn toàn `pandas`/`numpy`/`tkinter` (dùng thuần `openpyxl` + `csv`), chuyển bộ cài sang **Inno Setup 6** (`ThuyVanDaiNinh_Setup_v2.3.2.exe`, 198 tệp / 25.3 MB) kèm tự ký số nội bộ SHA-256 (`installer/sign_tool.ps1` + `certs/Cai_Chung_Chi_Noi_Bo.bat`), thêm Single-Instance IPC (`single_instance.py`).
- **Lỗi vừa vá & kiểm thử PASS:** Khắc phục lỗi không bật được chế độ Tự động trên máy chậm/mới cài (`double bindEvents` trong `ui/app.js` + lưu/khôi phục `auto_sync_enabled` trong `gui.py`), bổ sung `#io-confirm-backdrop`, và chuyển trình cập nhật tại chỗ (`updater.py` + skill `github-auto-updater`) sang `.bat` thuần (`CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP` + `stdin=DEVNULL`) vượt qua test E2E dưới `pythonw.exe`.
- **Dọn dẹp workspace:** Đã xóa 137.36 MB rác build/bộ cài cũ và 7 script đời cũ (`installer/setup_wizard.py`, `installer/uninstaller.py`, `Khoi_Dong_An.vbs`, 4 tệp `.bat` dev).
- **Trạng thái Git local:** Các thay đổi dọn dẹp 7 tệp cũ, `release.ps1`, `gui.py`, `PLAN.md`, `GEMINI.md` đang ở local (chưa commit/push).
- **Bước tiếp theo ưu tiên:** (1) Chạy `/push` để đồng bộ bản dọn dẹp lên nhánh `main`; (2) Cài đè `ThuyVanDaiNinh_Setup_v2.3.2.exe` 1 lần trên máy tính khác và kiểm chứng nút Tự động + 1-click Auto-Update cho các bản về sau.
