# -*- mode: python ; coding: utf-8 -*-
"""拾光 5.4 PyInstaller one-dir 打包配置（Windows）

用法：
    pyinstaller --clean --noconfirm 拾光5.4.spec

版本号唯一来源：main_qt.py 的 APP_VERSION（本文件不写死版本）。
运行期模块：main_qt.py 依赖同目录 ui_skins.py，已加入 pathex 与 hiddenimports。
模型分发范围：只随包 birefnet + u2net；RMBG-1.4 按许可不随包分发，
即使源码 models/ 下存在 rmbg 也会被过滤掉（程序保留本地加载分支）。
"""
import os
import re
import shutil

APP_NAME = "拾光5.4"
here = os.path.abspath(globals().get("SPECPATH") or os.path.dirname(os.path.abspath(__file__)))

# ── 版本号：从 main_qt.py 解析，避免与程序漂移 ──
_main_py = os.path.join(here, "main_qt.py")
with open(_main_py, encoding="utf-8") as f:
    _src = f.read()
_m = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', _src, re.M)
if not _m:
    raise SystemExit("未能从 main_qt.py 解析 APP_VERSION")
APP_VERSION = _m.group(1)
_parts = (APP_VERSION.split(".") + ["0", "0", "0", "0"])[:4]
APP_VERSION_QUAD = ".".join(p if p.isdigit() else "0" for p in _parts)
print(f"[spec] APP_VERSION={APP_VERSION} VersionInfo={APP_VERSION_QUAD}")

# ── 版本资源：模板替换，避免 version_info.txt 里再写一份版本号 ──
_vi_tpl = os.path.join(here, "version_info.txt")
_vi_out = os.path.join(here, "build", "version_info.txt")
os.makedirs(os.path.dirname(_vi_out), exist_ok=True)
with open(_vi_tpl, encoding="utf-8") as f:
    _vi = f.read()
_vi = (_vi.replace("@APP_VERSION_QUAD_COMMA@", APP_VERSION_QUAD.replace(".", ", "))
          .replace("@APP_VERSION_QUAD@", APP_VERSION_QUAD)
          .replace("@APP_VERSION@", APP_VERSION))
with open(_vi_out, "w", encoding="utf-8") as f:
    f.write(_vi)

datas = [
    (os.path.join(here, "icon.ico"), "."),
    (os.path.join(here, "LICENSE"), "."),
    (os.path.join(here, "README.md"), "."),
    (os.path.join(here, "WHATSNEW.md"), "."),
    (os.path.join(here, "THIRD-PARTY-NOTICES.md"), "."),
]

# ── 模型：只打包 birefnet 与 u2net（RMBG-1.4 不随包分发）──
MODEL_KEYS = ("birefnet", "u2net")
_src_models = os.path.join(here, "models")
if os.path.isdir(_src_models):
    _stage = os.path.join(here, "build", "models_stage")
    if os.path.isdir(_stage):
        shutil.rmtree(_stage)
    os.makedirs(_stage, exist_ok=True)
    _picked = []
    for _name in MODEL_KEYS:
        _src = os.path.join(_src_models, _name)
        if os.path.isdir(_src):
            shutil.copytree(_src, os.path.join(_stage, _name))
            _picked.append(_name)
    if os.path.isdir(os.path.join(_src_models, "rmbg")):
        print("[spec] 检测到 models/rmbg：按许可不随包分发，已跳过")
    if _picked:
        datas.append((_stage, "models"))
        print("[spec] 随包模型：" + "、".join(_picked))
    else:
        print("[spec] models/ 下没有 birefnet 或 u2net，本次载荷不含 AI 模型")
else:
    print("[spec] 未找到 models/，本次载荷不含 AI 模型")

block_cipher = None

hiddenimports = [
    "ui_skins",
    "PySide6.QtSvg",
    "PySide6.QtPrintSupport",
    "PySide6.QtNetwork",
    "PIL._tkinter_finder",
]

a = Analysis(
    [_main_py],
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
    version=_vi_out,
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
