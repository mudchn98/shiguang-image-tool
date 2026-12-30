# -*- coding: utf-8 -*-
"""拾光 UI 视觉方案（三套方向）

本模块只负责“视觉层”：把主题色、圆角、间距、字体、控件形态组织成一份完整 QSS，
并提供 apply_skin() 把方案套到现有 MainWindow 上。不碰任何功能逻辑。

三套方向：
  paper   纸间 — 暖纸白、直角细线、朱砂点缀，像画册内页
  mist    晨雾 — 冷调浅蓝、大圆角、留白充足，干净通透
  studio  夜航 — 近黑工作台、薄荷绿强调、紧凑高对比

每套都提供 light / dark 两套配色。
"""
import os
import re
import tempfile

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QFrame

SKINS = {
    "paper": {
        "label": "纸间 · Editorial",
        "desc": "暖纸白、细线分栏、近直角卡片、朱砂色点缀，像一本装帧克制的画册。",
        "side_width": 178,
        "radius": 5,
        "btn_radius": 4,
        "pad": "8px 16px",
        "side_pad": "9px 14px",
        "title_h": 44,
        "base_size": 13,
        "title_ls": 4,
        "light": {
            "bg": "#F6F2EA", "bg2": "#EFE9DD", "surface": "#FFFFFF",
            "surface2": "#FBF7F0", "border": "#E4DCCC", "border2": "#CFC4B0",
            "text": "#221F19", "text2": "#6E6657", "text3": "#9B9282",
            "accent": "#B4552F", "accent2": "#9C4525", "accent_soft": "rgba(180,85,47,0.10)",
            "primary": "#26231C", "primary_hover": "#3A352B", "primary_press": "#161410",
            "primary_text": "#FFFFFF", "sel": "#F3E9E2", "hover": "#F2ECE1",
            "scrollbar": "rgba(60,48,32,0.20)", "scrollbar_hover": "rgba(60,48,32,0.34)",
            "shadow": 7,
        },
        "dark": {
            "bg": "#17140F", "bg2": "#110F0B", "surface": "#1F1B15",
            "surface2": "#191510", "border": "#322C23", "border2": "#453C2E",
            "text": "#EEE7D9", "text2": "#A89E8B", "text3": "#7B7363",
            "accent": "#E2825D", "accent2": "#F09A77", "accent_soft": "rgba(226,130,93,0.14)",
            "primary": "#D9CBB4", "primary_hover": "#E6DAC6", "primary_press": "#C9B99E",
            "primary_text": "#1A1510", "sel": "#3A2A21", "hover": "#26211A",
            "scrollbar": "rgba(236,226,210,0.16)", "scrollbar_hover": "rgba(236,226,210,0.28)",
            "shadow": 10,
        },
    },
    "mist": {
        "label": "晨雾 · Soft",
        "desc": "冷调浅蓝背景、白色悬浮卡片、大圆角与药丸按钮，层次轻、留白足。",
        "side_width": 188,
        "radius": 16,
        "btn_radius": 18,
        "pad": "9px 20px",
        "side_pad": "11px 16px",
        "title_h": 48,
        "base_size": 13,
        "title_ls": 1,
        "light": {
            "bg": "#E9EFF8", "bg2": "#E2EAF6", "surface": "#FFFFFF",
            "surface2": "#F5F8FD", "border": "#DDE6F3", "border2": "#C6D4E8",
            "text": "#1B2432", "text2": "#5B6A7E", "text3": "#8B98AB",
            "accent": "#2F6FEB", "accent2": "#1F5ED8", "accent_soft": "rgba(47,111,235,0.10)",
            "primary": "#2F6FEB", "primary_hover": "#4A83F2", "primary_press": "#1F5ED8",
            "primary_text": "#FFFFFF", "sel": "#E8F0FF", "hover": "#F1F6FE",
            "scrollbar": "rgba(27,36,50,0.16)", "scrollbar_hover": "rgba(27,36,50,0.28)",
            "shadow": 6,
        },
        "dark": {
            "bg": "#11151D", "bg2": "#0D1117", "surface": "#1A202B",
            "surface2": "#151A23", "border": "#28323F", "border2": "#3A4858",
            "text": "#E9EFF9", "text2": "#9AA7BA", "text3": "#75849A",
            "accent": "#6FA6FF", "accent2": "#8DBAFF", "accent_soft": "rgba(111,166,255,0.14)",
            "primary": "#3E7BFA", "primary_hover": "#5A90FB", "primary_press": "#2C63D6",
            "primary_text": "#FFFFFF", "sel": "#1C2C46", "hover": "#202836",
            "scrollbar": "rgba(233,239,249,0.14)", "scrollbar_hover": "rgba(233,239,249,0.26)",
            "shadow": 10,
        },
    },
    "studio": {
        "label": "夜航 · Studio",
        "desc": "近黑工作台、薄荷绿强调、紧凑密度与细分隔线，偏专业修图工具气质。",
        "side_width": 158,
        "radius": 8,
        "btn_radius": 6,
        "pad": "6px 14px",
        "side_pad": "8px 13px",
        "title_h": 38,
        "base_size": 13,
        "title_ls": 2,
        "light": {
            "bg": "#F4F5F7", "bg2": "#ECEEF2", "surface": "#FFFFFF",
            "surface2": "#F7F8FA", "border": "#E1E4EA", "border2": "#C7CDD6",
            "text": "#12151A", "text2": "#5B6472", "text3": "#8C95A3",
            "accent": "#0E9F7E", "accent2": "#0B866A", "accent_soft": "rgba(14,159,126,0.10)",
            "primary": "#12151A", "primary_hover": "#242A33", "primary_press": "#05070A",
            "primary_text": "#FFFFFF", "sel": "#E6F5F0", "hover": "#F0F2F5",
            "scrollbar": "rgba(18,21,26,0.18)", "scrollbar_hover": "rgba(18,21,26,0.30)",
            "shadow": 6,
        },
        "dark": {
            "bg": "#0C0D10", "bg2": "#08090B", "surface": "#14161A",
            "surface2": "#0F1114", "border": "#23262C", "border2": "#343943",
            "text": "#F1F4F8", "text2": "#98A2AF", "text3": "#6D7784",
            "accent": "#4ADEA0", "accent2": "#6BE8B4", "accent_soft": "rgba(74,222,160,0.12)",
            "primary": "#4ADEA0", "primary_hover": "#6BE8B4", "primary_press": "#35C48A",
            "primary_text": "#07130E", "sel": "#173027", "hover": "#1B1E24",
            "scrollbar": "rgba(241,244,248,0.14)", "scrollbar_hover": "rgba(241,244,248,0.26)",
            "shadow": 8,
        },
    },
}

SKIN_ORDER = ["paper", "mist", "studio"]

# 当前采用的视觉方案（用户在对照截图中选定「晨雾 · Soft」）
DEFAULT_SKIN = "mist"


def _indicator_assets():
    """生成复选框对勾 / 单选框圆点的小图标（白色描边、透明底），供 QSS 引用。
    QSS 无法直接画对勾，这里在运行期画一张 32px PNG 落到临时目录再引用。"""
    d = os.path.join(tempfile.gettempdir(), "shiguang_ui_assets")
    os.makedirs(d, exist_ok=True)
    checked = os.path.join(d, "check.png")
    dot = os.path.join(d, "dot.png")
    if not (os.path.exists(checked) and os.path.exists(dot)):
        # 对勾
        pm = QPixmap(32, 32)
        pm.fill(Qt.transparent)
        pt = QPainter(pm)
        pt.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor("#FFFFFF"), 3.4)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        pt.setPen(pen)
        pt.drawPolyline(QPolygonF([QPointF(7, 17), QPointF(13.5, 23.5), QPointF(25, 8)]))
        pt.end()
        pm.save(checked, "PNG")
        # 圆点
        pm = QPixmap(32, 32)
        pm.fill(Qt.transparent)
        pt = QPainter(pm)
        pt.setRenderHint(QPainter.Antialiasing, True)
        pt.setPen(Qt.NoPen)
        pt.setBrush(QColor("#FFFFFF"))
        pt.drawEllipse(QPointF(16, 16), 5.0, 5.0)
        pt.end()
        pm.save(dot, "PNG")
    return checked.replace("\\", "/"), dot.replace("\\", "/")


def _extra_qss(skin_name, p):
    """各方案在通用 QSS 之上的形态差异。"""
    if skin_name == "paper":
        return f"""
#SideBtn:checked {{
    background: {p['surface']}; color: {p['accent']};
    border: 1px solid {p['border']};
    border-left: 3px solid {p['accent']};
    border-radius: 3px;
}}
#TopBtn {{ background: transparent; border: 1px solid {p['border2']}; }}
#TopBtn:hover {{ background: {p['hover']}; border-color: {p['accent']}; color: {p['accent']}; }}
#SectionLabel {{ letter-spacing: 1px; }}
#FileList::item:selected {{ background: {p['sel']}; color: {p['accent']}; }}
#Preview, #CanvasLabel {{ border: 1px solid {p['border2']}; }}
"""
    if skin_name == "mist":
        return f"""
#SideBtn:checked {{
    background: {p['accent_soft']}; color: {p['accent']}; border: none;
}}
/* 药丸按钮：Qt 在 border-radius 大于按钮高度一半时会退化成直角，
   所以半径 18px 必须配 ≥36px 的实际高度。
   min-height 是内容高度：9px 内边距 + 1px 边框 + 16px 内容 = 36px。 */
#TopBtn {{
    background: {p['surface']}; border: 1px solid {p['border']};
    border-radius: 18px; padding: 9px 20px; min-height: 16px;
}}
#TopBtn:hover {{ border-color: {p['accent']}; color: {p['accent']}; background: {p['surface']}; }}
/* 主按钮的竖直内边距原本是 8px，比次级按钮矮 2px，高度卡在 36px 以下就只剩直角，
   这里与 #TopBtn 对齐成 9px，并同样用 min-height 把高度撑到 36px。 */
#TopBtnPrimary {{ border-radius: 18px; padding: 9px 22px; min-height: 16px; }}
#CollapsibleBtn {{ border-radius: 14px; }}
#FileList::item:selected {{ background: {p['sel']}; color: {p['accent']}; }}
"""
    return f"""
#SideBtn:checked {{
    background: {p['accent_soft']}; color: {p['accent']};
    border: 1px solid transparent; border-left: 3px solid {p['accent']};
    border-radius: 6px;
}}
#TopBtn {{ padding: 6px 14px; }}
#TopBtnPrimary {{ padding: 6px 18px; }}
#TitleLabel {{ font-size: 13px; }}
#SectionLabel {{ font-size: 12px; color: {p['text2']}; }}
#FileList::item:selected {{ background: {p['sel']}; color: {p['accent']}; }}
"""


def stylesheet(skin_name, theme):
    s = SKINS[skin_name]
    p = s[theme]
    r = s["radius"]
    br = s["btn_radius"]
    pad = s["pad"]
    spad = s["side_pad"]
    th = s["title_h"]
    fs = s["base_size"]
    ls = s["title_ls"]
    sb = p["scrollbar"]
    sbh = p["scrollbar_hover"]
    chk_img, dot_img = _indicator_assets()

    qss = f"""
/* ============================================================
   拾光 · {s['label']}（{theme}）
   ============================================================ */
QWidget {{
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", sans-serif;
    font-size: {fs}px;
}}
QMainWindow, QStackedWidget {{ background: transparent; }}

/* ── 默认按钮：未被 #TopBtn 等命名的普通按钮也保持同一形态 ── */
QPushButton {{
    background: {p['surface']}; border: 1px solid {p['border']};
    border-radius: {br}px; padding: 7px 16px;
    color: {p['text']}; font-size: 13px; outline: none;
}}
QPushButton:hover {{ border-color: {p['accent']}; color: {p['accent']}; }}
QPushButton:pressed {{ background: {p['surface2']}; }}
QPushButton:disabled {{ color: {p['text3']}; border-color: {p['border']}; }}

/* ── 标题栏 ── */
#TitleBar {{ background: transparent; border: none; min-height: {th}px; max-height: {th}px; }}
#TitleLabel {{
    color: {p['text']}; font-size: 15px; font-weight: 600;
    padding-left: 18px; letter-spacing: {ls}px;
}}
#WinBtn, #WinBtnClose {{
    background: transparent; border: none; border-radius: 6px;
    color: {p['text2']}; font-size: 14px;
    min-width: 40px; max-width: 40px; min-height: 30px; max-height: 30px;
}}
#WinBtn:hover {{ background: {p['hover']}; color: {p['text']}; }}
#WinBtnClose:hover {{ background: #C4382F; color: #FFFFFF; }}

/* ── 侧边栏 ── */
#SideBar {{ background: {p['bg2']}; border-right: 1px solid {p['border']}; }}
#SideBtn {{
    text-align: left; padding: {spad}; border-radius: {max(3, r - 2)}px;
    background: transparent; color: {p['text2']};
    font-size: 14px; font-weight: 500; margin: 3px 10px;
    border: 1px solid transparent;
}}
#SideBtn:hover {{ background: {p['hover']}; color: {p['text']}; }}
#SideBtn:checked {{ color: {p['accent']}; font-weight: 600; }}

/* ── 卡片与面板 ── */
#GlassPanel, QGroupBox {{
    background: {p['surface']}; border: 1px solid {p['border']}; border-radius: {r}px;
}}
QGroupBox {{
    margin-top: 14px; padding: 14px; padding-top: 18px;
    font-weight: 600; color: {p['text']};
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {p['text2']}; }}

#CollapsibleBtn {{
    text-align: left; font-weight: 600; padding: 10px 12px;
    border: 1px solid {p['border']}; border-radius: {max(4, r - 2)}px;
    background: {p['surface']}; color: {p['text']}; font-size: 13px;
}}
#CollapsibleBtn:hover {{ background: {p['hover']}; border-color: {p['border2']}; }}
#CollapsibleContent {{ background: transparent; border: none; }}

/* ── 标签层级 ── */
QLabel {{ color: {p['text']}; }}
#SectionLabel {{ font-weight: 600; color: {p['text']}; font-size: 13px; }}
#SecondaryLabel {{ color: {p['text2']}; font-size: 13px; }}
#HintLabel {{ color: {p['text3']}; font-size: 12px; }}
#InfoLabel {{ color: {p['text2']}; }}
#TitleLabel {{ color: {p['text']}; }}

/* ── 按钮 ── */
#TopBtn {{
    background: {p['surface']}; border: 1px solid {p['border']};
    border-radius: {br}px; padding: {pad};
    color: {p['text']}; font-size: 13px; font-weight: 500;
}}
#TopBtn:hover {{ background: {p['hover']}; border-color: {p['border2']}; }}
#TopBtn:pressed {{ background: {p['surface2']}; }}
#TopBtnPrimary {{
    background: {p['primary']}; border: 1px solid transparent;
    border-radius: {br}px; padding: 8px 22px;
    color: {p['primary_text']}; font-weight: 600; font-size: 13px;
}}
#TopBtnPrimary:hover {{ background: {p['primary_hover']}; }}
#TopBtnPrimary:pressed {{ background: {p['primary_press']}; }}
#TopBtnPrimary:disabled {{ background: {p['border']}; color: {p['text3']}; }}
#ColorBtn {{ border-radius: {max(4, r - 2)}px; border: 1px solid {p['border2']}; }}

/* ── 列表 ── */
#FileList {{
    background: {p['surface']}; border: 1px solid {p['border']};
    border-radius: {r}px; padding: 6px; outline: none;
}}
#FileList::item {{
    padding: 9px 12px; border-radius: {max(3, r - 3)}px;
    color: {p['text']}; font-size: 13px; border: none; outline: none; margin: 2px 4px;
}}
#FileList::item:hover {{ background: {p['hover']}; }}
#FileList::item:selected {{ background: {p['sel']}; color: {p['accent']}; }}

/* ── 预览与画布 ── */
#Preview {{
    background: {p['surface2']}; border: 1px solid {p['border']};
    border-radius: {r}px; color: {p['text3']}; font-size: 14px;
}}
#CanvasLabel {{
    background: {p['surface2']}; border: 1px solid {p['border']};
    border-radius: {r}px;
}}

/* ── 输入类控件 ── */
QLineEdit, QSpinBox, QComboBox {{
    background: {p['surface2']}; border: 1px solid {p['border']};
    border-radius: {max(4, r - 2)}px; padding: 6px 10px;
    color: {p['text']}; font-size: 13px;
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {p['accent']}; }}
/* QSpinBox / 可编辑 QComboBox 内部还有一层 QLineEdit，去掉它的内边距与边框，
   否则两层 padding 叠加会把数值挤没 */
QSpinBox QLineEdit, QComboBox QLineEdit {{
    background: transparent; border: none; padding: 0; margin: 0;
}}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{
    background: {p['surface']}; border: 1px solid {p['border']};
    border-radius: {max(4, r - 2)}px; padding: 4px;
    color: {p['text']}; selection-background-color: {p['sel']}; selection-color: {p['accent']};
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; height: 0; border: none; }}

QCheckBox, QRadioButton {{ color: {p['text']}; font-size: 13px; spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; }}
QCheckBox::indicator:unchecked {{ border: 2px solid {p['border2']}; border-radius: 4px; background: transparent; }}
QCheckBox::indicator:checked {{
    border: 2px solid {p['accent']}; border-radius: 4px;
    background: {p['accent']}; image: url({chk_img});
}}
QRadioButton::indicator:unchecked {{ border: 2px solid {p['border2']}; border-radius: 9px; background: transparent; }}
QRadioButton::indicator:checked {{
    border: 2px solid {p['accent']}; border-radius: 9px;
    background: {p['accent']}; image: url({dot_img});
}}

/* ── 滑块 ── */
QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {p['border']}; }}
QSlider::sub-page:horizontal {{ background: {p['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    width: 14px; height: 14px; margin: -5px 0; border-radius: 7px;
    background: {p['surface']}; border: 2px solid {p['accent']};
}}

/* ── 进度条 ── */
QProgressBar {{
    border: 1px solid {p['border']}; border-radius: {max(4, r - 4)}px;
    text-align: center; background: {p['surface2']}; color: {p['text2']}; height: 18px;
}}
QProgressBar::chunk {{ background: {p['accent']}; border-radius: {max(3, r - 5)}px; }}

/* ── 日志 / 文本域 ── */
#LogText, QTextEdit {{
    background: {p['surface2']}; border: 1px solid {p['border']};
    border-radius: {max(4, r - 2)}px; color: {p['text2']};
    font-family: "Cascadia Code", "Consolas", monospace; font-size: 12px;
}}

/* ── 滚动条 ── */
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ border: none; background: transparent; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {sb}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {sbh}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ border: none; background: transparent; height: 8px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {sb}; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: {sbh}; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

/* ── 菜单 / 提示 / 弹窗 ── */
QMenu {{
    background: {p['surface']}; border: 1px solid {p['border']};
    border-radius: {r}px; padding: 6px;
}}
QMenu::item {{ padding: 8px 22px; border-radius: {max(3, r - 3)}px; color: {p['text']}; font-size: 13px; }}
QMenu::item:selected {{ background: {p['sel']}; color: {p['accent']}; }}
QToolTip {{
    background: {p['surface']}; border: 1px solid {p['border']};
    border-radius: 4px; padding: 4px 8px; color: {p['text']}; font-size: 12px;
}}
/* ── 弹窗（关于 / 更新 / 各类确认框） ── */
QDialog {{ background: {p['surface']}; }}
QDialog QLabel {{ color: {p['text']}; }}
QMessageBox {{
    background: {p['surface']}; border: 1px solid {p['border']};
}}
QMessageBox QLabel {{ color: {p['text']}; font-size: 13px; }}
QMessageBox QPushButton, QDialog QPushButton {{
    background: {p['surface2']}; border: 1px solid {p['border']};
    border-radius: 14px; padding: 7px 20px;
    color: {p['text']}; font-size: 13px; min-width: 66px;
}}
QMessageBox QPushButton:hover, QDialog QPushButton:hover {{
    border-color: {p['accent']}; color: {p['accent']};
}}
QMessageBox QPushButton:default, QDialog QPushButton:default {{
    background: {p['primary']}; color: {p['primary_text']}; border-color: transparent;
}}

/* ── 状态栏 ── */
QStatusBar {{
    background: {p['bg2']}; color: {p['text2']};
    font-size: 12px; border: none; padding: 4px 14px;
}}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ color: {p['text2']}; margin: 0 8px; }}
"""
    return qss + _extra_qss(skin_name, p)


def apply_skin(app, win, skin_name, theme):
    """把指定方案套到窗口上（仅视觉）。"""
    s = SKINS[skin_name]
    p = s[theme]

    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(stylesheet(skin_name, theme))
    app._current_theme = theme
    if hasattr(win, "_current_theme"):
        win._current_theme = theme

    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(p["bg"]))
    pal.setColor(QPalette.WindowText, QColor(p["text"]))
    pal.setColor(QPalette.Base, QColor(p["surface"]))
    pal.setColor(QPalette.AlternateBase, QColor(p["surface2"]))
    pal.setColor(QPalette.Text, QColor(p["text"]))
    pal.setColor(QPalette.Button, QColor(p["surface"]))
    pal.setColor(QPalette.ButtonText, QColor(p["text"]))
    pal.setColor(QPalette.Highlight, QColor(p["accent"]))
    pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    app.setPalette(pal)

    bg = getattr(win, "_bg", None)
    if bg is not None:
        bg.set_theme(theme)
        bg.set_flat(p["bg"])
        bg.update()
    central = win.centralWidget()
    if central is not None and hasattr(central, "set_theme"):
        central.set_theme(theme)

    side = win.findChild(QFrame, "SideBar")
    if side is not None:
        side.setFixedWidth(s["side_width"])

    # 主题按钮的 ☾ 在中文字体里缺字形，指定符号字体保证形态正常
    theme_btn = getattr(win, "_theme_btn", None)
    if theme_btn is not None:
        f = theme_btn.font()
        f.setFamily("Segoe UI Symbol")
        theme_btn.setFont(f)
