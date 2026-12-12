# GEMINI.md — QUY TẮC WORKSPACE DỰ ÁN THỦY VĂN ĐẠI NINH

Dự án: **Thủy Văn Đại Ninh** (Desktop Windows — Python + `pywebview` + IObit UI Kit v16 + Google Service Account + In-Place Auto-Updater).

---

## DANH SÁCH LỖI ĐÃ KHÓA (ANTI-REGRESSION)

1. **`_tkinter.TclError: expected integer but got "8.5"` khi chạy GUI `Setup_ThuyVanDaiNinh.exe` (`installer/setup_wizard.py`):**
   - **Nguyên nhân:** Tcl/Tk (`tkinter`) chỉ chấp nhận cỡ chữ (`font` size) kiểu số nguyên (`int`); truyền số thập phân như `8.5` hoặc `9.5` gây crash ngay trong `_build_ui()`.
   - **Cách khắc phục & Khóa:** Toàn bộ tuple `font=("Segoe UI", size)` trong `installer/setup_wizard.py` và `installer/uninstaller.py` bắt buộc dùng số nguyên (`9`, `10`, `14`, `15`). Luôn kiểm thử khởi tạo GUI `SetupWizardApp` & `UninstallerApp` (không chỉ test `--silent`) trước khi phát hành.

2. **Lỗi `FileNotFoundException` khi tạo Shortcut `.lnk` có dấu tiếng Việt bằng `WScript.Shell` (`installer/setup_wizard.py`):**
   - **Nguyên nhân:** `WScript.Shell.CreateShortcut` dùng ANSI API nên chuyển ký tự tiếng Việt có dấu thành `?` gây lỗi không lưu được tệp trên NTFS.
   - **Cách khắc phục & Khóa:** Luôn tạo `.lnk` tạm trong `%TEMP%` với tên ASCII sạch rồi di chuyển sang đường dẫn tiếng Việt đích bằng `shutil.move` (Win32 Unicode API), và lấy đường dẫn Desktop bằng `SHGetFolderPathW` (`CSIDL_DESKTOPDIRECTORY = 0x0010`).

3. **Lỗi thiếu `import os` khi xuất Excel/CSV & sai năm đêm giao thừa (`crawler.py`):**
   - **Cách khắc phục & Khóa:** Dùng `pathlib.Path` + Atomic File Write (`.tmp` → `os.replace`) với `encoding="utf-8-sig"` cho CSV, và kiểm tra chuyển giao năm `31/12` → `01/01` trong `crawl_latest()`.
