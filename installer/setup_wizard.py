r"""
Module: installer/setup_wizard.py
Trinh cai dat 1-file (Setup_ThuyVanDaiNinh.exe) cho phep cai dat truc tiep len o C:\
tren bat ky may tinh Windows 10/11 nao khong can cai Python.
- Mac dinh cai vao: C:\ThuyVanDaiNinh (khong doi quyen Admin, cho phep doi thu muc).
- Du lieu nguoi dung luu chuan Sandbox tai %LOCALAPPDATA%\ThuyVanDaiNinh.
- Tu dong nhan service_account.json neu dat cung thu muc voi file Setup.
- Tao Shortcut Desktop, Start Menu, dang ky Add/Remove Programs & tuy chon Autostart.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
import winreg
import zipfile

APP_NAME = "Thủy Văn Đại Ninh"
APP_VERSION = "2.2.0"
APP_PUBLISHER = "Thủy Điện Đại Ninh — EVN Sync"
DEFAULT_INSTALL_DIR = r"C:\ThuyVanDaiNinh"
MAIN_EXE_NAME = "ThuyVanDaiNinh.exe"
UNINSTALL_EXE_NAME = "Uninstall.exe"

UNINSTALL_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ThuyVanDaiNinh"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "ThuyVanDaiNinhSyncApp"
LEGACY_RUN_VALUE_NAME = "ThuyDienDaiNinhSyncApp"
DATA_FOLDER_NAME = "ThuyVanDaiNinh"


def get_bundle_dir() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_setup_exe_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_data_dir() -> Path:
    local_appdata = os.environ.get("LOCALAPPDATA")
    base = Path(local_appdata) if local_appdata else (Path.home() / "AppData" / "Local")
    d = base / DATA_FOLDER_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def create_windows_shortcut(
    lnk_path: Path,
    target_exe: Path,
    working_dir: Path,
    description: str,
    arguments: str = "",
) -> None:
    """Tao file .lnk chuan Windows an toan 100% Unicode tieng Viet."""
    # @FIXED: WScript.Shell.CreateShortcut dung ANSI API (loi '?' khi duong dan .lnk co dau tieng Viet).
    # Tao .lnk tam tai %TEMP% (ASCII) roi di chuyen bang shutil.move (Win32 Unicode API).
    import tempfile
    import uuid

    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_lnk = Path(tempfile.gettempdir()) / f"tvdn_sc_{os.getpid()}_{uuid.uuid4().hex[:8]}.lnk"

    def ps_escape(s: str) -> str:
        return s.replace("'", "''")

    ps_script = (
        "$WshShell = New-Object -ComObject WScript.Shell; "
        f"$s = $WshShell.CreateShortcut('{ps_escape(str(tmp_lnk))}'); "
        f"$s.TargetPath = '{ps_escape(str(target_exe))}'; "
        f"$s.WorkingDirectory = '{ps_escape(str(working_dir))}'; "
        f"$s.IconLocation = '{ps_escape(str(target_exe))},0'; "
        f"$s.Description = '{ps_escape(description)}'; "
        + (f"$s.Arguments = '{ps_escape(arguments)}'; " if arguments else "")
        + "$s.Save()"
    )
    encoded = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=15,
            check=False,
        )
        if tmp_lnk.is_file():
            if lnk_path.exists():
                lnk_path.unlink()
            shutil.move(str(tmp_lnk), str(lnk_path))
    finally:
        if tmp_lnk.exists():
            try:
                tmp_lnk.unlink()
            except OSError:
                pass


def get_desktop_dir() -> Path:
    """Tim dung thu muc Desktop bang Win32 API SHGetFolderPathW (ho tro E:\\Desktop, OneDrive\\Desktop...)."""
    try:
        buf = ctypes.create_unicode_buffer(260)
        # CSIDL_DESKTOPDIRECTORY = 0x0010
        res = ctypes.windll.shell32.SHGetFolderPathW(0, 0x0010, 0, 0, buf)
        if res == 0 and buf.value and Path(buf.value).is_dir():
            return Path(buf.value)
    except Exception:
        pass
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as key:
            val, _ = winreg.QueryValueEx(key, "Desktop")
            expanded = os.path.expandvars(str(val))
            p = Path(expanded)
            if p.is_dir():
                return p
    except Exception:
        pass
    return Path.home() / "Desktop"


def test_dir_writable(target_dir: Path) -> bool:
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        probe = target_dir / ".write_test.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except Exception:
        return False


def stop_existing_app() -> None:
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", MAIN_EXE_NAME],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=10,
        )
    except Exception:
        pass


def register_uninstall_entry(install_dir: Path, size_kb: int) -> None:
    main_exe = install_dir / MAIN_EXE_NAME
    uninstall_exe = install_dir / UNINSTALL_EXE_NAME
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_PATH) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, APP_PUBLISHER)
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_dir))
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, f"{main_exe},0")
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{uninstall_exe}"')
        winreg.SetValueEx(key, "EstimatedSize", 0, winreg.REG_DWORD, max(1, int(size_kb)))
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)


def set_windows_autostart(main_exe: Path, enable: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
        if enable:
            cmd = f'"{main_exe.resolve()}" --minimized'
            winreg.SetValueEx(key, RUN_VALUE_NAME, 0, winreg.REG_SZ, cmd)
            try:
                winreg.DeleteValue(key, LEGACY_RUN_VALUE_NAME)
            except FileNotFoundError:
                pass
        else:
            for k in (RUN_VALUE_NAME, LEGACY_RUN_VALUE_NAME):
                try:
                    winreg.DeleteValue(key, k)
                except FileNotFoundError:
                    pass


def seed_update_source_if_available(setup_dir: Path) -> None:
    """Neu canh file Setup co version.json, ghi san update_source vao config.json (neu dang trong)."""
    if not (setup_dir / "version.json").is_file():
        return
    cfg_path = get_data_dir() / "config.json"
    cfg = {}
    if cfg_path.is_file():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    if not str(cfg.get("update_source", "")).strip():
        cfg["update_source"] = str(setup_dir.resolve())
        tmp = cfg_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, cfg_path)


def perform_install(
    payload_zip: Path,
    install_dir: Path,
    desktop: bool = True,
    startmenu: bool = True,
    autostart: bool = True,
    progress_cb=None,
) -> dict:
    """Thuc hien quy trinh cai dat dung chung cho ca che do GUI va --silent."""
    def _prog(pct: int, msg: str):
        if progress_cb:
            progress_cb(pct, msg)

    _prog(5, "Đang dừng phiên bản cũ (nếu đang chạy)...")
    stop_existing_app()

    _prog(12, f"Đang giải nén ứng dụng vào {install_dir}...")
    total_size = 0
    with zipfile.ZipFile(payload_zip, "r") as zf:
        members = zf.infolist()
        total_files = max(1, len(members))
        for idx, m in enumerate(members, start=1):
            zf.extract(m, install_dir)
            total_size += m.file_size
            if idx % 15 == 0 or idx == total_files:
                pct = 12 + int((idx / total_files) * 68)
                _prog(pct, f"Đang cài đặt tệp ({idx}/{total_files})...")

    main_exe = install_dir / MAIN_EXE_NAME
    uninstall_exe = install_dir / UNINSTALL_EXE_NAME
    if not main_exe.is_file():
        raise FileNotFoundError(f"Không tìm thấy {MAIN_EXE_NAME} sau khi giải nén.")

    # Seed config.json vao AppData neu chua co
    data_dir = get_data_dir()
    cfg_target = data_dir / "config.json"
    if not cfg_target.is_file():
        for cand in (install_dir / "_internal" / "config.json", install_dir / "config.json"):
            if cand.is_file():
                shutil.copy2(cand, cfg_target)
                break

    setup_dir = get_setup_exe_dir()
    seed_update_source_if_available(setup_dir)

    # Tu dong phat hien service_account.json dat canh file Setup
    copied_sa = False
    external_sa = setup_dir / "service_account.json"
    if external_sa.is_file():
        _prog(83, "Đang sao chép khóa Service Account vào vùng dữ liệu Sandbox...")
        shutil.copy2(external_sa, data_dir / "service_account.json")
        copied_sa = True

    if desktop:
        _prog(86, "Đang tạo Shortcut trên màn hình Desktop...")
        create_windows_shortcut(
            get_desktop_dir() / f"{APP_NAME}.lnk",
            main_exe,
            install_dir,
            f"{APP_NAME} — Giám sát & Đồng bộ EVN",
        )

    if startmenu:
        _prog(90, "Đang tạo lối tắt trong Start Menu...")
        appdata = os.environ.get("APPDATA")
        if appdata:
            sm_dir = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME
            create_windows_shortcut(
                sm_dir / f"{APP_NAME}.lnk",
                main_exe,
                install_dir,
                f"{APP_NAME} — Giám sát & Đồng bộ EVN",
            )
            if uninstall_exe.is_file():
                create_windows_shortcut(
                    sm_dir / f"Gỡ cài đặt {APP_NAME}.lnk",
                    uninstall_exe,
                    install_dir,
                    f"Gỡ cài đặt {APP_NAME}",
                )

    _prog(94, "Đang đăng ký thông tin ứng dụng với Windows...")
    register_uninstall_entry(install_dir, total_size // 1024)

    if autostart:
        _prog(97, "Đang cấu hình khởi động cùng Windows...")
        set_windows_autostart(main_exe, True)

    _prog(100, "Cài đặt hoàn tất!")
    return {
        "install_dir": install_dir,
        "main_exe": main_exe,
        "data_dir": data_dir,
        "copied_sa": copied_sa,
    }


class SetupWizardApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Cài đặt — {APP_NAME} v{APP_VERSION}")
        self.geometry("600x490")
        self.resizable(False, False)
        self.configure(bg="#0A0A0A")

        self.bundle_dir = get_bundle_dir()
        self.payload_zip = self.bundle_dir / "payload.zip"
        ico = self.bundle_dir / "app_icon.ico"
        if ico.is_file():
            try:
                self.iconbitmap(str(ico))
            except Exception:
                pass

        self.var_dir = tk.StringVar(value=DEFAULT_INSTALL_DIR)
        self.var_desktop = tk.BooleanVar(value=True)
        self.var_startmenu = tk.BooleanVar(value=True)
        self.var_autostart = tk.BooleanVar(value=True)
        self.var_launch = tk.BooleanVar(value=True)
        self._installing = False

        self._style_widgets()
        self._build_ui()

    def _style_widgets(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "IObit.Horizontal.TProgressbar",
            troughcolor="#292929",
            background="#42DE7A",
            bordercolor="#292929",
            lightcolor="#42DE7A",
            darkcolor="#007C19",
            thickness=10,
        )

    def _build_ui(self) -> None:
        # Header
        header = tk.Frame(self, bg="#0A0A0A", padx=24, pady=16)
        header.pack(fill=tk.X)

        logo_png = self.bundle_dir / "app_logo.png"
        if logo_png.is_file():
            try:
                from PIL import Image, ImageTk
                im = Image.open(logo_png).resize((44, 44), Image.Resampling.LANCZOS)
                self._logo_tk = ImageTk.PhotoImage(im)
                tk.Label(header, image=self._logo_tk, bg="#0A0A0A").pack(side=tk.LEFT, padx=(0, 14))
            except Exception:
                pass

        h_text = tk.Frame(header, bg="#0A0A0A")
        h_text.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(
            h_text,
            text=f"Cài Đặt {APP_NAME}",
            font=("Segoe UI", 15, "bold"),
            fg="#FFFFFF",
            bg="#0A0A0A",
        ).pack(anchor=tk.W)
        tk.Label(
            h_text,
            text=f"Phiên bản {APP_VERSION} • Giao diện IObit v16 • Xác thực Google Service Account",
            font=("Segoe UI", 9),
            fg="#989898",
            bg="#0A0A0A",
        ).pack(anchor=tk.W)

        # Stage Card
        stage = tk.Frame(self, bg="#191919", padx=22, pady=18)
        stage.pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 16))

        # Target Directory
        tk.Label(
            stage,
            text="Thư mục cài đặt trên máy tính (khuyên dùng trực tiếp trên ổ C:):",
            font=("Segoe UI", 9, "bold"),
            fg="#D9D9D9",
            bg="#191919",
        ).pack(anchor=tk.W)

        dir_row = tk.Frame(stage, bg="#191919")
        dir_row.pack(fill=tk.X, pady=(6, 12))

        self.entry_dir = tk.Entry(
            dir_row,
            textvariable=self.var_dir,
            font=("Consolas", 10),
            bg="#0A0A0A",
            fg="#FFFFFF",
            insertbackground="#FFFFFF",
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground="#383838",
            highlightcolor="#42DE7A",
        )
        self.entry_dir.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6)

        self.btn_browse = tk.Button(
            dir_row,
            text="Chọn thư mục...",
            font=("Segoe UI", 9, "bold"),
            bg="#333333",
            fg="#D9D9D9",
            activebackground="#3B3B3B",
            relief=tk.FLAT,
            padx=14,
            pady=5,
            cursor="hand2",
            command=self._choose_dir,
        )
        self.btn_browse.pack(side=tk.LEFT, padx=(8, 0))

        # Sandbox Info
        # @FIXED: Tcl/Tk chi chap nhan font size kieu so nguyen int (khong dung 8.5/9.5) - Khong duoc xoa logic nay
        tk.Label(
            stage,
            text="Dữ liệu cấu hình, khóa service_account.json & tệp xuất được lưu an toàn tại %LOCALAPPDATA%\\ThuyVanDaiNinh.",
            font=("Segoe UI", 9),
            fg="#42DE7A",
            bg="#191919",
            wraplength=510,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 12))

        # Options Card
        opts = tk.Frame(stage, bg="#1F1F1F", padx=14, pady=10)
        opts.pack(fill=tk.X, pady=(0, 14))

        for text, var in (
            ("Tạo biểu tượng (Shortcut) ngoài màn hình Desktop", self.var_desktop),
            ("Tạo lối tắt trong Start Menu Windows", self.var_startmenu),
            ("Bật tự động khởi động cùng Windows (chạy ẩn dưới khay hệ thống)", self.var_autostart),
            ("Mở ứng dụng ngay sau khi cài đặt hoàn tất", self.var_launch),
        ):
            tk.Checkbutton(
                opts,
                text=text,
                variable=var,
                font=("Segoe UI", 10),
                fg="#D9D9D9",
                bg="#1F1F1F",
                activebackground="#1F1F1F",
                activeforeground="#FFFFFF",
                selectcolor="#0A0A0A",
            ).pack(anchor=tk.W, pady=2)

        # Progress Area
        self.lbl_status = tk.Label(
            stage,
            text="Sẵn sàng cài đặt. Nhấn 'Cài Đặt Ngay' để bắt đầu.",
            font=("Segoe UI", 9),
            fg="#989898",
            bg="#191919",
        )
        self.lbl_status.pack(anchor=tk.W, pady=(2, 6))

        self.progress = ttk.Progressbar(
            stage,
            style="IObit.Horizontal.TProgressbar",
            mode="determinate",
            maximum=100,
            value=0,
        )
        self.progress.pack(fill=tk.X, pady=(0, 14))

        # Buttons
        btn_row = tk.Frame(stage, bg="#191919")
        btn_row.pack(fill=tk.X, side=tk.BOTTOM)

        self.btn_cancel = tk.Button(
            btn_row,
            text="Thoát",
            font=("Segoe UI", 10, "bold"),
            bg="#333333",
            fg="#D9D9D9",
            activebackground="#3B3B3B",
            relief=tk.FLAT,
            padx=20,
            pady=8,
            cursor="hand2",
            command=self.destroy,
        )
        self.btn_cancel.pack(side=tk.RIGHT, padx=(10, 0))

        self.btn_install = tk.Button(
            btn_row,
            text="Cài Đặt Ngay",
            font=("Segoe UI", 10, "bold"),
            bg="#3FDD78",
            fg="#083A0F",
            activebackground="#41E57D",
            relief=tk.FLAT,
            padx=26,
            pady=8,
            cursor="hand2",
            command=self._start_install,
        )
        self.btn_install.pack(side=tk.RIGHT)

    def _choose_dir(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.var_dir.get() or "C:\\")
        if chosen:
            p = Path(chosen)
            if p.name.lower() != "thuyvandaininh":
                p = p / "ThuyVanDaiNinh"
            self.var_dir.set(str(p))

    def _set_progress(self, pct: int, msg: str) -> None:
        self.after(0, lambda: (self.progress.configure(value=pct), self.lbl_status.configure(text=msg)))

    def _start_install(self) -> None:
        if self._installing:
            return
        if not self.payload_zip.is_file():
            messagebox.showerror("Lỗi gói cài đặt", f"Không tìm thấy tệp payload bên trong bộ cài: {self.payload_zip}")
            return

        install_dir = Path(self.var_dir.get().strip())
        if not str(install_dir) or len(install_dir.parts) <= 1:
            messagebox.showerror("Đường dẫn không hợp lệ", "Vui lòng chọn một thư mục cài đặt hợp lệ (ví dụ: C:\\ThuyVanDaiNinh).")
            return

        if not test_dir_writable(install_dir):
            messagebox.showerror(
                "Không có quyền ghi thư mục",
                f"Không thể ghi vào '{install_dir}'.\n\n"
                "Hãy chọn thư mục 'C:\\ThuyVanDaiNinh' (không cần quyền Admin) "
                "hoặc chạy file Setup bằng quyền 'Run as administrator'.",
            )
            return

        self._installing = True
        self.btn_install.configure(state=tk.DISABLED, text="Đang cài đặt...")
        self.btn_browse.configure(state=tk.DISABLED)
        self.entry_dir.configure(state=tk.DISABLED)

        opts = {
            "install_dir": install_dir,
            "desktop": self.var_desktop.get(),
            "startmenu": self.var_startmenu.get(),
            "autostart": self.var_autostart.get(),
            "launch": self.var_launch.get(),
        }
        threading.Thread(target=self._install_worker, args=(opts,), daemon=True).start()

    def _install_worker(self, opts: dict) -> None:
        install_dir: Path = opts["install_dir"]
        try:
            res = perform_install(
                payload_zip=self.payload_zip,
                install_dir=install_dir,
                desktop=opts["desktop"],
                startmenu=opts["startmenu"],
                autostart=opts["autostart"],
                progress_cb=self._set_progress,
            )
            main_exe = res["main_exe"]
            copied_sa = res["copied_sa"]

            sa_note = (
                "\n• Đã tự động nạp khóa service_account.json đặt cạnh bộ cài."
                if copied_sa
                else "\n• Lưu ý: Sau khi mở app, vào mục 'Cài đặt' để nạp file khóa Google Service Account (service_account.json)."
            )

            def on_done():
                messagebox.showinfo(
                    "Cài đặt thành công",
                    f"Đã cài đặt {APP_NAME} thành công vào:\n{install_dir}\n"
                    f"Dữ liệu lưu an toàn tại: {res['data_dir']}"
                    f"{sa_note}",
                )
                if opts["launch"]:
                    try:
                        subprocess.Popen([str(main_exe)], cwd=str(install_dir))
                    except Exception:
                        pass
                self.destroy()

            self.after(0, on_done)
        except Exception as e:
            def on_err():
                self._installing = False
                self.btn_install.configure(state=tk.NORMAL, text="Cài Đặt Ngay")
                self.btn_browse.configure(state=tk.NORMAL)
                self.entry_dir.configure(state=tk.NORMAL)
                self.lbl_status.configure(text=f"Lỗi cài đặt: {e}", fg="#FF0054")
                messagebox.showerror("Lỗi cài đặt", f"Không thể hoàn tất cài đặt:\n{e}")

            self.after(0, on_err)


def run_silent_install(argv: list[str]) -> int:
    install_dir = Path(DEFAULT_INSTALL_DIR)
    launch = "--no-launch" not in argv
    autostart = "--no-autostart" not in argv
    for arg in argv:
        if arg.startswith("--dir="):
            install_dir = Path(arg.split("=", 1)[1].strip('"'))
    payload_zip = get_bundle_dir() / "payload.zip"
    if not payload_zip.is_file():
        return 2
    if not test_dir_writable(install_dir):
        return 3
    res = perform_install(
        payload_zip=payload_zip,
        install_dir=install_dir,
        desktop=True,
        startmenu=True,
        autostart=autostart,
    )
    if launch:
        try:
            subprocess.Popen([str(res["main_exe"])], cwd=str(install_dir))
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    if "--silent" in sys.argv:
        sys.exit(run_silent_install(sys.argv[1:]))
    app = SetupWizardApp()
    app.mainloop()
