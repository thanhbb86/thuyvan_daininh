---
trigger: always_on
description: "Bản đồ kiến trúc dự án Thủy Văn Đại Ninh, luồng dữ liệu và ranh giới bảo vệ module"
---

# BẢN ĐỒ KIẾN TRÚC & LUỒNG DỮ LIỆU DỰ ÁN (ARCHITECTURE MAP)
Trước khi thêm tính năng hoặc sửa bất kỳ file nào, bắt buộc đối chiếu bản đồ này để đặt code đúng chỗ và không làm hỏng các module khác:

## 1. CẤU TRÚC THƯ MỤC & TRÁCH NHIỆM (MODULE RESPONSIBILITIES)
- `ui/` (`index.html`, `app.css`, `app.js`, `assets/iobit/`): Tầng Giao diện người dùng theo chuẩn **IObit UI Kit v16** (Dual-Theme Classic Dark & White Light). Chỉ hiển thị dữ liệu, gửi yêu cầu qua `window.pywebview.api.*` và nhận sự kiện từ `window.AppEvents.*`. TUYỆT ĐỐI KHÔNG đọc/ghi ổ cứng trực tiếp hay chứa logic nghiệp vụ cào EVN/Google Sheets.
- `gui.py`: Tầng Điều phối (Desktop Bridge Controller). Khởi tạo cửa sổ `pywebview` (Edge WebView2), điều phối Worker Threads, quản lý vòng lặp Auto-Sync bằng `threading.Event` và nối `tray_manager.py` với `ui/`.
- `tray_manager.py`: Quản lý biểu tượng khay hệ thống Windows (`pystray`) và thông báo tự tắt sau 10 giây.
- `single_instance.py`: Khóa đơn bản thể (`SingleInstanceGuard` — Windows Named Mutex + Loopback IPC `127.0.0.1`) để bấm Shortcut Desktop luôn bật cửa sổ đang chạy lên phía trước thay vì mở thêm tiến trình mới.
- `crawler.py`: Tầng Dịch vụ thu thập số liệu EVN (`DaiNinhCrawler`) 10 cột chuẩn đa luồng và xuất Excel/CSV bằng Atomic Write (`utf-8-sig`).
- `google_auth_manager.py`: Tầng Dịch vụ xác thực **Google Service Account** (`service_account.json`), kiểm tra hợp lệ khóa, xác minh quyền truy cập Spreadsheet.
- `gsheet_sync.py`: Tầng Dịch vụ đồng bộ Google Sheets (`GoogleSheetSync`): khuôn mẫu cố định 25 dòng cho sheet ngày (`daininh`), lưu trữ năm 3 mốc `07:00`/`16:00`/`24:00` (`data_daininh`), điền bù quá khứ, và đọc/ghi `config.json`.
- `app_paths.py`: Tầng Hạ tầng đường dẫn & Atomic File Write (`get_resource_dir()`, `get_data_dir()` trỏ vào `%LOCALAPPDATA%\ThuyVanDaiNinh` khi đóng gói `.exe`, `atomic_write_*()`).
- `version.py` & `updater.py`: Quản lý phiên bản (`build_meta.json`), kiểm tra manifest (`version.json` / GitHub Releases API), xác minh SHA-256 và thực thi cập nhật tại chỗ (In-Place Hot-Swap + rollback an toàn).
- `windows_autostart.py`: Quản lý Registry khởi động cùng Windows (`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`) kèm cơ chế tự kiểm tra/đồng bộ lại đường dẫn.
- `sync_archive.py`: Công cụ CLI độc lập chạy đồng bộ/điền bù `data_daininh`.
- `installer/` (`ThuyVanDaiNinh.iss`, `build_installer.py`): Bộ đóng gói chuẩn Windows bằng **Inno Setup 6** xuất `Setup_ThuyVanDaiNinh.exe` (~25 MB) cài trực tiếp lên `C:\ThuyVanDaiNinh`, cùng gói cập nhật In-Place `.zip` & `.sha256`.

## 2. LUỒNG DỮ LIỆU BẮT BUỘC (STRICT DATA FLOW)
`[IObit UI (ui/)] <--(pywebview JS API / AppEvents)--> [Controller (gui.py)] <--> [Services (crawler.py, gsheet_sync.py, google_auth_manager.py, windows_autostart.py)] <--> [Sandbox Storage (app_paths.py -> %LOCALAPPDATA%\ThuyVanDaiNinh) / EVN / Google Sheets API]`
- **Quy tắc cấm:**
  - Mọi tác vụ mạng (EVN, Google Sheets) và xuất Excel/CSV bắt buộc chạy trên Worker Thread riêng, có `timeout <= 15s`.
  - Mọi thao tác lưu file cấu hình/khóa (`config.json`, `service_account.json`) bắt buộc đi qua `app_paths.get_data_dir()` và `atomic_write_*()`.

## 3. DANH SÁCH FILE LÕI BẢO VỆ NGHIÊM NGẶT (CORE PROTECTED FILES)
CẤM tự ý đổi tên hàm công khai, tham số đầu vào hoặc cấu trúc dữ liệu trả về của các file sau:
- `app_paths.py`: `get_resource_dir()`, `get_data_dir()`, `get_app_dir()`, `get_output_dir()`, `atomic_write_json()`, `atomic_write_text()`.
- `crawler.py`: `DaiNinhCrawler` (`crawl_hour`, `crawl_date`, `crawl_latest`, `crawl_key_hours`, `export_excel`, `export_csv`).
- `google_auth_manager.py`: `GoogleAuthManager` (`get_credentials`, `get_connection_status`, `import_service_account_file`, `import_service_account_json`, `disconnect`).
- `gsheet_sync.py`: `load_config()`, `save_config()`, `GoogleSheetSync` (`ensure_fixed_template`, `sync_records`, `sync_to_data_archive`, `sync_daininh_sheet_to_archive`, `backfill_archive_range`).
- `windows_autostart.py`: `get_target_command()`, `is_autostart_enabled()`, `get_autostart_status()`, `set_autostart()`, `sync_autostart_if_needed()`.

## 4. QUY TẮC CÔ LẬP KHI SỬA CODE (BLAST-RADIUS CONTROL)
- **Giới hạn tối đa 3 file:** Trong một bước chỉnh sửa nhỏ, không tự ý sửa quá 3 file cùng lúc nếu chưa thống nhất với người dùng.
- **Bảo toàn chữ ký hàm:** Giữ nguyên chữ ký hàm ở tầng Service để `gui.py` và `sync_archive.py` không bị lỗi dây chuyền.
- **Tự động cập nhật Bản đồ:** Khi thêm module mới, cập nhật ngay vào mục 1 của file này.
