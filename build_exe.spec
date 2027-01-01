# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec cho ung dung chinh: ThuyVanDaiNinh (onedir).
Da loai bo hoan toan pandas, numpy, tkinter de giam >500 tep .pyd/.dll,
tang toc khoi dong, giam dung luong ~70% va giam toi da canh bao nham tu Antivirus.
"""

import os
import re
from PyInstaller.utils.hooks import collect_all

block_cipher = None
base_dir = os.path.dirname(os.path.abspath(SPEC))

# Doc APP_VERSION tu version.py de gan PE Version Info cho ThuyVanDaiNinh.exe
ver_str = "2.3.0"
try:
    with open(os.path.join(base_dir, "version.py"), "r", encoding="utf-8") as vf:
        m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', vf.read())
        if m:
            ver_str = m.group(1)
except Exception:
    pass

v_nums = [int(x) for x in re.findall(r"\d+", ver_str)]
while len(v_nums) < 4:
    v_nums.append(0)
v_tuple = tuple(v_nums[:4])
v_dot = ".".join(str(x) for x in v_tuple)

ver_info_path = os.path.join(base_dir, "build", "version_app.txt")
os.makedirs(os.path.dirname(ver_info_path), exist_ok=True)
with open(ver_info_path, "w", encoding="utf-8") as f:
    f.write(
        f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={v_tuple},
    prodvers={v_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [
          StringStruct('CompanyName', 'Thuy Dien Dai Ninh - EVN Sync'),
          StringStruct('FileDescription', 'He thong giam sat va dong bo Thuy van Ho Dai Ninh'),
          StringStruct('FileVersion', '{v_dot}'),
          StringStruct('InternalName', 'ThuyVanDaiNinh'),
          StringStruct('LegalCopyright', 'Copyright (c) 2026 Thuy Dien Dai Ninh'),
          StringStruct('OriginalFilename', 'ThuyVanDaiNinh.exe'),
          StringStruct('ProductName', 'Thuy Van Dai Ninh'),
          StringStruct('ProductVersion', '{v_dot}')
        ]
      )
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    )

wv_datas, wv_binaries, wv_hidden = collect_all("webview")
pn_datas, pn_binaries, pn_hidden = collect_all("pythonnet")
cl_datas, cl_binaries, cl_hidden = collect_all("clr_loader")

datas = [
    (os.path.join(base_dir, "ui"), "ui"),
    (os.path.join(base_dir, "app_icon.ico"), "."),
    (os.path.join(base_dir, "app_logo.png"), "."),
    (os.path.join(base_dir, "config.json"), "."),
] + wv_datas + pn_datas + cl_datas

binaries = wv_binaries + pn_binaries + cl_binaries

hiddenimports = list(
    dict.fromkeys(
        wv_hidden
        + pn_hidden
        + cl_hidden
        + [
            "pystray",
            "pystray._win32",
            "PIL",
            "PIL.Image",
            "PIL.ImageDraw",
            "google.oauth2",
            "google.oauth2.service_account",
            "google.auth",
            "google.auth.transport.requests",
            "gspread",
            "openpyxl",
            "openpyxl.styles",
            "bottle",
            "app_paths",
            "version",
            "updater",
            "single_instance",
            "backup_sources",
            "crawler",
            "gsheet_sync",
            "google_auth_manager",
            "windows_autostart",
            "tray_manager",
        ]
    )
)

a = Analysis(
    [os.path.join(base_dir, "gui.py")],
    pathex=[base_dir],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pandas",
        "numpy",
        "scipy",
        "matplotlib",
        "pytz",
        "tzdata",
        "tkinter",
        "_tkinter",
        "pytest",
        "IPython",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ThuyVanDaiNinh",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(base_dir, "app_icon.ico"),
    version=ver_info_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ThuyVanDaiNinh",
)
