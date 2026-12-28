# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-dir 打包配置（Windows）

用法：
    pyinstaller --clean --noconfirm 拾光.spec

产物：
    dist/拾光5.2/拾光5.2.exe + _internal/

说明：
    - models/ 不入库，也不打进 exe；构建前把 ONNX 模型放到 models/ 下，
      由 build.ps1 复制到 _internal/models/。
    - onnxruntime / PySide6 的插件由 PyInstaller hook 自动收集。
"""
import os
import sys

APP_NAME = "拾光5.2"
APP_VERSION = "5.2.0.0"

block_cipher = None
here = os.path.abspath(globals().get("SPECPATH") or os.path.dirname(os.path.abspath(__file__)))

datas = [
    (os.path.join(here, "icon.ico"), "."),
    (os.path.join(here, "LICENSE"), "."),
    (os.path.join(here, "README.md"), "."),
    (os.path.join(here, "WHATSNEW.md"), "."),
]

hiddenimports = [
    "PySide6.QtSvg",
    "PySide6.QtPrintSupport",
    "PySide6.QtNetwork",
    "PIL._tkinter_finder",
]

a = Analysis(
    [os.path.join(here, "main_qt.py")],
    pathex=[here],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "unittest", "pydoc_data", "pytest",
        "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtWebEngineCore",
        "PySide6.Qt3DCore", "PySide6.QtMultimedia",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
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
    icon=os.path.join(here, "icon.ico"),
    version=os.path.join(here, "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)
