# Thủy Văn Đại Ninh — Hệ Thống Giám Sát & Đồng Bộ EVN (v2.3.0)

Ứng dụng Desktop Windows chạy ổn định 24/7 giúp tự động thu thập số liệu quan trắc thủy văn theo giờ từ Cổng thông tin Hồ chứa Thủy điện EVN (mặc định **Hồ Đại Ninh — ID: 45**), đồng bộ 2 chiều lên Google Sheets bằng **Google Service Account**, sở hữu giao diện **IObit UI Kit v16 (Dual-Theme Classic Dark & White Light)** và tích hợp cơ chế **Tự động cập nhật tại chỗ (In-Place Auto-Updater)** không cần gỡ cài đặt cũ.

---

## Tính năng chính
- **Thu thập số liệu EVN 10 cột chuẩn:** Cào đa luồng (`ThreadPoolExecutor`), xử lý mốc `24:00` = `00:00` ngày kế tiếp, lọc bản ghi fallback tương lai và xử lý chuyển giao đêm giao thừa `31/12` → `01/01`.
- **Đồng bộ 2 Sheet Google Sheets:**
  - Sheet ngày (`daininh`): Khuôn mẫu cố định **25 dòng** (`01:00` → `24:00`), tự reset khi sang ngày mới, xóa dòng dư > 25.
  - Sheet lưu trữ năm (`data_daininh`): Tự động ánh xạ `Htl` và `Qve` cho 3 mốc `07:00`, `16:00`, `24:00`, tự tạo dòng ngày mới, hỗ trợ điền bù ngày hôm qua và điền bù khoảng ngày quá khứ (GUI & CLI).
- **Xác thực Google Service Account (24/7):** Không cần đăng nhập trình duyệt, không hết hạn phiên OAuth; hỗ trợ nạp file `service_account.json` hoặc dán JSON, sao chép Email 1-click để Share quyền Editor và kiểm tra quyền truy cập trực tiếp.
- **Giao diện IObit UI Kit v16:** Hỗ trợ chuyển đổi tức thì **Classic Dark ↔ White Light**, chạy ẩn dưới khay hệ thống (`System Tray`), tự động khởi động cùng Windows (`--minimized`) và tự sửa lệch đường dẫn Registry.
- **Đóng gói `.exe` & Tự động cập nhật tại chỗ:** Đóng gói 1 file `Setup_ThuyVanDaiNinh.exe` cài trực tiếp lên `C:\ThuyVanDaiNinh` (dữ liệu lưu chuẩn Sandbox tại `%LOCALAPPDATA%\ThuyVanDaiNinh`), kèm nút **Cập Nhật** tải/ghi đè trực tiếp `ThuyVanDaiNinh_update.zip` (xác minh SHA-256 + tự động rollback nếu lỗi).

---

## Công nghệ sử dụng
- **Ngôn ngữ:** Python 3.12+
- **Giao diện Desktop:** `pywebview` (Microsoft Edge WebView2) + **IObit UI Kit v16** (HTML5, CSS Variables, Vanilla JS)
- **Xử lý dữ liệu & Xuất báo cáo:** `openpyxl` & `csv` chuẩn Python (Excel `.xlsx` & CSV `utf-8-sig` ghi nguyên tử — đã gỡ bỏ hoàn toàn `pandas`/`numpy` để giảm hơn 700 tệp `.pyd`/`.dll`)
- **Tích hợp Google Sheets:** `gspread`, `google-auth` (`service_account.Credentials`)
- **Tiện ích Windows & Đóng gói:** `pystray`, `Pillow`, `PyInstaller` + **Inno Setup 6** (bộ cài đặt chuẩn Windows ~25 MB, hỗ trợ Single-Instance & tự cập nhật tại chỗ)

---

## Cấu trúc thư mục cơ bản
```text
thuy_dien_dai_ninh/
├── gui.py                   # Điểm khởi chạy & Bridge Controller (pywebview + Worker Threads)
├── app_paths.py             # Quản lý resource_dir, Sandbox data_dir (AppData) & Atomic Write
├── crawler.py               # Cào dữ liệu EVN 10 cột đa luồng & xuất Excel/CSV
├── google_auth_manager.py   # Quản lý xác thực Google Service Account (service_account.json)
├── gsheet_sync.py           # Đồng bộ sheet ngày (daininh) & sheet lưu trữ năm (data_daininh)
├── version.py               # Quản lý phiên bản & build_meta.json
├── updater.py               # Cơ chế Tự động cập nhật tại chỗ (SHA-256 + Hot-Swap + Rollback)
├── windows_autostart.py     # Quản lý & tự đồng bộ Registry khởi động cùng Windows
├── tray_manager.py          # Biểu tượng System Tray & thông báo tự tắt sau 10s
├── sync_archive.py          # Công cụ CLI đồng bộ / điền bù sheet data_daininh
├── ui/                      # Giao diện IObit UI Kit v16 (index.html, app.css, app.js, assets/iobit/)
├── installer/               # Trình cài đặt Setup Wizard, Uninstaller & script đóng gói tự động
├── build_exe.spec           # Cấu hình PyInstaller đóng gói ứng dụng chính
├── Dong_Goi_Cap_Nhat.bat    # Script 1-click build bản cập nhật & bộ cài đặt .exe mới
└── rules/                   # Bản đồ kiến trúc & ranh giới module (architecture-map.md)
```

---

## Hướng dẫn cài đặt và chạy thử

### 1. Chạy từ mã nguồn Python
```powershell
pip install -r requirements.txt
python gui.py
```
Hoặc dùng trực tiếp các script có sẵn trên Windows:
- `Cai_Dat_Thu_Vien.bat` — Cài đặt thư viện phụ thuộc.
- `Chay_Bang_Python.bat` / `Khoi_Dong_An.vbs` — Khởi chạy ứng dụng không hiện cửa sổ console đen.
- `Chay_Co_Console_Debug.bat` — Khởi chạy kèm console xem log chi tiết.

### 2. Đóng gói bản cài đặt `.exe` & gói cập nhật tại chỗ
Chạy lệnh hoặc bấm đúp `Dong_Goi_Cap_Nhat.bat`:
```powershell
python installer/build_installer.py
```
Đầu ra tại `dist_installer/`:
- `Setup_ThuyVanDaiNinh.exe` — Bộ cài đặt 1-file cài trực tiếp vào `C:\ThuyVanDaiNinh` cho máy tính không cài Python.
- `ThuyVanDaiNinh_update.zip` & `version.json` — Gói cập nhật tại chỗ cho nút **Cập Nhật** trong ứng dụng.

> **Lưu ý bảo mật:** Không bao giờ commit file khóa `service_account.json`, `credentials.json` hoặc `token.json` lên Git (đã được loại trừ trong `.gitignore`).
