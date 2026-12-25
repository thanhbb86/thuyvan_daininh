r"""
Module: installer/setup_wizard.py
Trinh cai dat 1-file (Setup_ThuyVanDaiNinh.exe) cho phep cai dat truc tiep len o C:\
tren may tinh Windows 10/11 khong can cai Python.
- Su dung 100% Win32 COM API (IShellLink + IPersistFile) de tao Shortcut tieng Viet.
- Gui lenh IPC QUIT lich su de ung dung cu tu thoat (KHONG dung PowerShell, KHONG dung taskkill /F).
- Hau kiem du 100% tep sau giai nen (bao gom _internal/_ctypes.pyd).
- Lam sach bien moi truong PyInstaller (_MEIPASS/_PYI_*) khi khoi chay ung dung sau cai dat.
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import winreg
import zipfile

APP_NAME = "Thủy Văn Đại Ninh"
APP_VERSION = "2.2.1"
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


def build_clean_subprocess_env() -> dict[str, str]:
    """
    Loai bo toan bo bien moi truong noi bo cua PyInstaller (_MEIPASS, _PYI_*, TCL/TK)
    de khi Setup_ThuyVanDaiNinh.exe khoi chay ThuyVanDaiNinh.exe khong bao gio bi loi
    'No module named _ctypes' do tro nham vao thu muc tam cua Setup!
    """
    # @FIXED: Lam sach bien moi truong PyInstaller khi spawn exe con tranh loi No module named '_ctypes' - Do not remove
    env = dict(os.environ)
    for k in list(env.keys()):
        ku = k.upper()
        if ku.startswith(("_PYI", "_MEI")) or ku in (
            "TCL_LIBRARY",
            "TK_LIBRARY",
            "PYTHONHOME",
            "PYTHONPATH",
        ):
            env.pop(k, None)

    meipass = getattr(sys, "_MEIPASS", "") or ""
    if "PATH" in env:
        parts = env["PATH"].split(os.pathsep)
        cleaned = []
        for p in parts:
            pl = p.lower()
            if meipass and pl.rstrip("\\/") == meipass.lower().rstrip("\\/"):
                continue
            if "\\_mei" in pl or "/_mei" in pl:
                continue
            cleaned.append(p)
        env["PATH"] = os.pathsep.join(cleaned)
    return env


def launch_clean_detached(exe_path: Path, working_dir: Path) -> None:
    """Khoi chay ThuyVanDaiNinh.exe doc lap voi moi truong sach 100%."""
    flags = (
        getattr(subprocess, "DETACHED_PROCESS", 0)
        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    )
    subprocess.Popen(
        [str(exe_path)],
        cwd=str(working_dir),
        env=build_clean_subprocess_env(),
        close_fds=True,
        creationflags=flags,
    )


def create_windows_shortcut(
    lnk_path: Path,
    target_exe: Path,
    working_dir: Path,
    description: str,
    arguments: str = "",
) -> None:
    """Tao file .lnk chuan Windows bang Win32 COM IShellLink + IPersistFile (ho tro 100% Unicode tieng Viet)."""
    # @FIXED: Dung Win32 COM IShellLink + IPersistFile thay PowerShell EncodedCommand de tranh canh bao Kaspersky PDM
    import pythoncom
    from win32com.shell import shell

    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    pythoncom.CoInitialize()
    try:
        shortcut = pythoncom.CoCreateInstance(
            shell.CLSID_ShellLink,
            None,
            pythoncom.CLSCTX_INPROC_SERVER,
            shell.IID_IShellLink,
        )
        shortcut.SetPath(str(target_exe))
        shortcut.SetWorkingDirectory(str(working_dir))
        shortcut.SetDescription(description)
        shortcut.SetIconLocation(str(target_exe), 0)
        if arguments:
            shortcut.SetArguments(arguments)

        persist_file = shortcut.QueryInterface(pythoncom.IID_IPersistFile)
        persist_file.Save(str(lnk_path), 0)
    finally:
        pythoncom.CoUninitialize()


def get_desktop_dir() -> Path:
    """Tim dung thu muc Desktop bang Win32 API SHGetFolderPathW."""
    try:
        buf = ctypes.create_unicode_buffer(260)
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


def _wait_pid_exit(pid: int, timeout_ms: int = 5000) -> None:
    if not pid or sys.platform != "win32":
        return
    try:
        SYNCHRONIZE = 0x00100000
        h = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
        if h:
            try:
                ctypes.windll.kernel32.WaitForSingleObject(h, int(timeout_ms))
            finally:
                ctypes.windll.kernel32.CloseHandle(h)
    except Exception:
        pass


def request_existing_app_quit() -> None:
    """
    Gui lenh IPC 'QUIT' toi ung dung dang chay ngam (qua instance.json) va doi thoat han.
    KHONG dung taskkill /F de tranh canh bao Kaspersky PDM.
    """
    # @FIXED: Dung IPC QUIT qua loopback 127.0.0.1 de dong sach app dang an duoi System Tray - Do not remove
    inst_file = get_data_dir() / "instance.json"
    if inst_file.is_file():
        try:
            info = json.loads(inst_file.read_text(encoding="utf-8"))
            port = int(info.get("port") or 0)
            pid = int(info.get("pid") or 0)
            if port > 0:
                with socket.create_connection(("127.0.0.1", port), timeout=1.5) as s:
                    s.settimeout(1.5)
                    s.sendall(b"QUIT\n")
                    s.recv(32)
                if pid:
                    _wait_pid_exit(pid, timeout_ms=5000)
                time.sleep(0.5)
        except Exception:
            pass


def is_file_locked(path: Path) -> bool:
    """Kiem tra xem file dich co dang bi tien trinh khac giu khoa khong."""
    if not path.is_file():
        return False
    try:
        with open(path, "r+b"):
            return False
    except PermissionError:
        return True
    except OSError:
        return True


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
    autostart: bool = False,
    progress_cb=None,
) -> dict:
    """Thuc hien quy trinh cai dat dung chung cho ca che do GUI va --silent."""
    def _prog(pct: int, msg: str):
        if progress_cb:
            progress_cb(pct, msg)

    _prog(5, "Đang yêu cầu ứng dụng đang chạy (nếu có) thoát an toàn...")
    request_existing_app_quit()

    main_exe = install_dir / MAIN_EXE_NAME
    if is_file_locked(main_exe):
        raise PermissionError(
            "Ứng dụng Thủy Văn Đại Ninh vẫn đang chạy ngầm dưới khay hệ thống (System Tray).\n\n"
            "Vui lòng bấm chuột phải vào biểu tượng Thủy Văn Đại Ninh ở góc phải thanh Taskbar "
            "→ chọn 'Thoát hoàn toàn', rồi bấm 'Cài Đặt Ngay' lại!"
        )

    _prog(12, f"Đang giải nén ứng dụng vào {install_dir}...")
    total_size = 0
    expected_files: list[str] = []
    with zipfile.ZipFile(payload_zip, "r") as zf:
        members = zf.infolist()
        total_files = max(1, len(members))
        for idx, m in enumerate(members, start=1):
            try:
                zf.extract(m, install_dir)
            except PermissionError as e:
                raise PermissionError(
                    f"Tệp '{m.filename}' đang bị khóa bởi phiên bản cũ đang chạy.\n"
                    "Hãy tắt hoàn toàn Thủy Văn Đại Ninh dưới khay hệ thống rồi thử lại!"
                ) from e
            if not m.is_dir():
                expected_files.append(m.filename)
            total_size += m.file_size
            if idx % 20 == 0 or idx == total_files:
                pct = 12 + int((idx / total_files) * 66)
                _prog(pct, f"Đang cài đặt tệp ({idx}/{total_files})...")

    # Hau kiem toan ven du 100% tep sau giai nen (tranh thieu _ctypes.pyd)
    _prog(80, "Đang kiểm tra toàn vẹn các tệp đã giải nén...")
    missing = [rel for rel in expected_files if not (install_dir / rel).is_file()]
    if missing:
        sample = ", ".join(missing[:5])
        raise RuntimeError(
            f"Giải nén chưa đủ tệp (thiếu {len(missing)} tệp, ví dụ: {sample}). "
            "Kiểm tra ứng dụng cũ đã tắt hoàn toàn và thử cài lại."
        )

    uninstall_exe = install_dir / UNINSTALL_EXE_NAME
    data_dir = get_data_dir()
    cfg_target = data_dir / "config.json"
    if not cfg_target.is_file():
        for cand in (install_dir / "_internal" / "config.json", install_dir / "config.json"):
            if cand.is_file():
                shutil.copy2(cand, cfg_target)
                break

    setup_dir = get_setup_exe_dir()
    seed_update_source_if_available(setup_dir)

    copied_sa = False
    external_sa = setup_dir / "service_account.json"
    if external_sa.is_file():
        _prog(84, "Đang sao chép khóa Service Account vào vùng dữ liệu Sandbox...")
        shutil.copy2(external_sa, data_dir / "service_account.json")
        copied_sa = True

    if desktop:
        _prog(87, "Đang tạo Shortcut trên màn hình Desktop...")
        create_windows_shortcut(
            get_desktop_dir() / f"{APP_NAME}.lnk",
            main_exe,
            install_dir,
            f"{APP_NAME} — Giám sát & Đồng bộ EVN",
        )

    if startmenu:
        _prog(91, "Đang tạo lối tắt trong Start Menu...")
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

    _prog(95, "Đang đăng ký thông tin ứng dụng với Windows...")
    register_uninstall_entry(install_dir, total_size // 1024)

    if autostart:
        _prog(98, "Đang cấu hình khởi động cùng Windows...")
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
        # @FIXED: Tang kich thuoc cua so len 660x560 + resizable de khong bi cat nut/chu o Windows DPI 125%-150%
        self.geometry("660x560")
        self.minsize(640, 540)
        self.resizable(True, True)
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
        self.var_autostart = tk.BooleanVar(value=False)
        self.var_launch = tk.BooleanVar(value=True)
        self._installing = False
        self._install_result: dict | None = None

        self.protocol("WM_DELETE_WINDOW", self._on_close)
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

        stage = tk.Frame(self, bg="#191919", padx=22, pady=18)
        stage.pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 16))

        tk.Label(
            stage,
            text="Thư mục cài đặt trên máy tính (khuyên dùng trực tiếp trên ổ C:):",
            font=("Segoe UI", 9, "bold"),
            fg="#D9D9D9",
            bg="#191919",
        ).pack(anchor=tk.W)

        dir_row = tk.Frame(stage, bg="#191919")
        dir_row.pack(fill=tk.X, pady=(6, 10))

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

        # @FIXED: Tcl/Tk chi chap nhan font size kieu so nguyen int (khong dung 8.5/9.5) - Khong duoc xoa logic nay
        tk.Label(
            stage,
            text="Dữ liệu cấu hình, khóa service_account.json & tệp xuất được lưu an toàn tại %LOCALAPPDATA%\\ThuyVanDaiNinh.",
            font=("Segoe UI", 9),
            fg="#42DE7A",
            bg="#191919",
            wraplength=580,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 12))

        opts = tk.Frame(stage, bg="#1F1F1F", padx=14, pady=10)
        opts.pack(fill=tk.X, pady=(0, 14))

        for text, var in (
            ("Tạo biểu tượng (Shortcut) ngoài màn hình Desktop", self.var_desktop),
            ("Tạo lối tắt trong Start Menu Windows", self.var_startmenu),
            ("Tự động khởi động cùng Windows (chạy ẩn dưới khay hệ thống)", self.var_autostart),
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
                anchor=tk.W,
            ).pack(anchor=tk.W, fill=tk.X, pady=3)

        self.lbl_status = tk.Label(
            stage,
            text="Sẵn sàng cài đặt. Nhấn 'Cài Đặt Ngay' để bắt đầu.",
            font=("Segoe UI", 9),
            fg="#989898",
            bg="#191919",
            wraplength=580,
            justify=tk.LEFT,
        )
        self.lbl_status.pack(anchor=tk.W, pady=(2, 6))

        self.progress = ttk.Progressbar(
            stage,
            style="IObit.Horizontal.TProgressbar",
            mode="determinate",
            maximum=100,
            value=0,
        )
        self.progress.pack(fill=tk.X, pady=(0, 16))

        btn_row = tk.Frame(stage, bg="#191919")
        btn_row.pack(fill=tk.X, side=tk.BOTTOM, pady=(4, 0))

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
            command=self._on_close,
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
            command=self._on_primary_click,
        )
        self.btn_install.pack(side=tk.RIGHT)

    def _on_close(self) -> None:
        if self._installing:
            return
        self.quit()
        self.destroy()

    def _choose_dir(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.var_dir.get() or "C:\\")
        if chosen:
            p = Path(chosen)
            if p.name.lower() != "thuyvandaininh":
                p = p / "ThuyVanDaiNinh"
            self.var_dir.set(str(p))

    def _set_progress(self, pct: int, msg: str) -> None:
        self.after(0, lambda: (self.progress.configure(value=pct), self.lbl_status.configure(text=msg, fg="#D9D9D9")))

    def _on_primary_click(self) -> None:
        if self._install_result is not None:
            if self.var_launch.get():
                try:
                    launch_clean_detached(
                        self._install_result["main_exe"],
                        self._install_result["install_dir"],
                    )
                except Exception as e:
                    messagebox.showerror("Không thể mở ứng dụng", str(e))
            self.quit()
            self.destroy()
            return
        self._start_install()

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
        self.btn_cancel.configure(state=tk.DISABLED)
        self.btn_browse.configure(state=tk.DISABLED)
        self.entry_dir.configure(state=tk.DISABLED)

        opts = {
            "install_dir": install_dir,
            "desktop": self.var_desktop.get(),
            "startmenu": self.var_startmenu.get(),
            "autostart": self.var_autostart.get(),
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

            def on_done():
                self._installing = False
                self._install_result = res
                sa_note = (
                    "Đã tự nạp service_account.json."
                    if res["copied_sa"]
                    else "Mở mục Cài đặt trong ứng dụng để nạp file khóa Service Account."
                )
                self.lbl_status.configure(
                    text=f"Cài đặt thành công vào {install_dir}! {sa_note}",
                    fg="#42DE7A",
                )
                self.btn_cancel.configure(state=tk.NORMAL, text="Đóng")
                btn_lbl = "Hoàn Tất & Mở Ứng Dụng" if self.var_launch.get() else "Hoàn Tất"
                self.btn_install.configure(state=tk.NORMAL, text=btn_lbl)

            self.after(0, on_done)
        except Exception as e:
            err_text = str(e)

            def on_err():
                self._installing = False
                self.btn_install.configure(state=tk.NORMAL, text="Thử Cài Lại")
                self.btn_cancel.configure(state=tk.NORMAL, text="Thoát")
                self.btn_browse.configure(state=tk.NORMAL)
                self.entry_dir.configure(state=tk.NORMAL)
                self.lbl_status.configure(text=f"Lỗi cài đặt: {err_text}", fg="#FF0054")
                messagebox.showerror("Lỗi cài đặt", f"Không thể hoàn tất cài đặt:\n\n{err_text}")

            self.after(0, on_err)


def run_silent_install(argv: list[str]) -> int:
    install_dir = Path(DEFAULT_INSTALL_DIR)
    launch = "--no-launch" not in argv
    autostart = "--autostart" in argv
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
            launch_clean_detached(res["main_exe"], install_dir)
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    if "--silent" in sys.argv:
        sys.exit(run_silent_install(sys.argv[1:]))
    app = SetupWizardApp()
    app.mainloop()
