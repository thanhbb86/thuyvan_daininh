# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec cho ung dung chinh: ThuyVanDaiNinh (onedir).
Dong goi day du pywebview (Edge WebView2 + pythonnet), giao dien IObit UI Kit (ui/),
icon/logo va config.json mac dinh.
TUYET DOI KHONG nhung service_account.json / credentials.json / token.json vao ban phan phoi.
"""

import os
from PyInstaller.utils.hooks import collect_all

block_cipher = None
base_dir = os.path.dirname(os.path.abspath(SPEC))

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
            "pandas",
            "openpyxl",
            "openpyxl.styles",
            "bottle",
            "app_paths",
            "version",
            "updater",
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
    excludes=["matplotlib", "scipy", "numpy.tests", "pytest", "IPython"],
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
