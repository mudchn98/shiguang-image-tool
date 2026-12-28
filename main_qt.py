# -*- coding: utf-8 -*-
"""拾光 —— 纯本地图片查看与编辑工具（单文件 PySide6 实现）"""
import sys, os, io, math, json, re, shutil, hashlib, logging
from datetime import datetime
from logging.handlers import RotatingFileHandler
from string import Template

APP_VERSION = "5.2"
APP_NAME = "拾光"
APP_ORG = "Shiguang"


def _data_dir():
    """exe 所在目录（打包后）/ 源码目录（开发时），用于定位随包资源"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _app_data_dir():
    """用户可写的运行期数据目录（不污染用户主目录，也不依赖 exe 目录权限）"""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_NAME)
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        d = os.path.join(os.path.expanduser("~"), ".shiguang")
        os.makedirs(d, exist_ok=True)
    return d


DATA_DIR = _app_data_dir()
LOG_DIR = os.path.join(DATA_DIR, "logs")
CACHE_DIR = os.path.join(DATA_DIR, "cache")
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "shiguang.log")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[RotatingFileHandler(LOG_FILE, maxBytes=2 * 1024 * 1024,
                                  backupCount=3, encoding="utf-8")]
)
log = logging.getLogger("拾光")

# 更新说明：版本号只维护 APP_VERSION 与这里，弹窗/文档由同一份数据渲染
CHANGELOG = {
    "5.2": [
        "新增「证件照一键换背景」：白 / 标准蓝 / 红底互转，也可取自定义颜色",
        "AI 分割模型升级为 BiRefNet-Portrait，人物发丝与身体边缘更干净",
        "修复证件照换底后边缘残留原底色毛边的问题",
        "加深状态栏提示文字，深色主题下更易辨认",
        "主题切换精简为深 / 浅双主题，移除多余皮肤",
    ],
}


def _state_path():
    return os.path.join(DATA_DIR, "state.json")


def _load_state():
    try:
        with open(_state_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(data):
    """原子写入用户状态；失败只记日志，不阻断、不重复弹窗"""
    try:
        path = _state_path()
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except OSError:
        log.warning("状态写入失败", exc_info=True)
        return False
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QListWidget, QListWidgetItem, QListView,
    QFileDialog, QFrame, QStatusBar, QSizePolicy, QStackedWidget,
    QMenu, QMessageBox, QInputDialog, QSlider, QSpinBox, QGridLayout,
    QScrollArea, QButtonGroup, QRadioButton, QCheckBox, QLineEdit,
    QProgressBar, QGroupBox, QDialog, QDialogButtonBox, QComboBox,
    QAbstractSpinBox, QSplitter, QColorDialog, QGraphicsDropShadowEffect,
    QGraphicsBlurEffect, QToolButton, QAbstractItemView, QTextEdit
)
from PySide6.QtCore import (
    Qt, QSize, QPoint, QRect, QPointF, QRectF, QEasingCurve, QPropertyAnimation,
    QTimer, QThread, QObject, Signal, Slot, QRunnable, QThreadPool, QSettings,
    QEvent, QByteArray
)
from PySide6.QtGui import (
    QIcon, QPixmap, QAction, QImage, QPainter, QPen, QColor, QBrush,
    QLinearGradient, QRadialGradient, QPalette, QPainterPath, QPolygonF, QFont,
    QImageReader, QMovie, QKeySequence, QShortcut, QRegion, QDesktopServices,
    QFontDatabase
)
from PySide6.QtCore import QUrl
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps, ImageFont
import PIL
from PySide6 import __version__ as PYSIDE_VERSION

PIL_VERSION = PIL.__version__

try:  # 打印支持（PySide6 Essentials 自带）
    from PySide6.QtPrintSupport import QPrinter, QPrintDialog
except Exception:  # pragma: no cover
    QPrinter = QPrintDialog = None

try:  # SVG 图标渲染
    from PySide6.QtSvg import QSvgRenderer
except Exception:  # pragma: no cover
    QSvgRenderer = None

def _app_icon_path():
    """在 exe 目录、_MEIPASS、源码目录里依次查找 icon.ico，避免换目录启动时图标丢失"""
    cands = []
    if getattr(sys, "_MEIPASS", None):
        cands.append(sys._MEIPASS)
    try:
        cands.append(os.path.dirname(os.path.abspath(sys.executable)))
    except Exception:
        pass
    cands.append(os.path.dirname(os.path.abspath(__file__)))
    for d in cands:
        p = os.path.join(d, "icon.ico")
        if os.path.exists(p):
            return p
    return "icon.ico"


# ═══════════════════════════════════════════════════════════
# 玻璃背景组件 — 绘制大椭圆渐变光晕
# ═══════════════════════════════════════════════════════════
class GlassBackground(QWidget):
    """背景 + 多层径向渐变光晕（大椭圆）+ 圆角，支持深色/浅色主题"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAutoFillBackground(False)
        self._theme = "dark"
        self._flat_color = None   # 实验皮肤：纯色背景（关闭光晕），None=沿用玻璃渐变
        self._orbs_dark = [
            {"x": 0.15, "y": 0.20, "rx": 380, "ry": 280, "color": QColor(111, 111, 255, 50)},
            {"x": 0.85, "y": 0.75, "rx": 320, "ry": 240, "color": QColor(39, 210, 191, 35)},
            {"x": 0.50, "y": 0.50, "rx": 500, "ry": 350, "color": QColor(75, 63, 227, 25)},
            {"x": 0.75, "y": 0.15, "rx": 250, "ry": 200, "color": QColor(138, 43, 226, 30)},
        ]
        self._orbs_light = [
            {"x": 0.15, "y": 0.20, "rx": 380, "ry": 280, "color": QColor(111, 111, 255, 28)},
            {"x": 0.85, "y": 0.75, "rx": 320, "ry": 240, "color": QColor(39, 210, 191, 22)},
            {"x": 0.50, "y": 0.50, "rx": 500, "ry": 350, "color": QColor(75, 63, 227, 15)},
            {"x": 0.75, "y": 0.15, "rx": 250, "ry": 200, "color": QColor(138, 43, 226, 18)},
        ]

    def set_theme(self, theme):
        self._theme = theme
        self._flat_color = None
        self.update()

    def set_flat(self, color_hex):
        """实验皮肤：纯色平涂背景，关闭玻璃光晕；传 None 恢复玻璃"""
        self._flat_color = color_hex
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w = self.width()
        h = self.height()
        r = 12.0

        # 纯色平涂（实验皮肤）：直接填充后只描圆角边框，不画光晕
        if self._flat_color:
            painter.fillRect(self.rect(), QColor(self._flat_color))
            clip_path = QPainterPath()
            clip_path.addRoundedRect(QRectF(0, 0, w, h), r, r)
            painter.setClipPath(clip_path)
            painter.setPen(QPen(QColor(0, 0, 0, 18), 1))
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(clip_path)
            painter.end()
            return

        if self._theme == "dark":
            base_grad = QLinearGradient(0, 0, 0, h)
            base_grad.setColorAt(0, QColor("#08081a"))
            base_grad.setColorAt(0.5, QColor("#0c0c24"))
            base_grad.setColorAt(1, QColor("#0a0a1e"))
            painter.fillRect(self.rect(), base_grad)
            orbs = self._orbs_dark
            border_color = QColor(255, 255, 255, 20)
        else:
            base_grad = QLinearGradient(0, 0, 0, h)
            base_grad.setColorAt(0, QColor("#f4f5fa"))
            base_grad.setColorAt(0.5, QColor("#eceef5"))
            base_grad.setColorAt(1, QColor("#f0f1f6"))
            painter.fillRect(self.rect(), base_grad)
            orbs = self._orbs_light
            border_color = QColor(0, 0, 0, 30)

        clip_path = QPainterPath()
        clip_path.addRoundedRect(QRectF(0, 0, w, h), r, r)
        painter.setClipPath(clip_path)

        painter.setPen(Qt.NoPen)
        for orb in orbs:
            cx = int(w * orb["x"])
            cy = int(h * orb["y"])
            rx = orb["rx"]
            ry = orb["ry"]
            color = orb["color"]

            for i in range(6):
                scale = 1.0 - i * 0.12
                alpha = int(color.alpha() * (0.15 + i * 0.15))
                if alpha > 255:
                    alpha = 255
                grad = QRadialGradient(QPointF(cx, cy), max(rx, ry) * scale)
                grad.setColorAt(0, QColor(color.red(), color.green(), color.blue(), alpha))
                grad.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 0))
                painter.setBrush(QBrush(grad))
                painter.drawEllipse(QPointF(cx, cy), rx * scale, ry * scale)

        painter.setPen(QPen(border_color, 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(clip_path)

        painter.end()


# ═══════════════════════════════════════════════════════════
# 玻璃面板 — 带模糊背景和阴影的 Frame
# ═══════════════════════════════════════════════════════════
class GlassPanel(QFrame):
    """半透明玻璃面板，带内边框光晕"""
    def __init__(self, parent=None, blur_radius=0, opacity=0.06):
        super().__init__(parent)
        self._blur_radius = blur_radius
        self._opacity = opacity
        self.setObjectName("GlassPanel")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        w = self.width()
        h = self.height()
        radius = 12.0

        # 玻璃面 — 半透明白色
        glass_color = QColor(255, 255, 255, int(self._opacity * 255))
        path = QPainterPath()
        path.addRoundedRect(QRectF(1, 1, w - 2, h - 2), radius, radius)
        painter.fillPath(path, glass_color)

        # 内边框高光（顶部更亮）
        border_grad = QLinearGradient(0, 0, 0, h)
        border_grad.setColorAt(0, QColor(255, 255, 255, 40))
        border_grad.setColorAt(0.5, QColor(255, 255, 255, 15))
        border_grad.setColorAt(1, QColor(255, 255, 255, 5))
        painter.setPen(QPen(QBrush(border_grad), 1))
        painter.drawPath(path)

        painter.end()


# ═══════════════════════════════════════════════════════════
# 动画按钮 — hover 时平滑过渡
# ═══════════════════════════════════════════════════════════
class AnimatedButton(QPushButton):
    """hover 时图形效果平滑过渡"""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._shadow = QGraphicsDropShadowEffect()
        self._shadow.setBlurRadius(0)
        self._shadow.setColor(QColor(111, 111, 255, 0))
        self._shadow.setOffset(0, 2)
        self.setGraphicsEffect(self._shadow)
        self._anim = None
        self.setCursor(Qt.PointingHandCursor)

    def enterEvent(self, event):
        super().enterEvent(event)
        self._animate_shadow(12, QColor(111, 111, 255, 60))

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._animate_shadow(0, QColor(111, 111, 255, 0))

    def _animate_shadow(self, target_blur, target_color):
        if self._anim:
            self._anim.stop()
        self._anim = QPropertyAnimation(self._shadow, b"blurRadius")
        self._anim.setDuration(200)
        self._anim.setStartValue(self._shadow.blurRadius())
        self._anim.setEndValue(target_blur)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._shadow.setColor(target_color)
        self._anim.start()


# ═══════════════════════════════════════════════════════════
# 主题颜色常量 — 内联样式使用这些值
# ═══════════════════════════════════════════════════════════
THEME_COLORS = {
    "dark": {
        "text_primary": "rgba(255,255,255,0.9)",
        "text_secondary": "rgba(255,255,255,0.55)",
        "text_hint": "rgba(255,255,255,0.35)",
        "glass_bg": "rgba(255,255,255,0.03)",
        "glass_border": "rgba(255,255,255,0.06)",
        "glass_btn": "rgba(255,255,255,0.04)",
        "glass_btn_border": "rgba(255,255,255,0.06)",
        "menu_bg": "rgba(20,20,40,0.85)",
        "log_bg": "rgba(255,255,255,0.03)",
        "log_border": "rgba(255,255,255,0.08)",
        "accent": "#8B8BFF",
    },
    "light": {
        "text_primary": "rgba(0,0,0,0.8)",
        "text_secondary": "rgba(0,0,0,0.5)",
        "text_hint": "rgba(0,0,0,0.3)",
        "glass_bg": "rgba(255,255,255,0.5)",
        "glass_border": "rgba(0,0,0,0.06)",
        "glass_btn": "rgba(255,255,255,0.6)",
        "glass_btn_border": "rgba(0,0,0,0.06)",
        "menu_bg": "rgba(255,255,255,0.92)",
        "log_bg": "rgba(255,255,255,0.5)",
        "log_border": "rgba(0,0,0,0.06)",
        "accent": "#5B5BFF",
    },
}

def tc(key):
    """获取当前主题颜色值"""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    theme = getattr(app, "_current_theme", "dark") if app else "dark"
    return THEME_COLORS.get(theme, THEME_COLORS["dark"]).get(key, "")


# ═══════════════════════════════════════════════════════════
# 实验皮肤注册表（临时对比用，非正式改版）
# base: glass-dark / glass-light 走既有玻璃QSS；其余用 override 覆盖
# ═══════════════════════════════════════════════════════════
SKINS = {
    "glass-dark": {"label": "玻璃 · 深（当前）", "base": "dark"},
    "glass-light": {"label": "玻璃 · 浅", "base": "light"},
    "apple": {
        "label": "Apple HIG", "base": "light",
        "bg": "#F5F5F7", "surface": "#FFFFFF", "sidebar": "#F5F5F7",
        "text": "#1D1D1F", "sub": "#515154", "accent": "#0071E3",
        "accent_soft": "rgba(0,113,227,0.10)", "border": "rgba(0,0,0,0.09)",
        "secondary_bg": "#FFFFFF", "card_r": "12px", "btn_r": "9px",
        "primary_hover": "#0077ED", "primary_press": "#0066CC",
    },
    "material": {
        "label": "Material 3", "base": "light",
        "bg": "#F3EDF7", "surface": "#FFFFFF", "sidebar": "#F3EDF7",
        "text": "#1C1B1F", "sub": "#38363A", "accent": "#6750A4",
        "accent_soft": "rgba(103,80,164,0.14)", "border": "rgba(103,80,164,0.22)",
        "secondary_bg": "#EADDFF", "card_r": "16px", "btn_r": "20px",
        "primary_hover": "#7966B8", "primary_press": "#5A4699",
    },
    "fluent": {
        "label": "Windows Fluent", "base": "light",
        "bg": "#FAFAFA", "surface": "#FFFFFF", "sidebar": "#FFFFFF",
        "text": "#1B1B1B", "sub": "#4D4D4D", "accent": "#0078D4",
        "accent_soft": "rgba(0,120,212,0.12)", "border": "#E5E5E5",
        "secondary_bg": "#F2F2F2", "card_r": "6px", "btn_r": "6px",
        "primary_hover": "#106EBE", "primary_press": "#005A9E",
    },
}


def build_skin_override(skin):
    """实验皮肤：在 light 基础QSS之上追加覆盖样式。glass 皮肤返回空串。"""
    s = SKINS.get(skin)
    if not s or skin.startswith("glass"):
        return ""
    p = s
    r, br = p["card_r"], p["btn_r"]
    return f"""
QMainWindow {{ background: {p['bg']}; }}
QStackedWidget, QScrollArea > QWidget > QWidget {{ background: transparent; }}

/* 侧边栏 */
#SideBar {{ background: {p['sidebar']}; border-right: 1px solid {p['border']}; }}
#SideBtn {{
    text-align: left; padding: 9px 14px; border-radius: {br};
    background: transparent; color: {p['text']}; font-size: 14px; font-weight: 500;
    margin: 2px 10px; border: 1px solid transparent;
}}
#SideBtn:hover {{ background: rgba(128,128,128,0.08); color: {p['text']}; }}
#SideBtn:checked {{
    background: {p['accent_soft']}; color: {p['accent']}; font-weight: 600;
    border: 1px solid transparent;
}}

/* 按钮 */
#TopBtn {{
    background: {p['secondary_bg']}; border: 1px solid {p['border']};
    border-radius: {br}; padding: 8px 18px; color: {p['text']};
    font-size: 13px; font-weight: 500;
}}
#TopBtn:hover {{ background: {p['accent_soft']}; }}
#TopBtn:pressed {{ background: {p['accent_soft']}; }}
#TopBtnPrimary {{
    background-color: {p['accent']}; border: 1px solid transparent;
    border-radius: {br}; padding: 8px 22px; color: #FFFFFF;
    font-weight: 600; font-size: 13px;
}}
#TopBtnPrimary:hover {{ background-color: {p['primary_hover']}; }}
#TopBtnPrimary:pressed {{ background-color: {p['primary_press']}; }}

/* 面板 / 卡片 / 预览 / 分组 */
#GlassPanel, #FileList, #Preview, QGroupBox {{
    background: {p['surface']}; border: 1px solid {p['border']}; border-radius: {r};
}}
#FileList {{ padding: 8px; }}
#FileList::item {{
    padding: 9px 12px; border-radius: {br}; color: {p['text']};
    font-size: 14px; border: none; margin: 2px 4px;
}}
#FileList::item:selected {{ background: {p['accent_soft']}; color: {p['accent']}; }}
#FileList::item:hover {{ background: rgba(128,128,128,0.06); }}
#Preview {{ color: {p['sub']}; }}
#CollapsibleBtn {{
    text-align: left; font-weight: 600; padding: 10px 12px;
    border: 1px solid {p['border']}; border-radius: {r};
    background: {p['surface']}; color: {p['text']}; font-size: 13px;
}}
QGroupBox {{ margin-top: 16px; padding: 14px; font-weight: 600; color: {p['text']}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {p['sub']}; }}

/* 文字 */
QLabel {{ color: {p['text']}; }}
#InfoLabel {{ color: {p['sub']}; }}
#SecondaryLabel {{ color: {p['sub']}; font-size: 13px; }}
#HintLabel {{ color: {p['sub']}; font-size: 12px; }}
#SectionLabel {{ color: {p['text']}; }}

/* 输入控件 */
QLineEdit, QSpinBox, QComboBox {{
    border: 1px solid {p['border']}; border-radius: {br}; padding: 6px 12px;
    background: #FFFFFF; color: {p['text']};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {p['accent']}; }}
QComboBox QAbstractItemView {{ background: #FFFFFF; color: {p['text']}; border: 1px solid {p['border']}; border-radius: {br}; selection-background-color: {p['accent_soft']}; }}

/* 单选 / 复选 */
QCheckBox, QRadioButton {{ color: {p['text']}; font-size: 14px; spacing: 8px; }}
QRadioButton::indicator::checked {{ border: 2px solid {p['accent']}; background: {p['accent']}; }}
QCheckBox::indicator::checked {{ border: 2px solid {p['accent']}; background: {p['accent']}; }}

/* 滑块 */
QSlider::sub-page:horizontal {{ background: {p['accent']}; }}
QSlider::handle:horizontal {{ background: #FFFFFF; border: 2px solid {p['accent']}; }}

/* 菜单 / 状态栏 */
QMenu {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: {r}; padding: 8px; }}
QMenu::item {{ padding: 8px 24px; border-radius: {br}; color: {p['text']}; font-size: 14px; }}
QMenu::item:selected {{ background: {p['accent_soft']}; color: {p['accent']}; }}
QStatusBar {{ background: transparent; color: {p['sub']}; border-top: 1px solid {p['border']}; }}
QStatusBar QLabel {{ color: {p['sub']}; }}
"""


def build_qss(theme="dark"):
    """根据主题生成 QSS：基础玻璃样式 + 统一覆盖层（token 驱动）"""
    base = QSS_DARK if theme == "dark" else QSS_LIGHT
    return base + _qss_unified(theme)


# ═══════════════════════════════════════════════════════════
# 设计 token：颜色 / 字号 / 圆角 / 间距的唯一来源
# ═══════════════════════════════════════════════════════════
TOKENS = {
    "dark": {
        "bg": "#08081A", "panel": "rgba(255,255,255,0.05)",
        "panel2": "rgba(255,255,255,0.035)", "border": "rgba(255,255,255,0.10)",
        "border_strong": "rgba(255,255,255,0.18)", "text": "rgba(255,255,255,0.92)",
        "text2": "rgba(255,255,255,0.62)", "text3": "rgba(255,255,255,0.42)",
        "accent": "#6F6FFF", "accent_hover": "#5B5BFF", "accent_press": "#4B4BE3",
        "accent_text": "#8B8BFF", "accent_soft": "rgba(111,111,255,0.16)",
        "input_bg": "rgba(255,255,255,0.06)", "input_border": "rgba(255,255,255,0.12)",
        "hover": "rgba(255,255,255,0.08)", "press": "rgba(255,255,255,0.12)",
        "danger": "#FF6B6B", "success": "#27D2BF", "warning": "#F2A33C",
        "menu_bg": "rgba(22,22,44,0.98)", "tooltip_bg": "rgba(22,22,44,0.97)",
        "scroll": "rgba(255,255,255,0.18)", "canvas": "#101026",
        "ink": "#FFFFFF", "close_hover": "rgba(229,57,53,0.20)",
    },
    "light": {
        "bg": "#F4F5FA", "panel": "rgba(255,255,255,0.72)",
        "panel2": "rgba(255,255,255,0.55)", "border": "rgba(0,0,0,0.10)",
        "border_strong": "rgba(0,0,0,0.16)", "text": "#1A1A1A",
        "text2": "#5A5A62", "text3": "#8A8A94",
        "accent": "#6F6FFF", "accent_hover": "#5B5BFF", "accent_press": "#4B4BE3",
        "accent_text": "#5B5BFF", "accent_soft": "rgba(111,111,255,0.12)",
        "input_bg": "#FFFFFF", "input_border": "rgba(0,0,0,0.12)",
        "hover": "rgba(0,0,0,0.05)", "press": "rgba(0,0,0,0.08)",
        "danger": "#C62828", "success": "#0E9E8C", "warning": "#B26A00",
        "menu_bg": "rgba(255,255,255,0.98)", "tooltip_bg": "#FFFFFF",
        "scroll": "rgba(0,0,0,0.16)", "canvas": "#FBFBFE",
        "ink": "#2A2A34", "close_hover": "rgba(198,40,40,0.16)",
    },
}

_CHECK_SVG = ("<svg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'>"
              "<path d='M2.2 6.4 4.8 9 9.8 3.4' fill='none' stroke='{c}' stroke-width='1.9' "
              "stroke-linecap='round' stroke-linejoin='round'/></svg>")
_DOT_SVG = ("<svg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'>"
            "<circle cx='6' cy='6' r='3' fill='{c}'/></svg>")
_CHEV_DOWN = ("<svg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'>"
              "<path d='M3 4.6 6 7.6 9 4.6' fill='none' stroke='{c}' stroke-width='1.6' "
              "stroke-linecap='round' stroke-linejoin='round'/></svg>")
_CHEV_UP = ("<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10' viewBox='0 0 10 10'>"
            "<path d='M2 6.4 5 3.4 8 6.4' fill='none' stroke='{c}' stroke-width='1.5' "
            "stroke-linecap='round' stroke-linejoin='round'/></svg>")


def _svg_uri(svg):
    return "url(\"data:image/svg+xml;utf8," + svg.replace("#", "%23") + "\")"


_QSS_UNIFIED_TMPL = Template("""
/* ═══════════════════════════════════════════════════════
   统一覆盖层：控件状态 / 弹窗 / 菜单 / 输入 / 焦点
   ═══════════════════════════════════════════════════════ */
QLabel { color: $text; font-size: 13px; }
#TitleLabel { color: $text; font-size: 13px; font-weight: 600; }
#DisplayTitle { color: $text; font-size: 18px; font-weight: 600; }
#SectionLabel { color: $text2; font-size: 12px; font-weight: 600; }
#SecondaryLabel { color: $text2; font-size: 12px; }
#HintLabel { color: $text3; font-size: 12px; }
#InfoLabel { color: $text2; font-size: 12px; }
#StatusLabel { color: $text2; font-size: 12px; }

/* 按钮：默认即次按钮，所有弹窗按钮自动进入同一体系 */
QPushButton {
    min-height: 30px; padding: 6px 16px; font-size: 13px;
    color: $text; background: $panel; border: 1px solid $border;
    border-radius: 8px;
}
QPushButton:hover { background: $hover; border-color: $border_strong; }
QPushButton:pressed { background: $press; }
QPushButton:focus { border-color: $accent; }
QPushButton:disabled { color: $text3; background: transparent; border-color: $border; }

#TopBtn {
    min-height: 30px; padding: 6px 14px; font-size: 13px;
    color: $text; background: $panel; border: 1px solid $border; border-radius: 8px;
}
#TopBtn:hover { background: $hover; border-color: $border_strong; }
#TopBtn:checked { background: $accent_soft; color: $accent_text; border-color: $accent; }
#TopBtnPrimary {
    min-height: 30px; padding: 7px 20px; font-size: 13px; font-weight: 600;
    color: #FFFFFF; background: $accent; border: 1px solid transparent; border-radius: 8px;
}
#TopBtnPrimary:hover { background: $accent_hover; }
#TopBtnPrimary:pressed { background: $accent_press; }
#TopBtnPrimary:disabled { background: $panel; color: $text3; border-color: $border; }

#SideBtn {
    text-align: left; padding: 9px 14px; font-size: 13px; font-weight: 500;
    color: $text2; background: transparent; border: 1px solid transparent;
    border-radius: 8px; margin: 2px 6px;
}
#SideBtn:hover { background: $hover; color: $text; }
#SideBtn:checked { background: $accent_soft; color: $accent_text; font-weight: 600; }
#SideBtn:focus { border-color: $accent; }
#SideBtn:disabled { color: $text3; }

#WinBtn {
    min-width: 42px; max-width: 42px; min-height: 30px; max-height: 30px;
    padding: 0; background: transparent; border: none; border-radius: 8px;
}
#WinBtn:hover { background: $hover; }
#WinBtn:pressed { background: $press; }
#WinBtnClose { min-width: 42px; max-width: 42px; min-height: 30px; max-height: 30px;
    padding: 0; background: transparent; border: none; border-radius: 8px; }
#WinBtnClose:hover { background: $close_hover; }

/* 输入控件 */
QLineEdit, QSpinBox, QComboBox {
    min-height: 30px; padding: 4px 10px; font-size: 13px;
    color: $text; background: $input_bg; border: 1px solid $input_border; border-radius: 8px;
    selection-background-color: $accent; selection-color: #FFFFFF;
}
QLineEdit:hover, QSpinBox:hover, QComboBox:hover { border-color: $border_strong; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: $accent; }
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled { color: $text3; background: transparent; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right;
    width: 24px; border: none; }
QComboBox::down-arrow { image: $chev; width: 12px; height: 12px; }
QComboBox QAbstractItemView {
    background: $menu_bg; color: $text; border: 1px solid $border;
    border-radius: 8px; padding: 4px; outline: none;
    selection-background-color: $accent_soft; selection-color: $accent_text;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 18px; border: none; background: transparent; border-radius: 4px;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background: $hover; }
QSpinBox::up-arrow { image: $chev_up; width: 9px; height: 9px; }
QSpinBox::down-arrow { image: $chev; width: 9px; height: 9px; }

/* 勾选 / 单选：补上对勾与圆点图形 */
QCheckBox, QRadioButton { spacing: 8px; font-size: 13px; color: $text; }
QCheckBox::indicator, QRadioButton::indicator {
    width: 16px; height: 16px; border: 1px solid $border_strong;
    background: $input_bg;
}
QCheckBox::indicator { border-radius: 4px; }
QRadioButton::indicator { border-radius: 8px; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; image: $check; }
QRadioButton::indicator:checked { background: $input_bg; border-color: $accent; image: $dot; }
QCheckBox:disabled, QRadioButton:disabled { color: $text3; }
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {
    border-color: $border; background: transparent;
}

/* 滑块 */
QSlider::groove:horizontal { height: 4px; background: $input_border; border-radius: 2px; }
QSlider::sub-page:horizontal { background: $accent; border-radius: 2px; }
QSlider::handle:horizontal {
    width: 14px; height: 14px; margin: -6px 0; border-radius: 7px;
    background: #FFFFFF; border: 2px solid $accent;
}
QSlider::handle:horizontal:hover { border-color: $accent_hover; }
QSlider::sub-page:horizontal:disabled { background: $text3; }
QSlider::handle:horizontal:disabled { border-color: $text3; }

/* 列表 */
QListWidget, QAbstractItemView {
    background: $panel2; border: 1px solid $border; border-radius: 10px;
    outline: none; selection-background-color: $accent_soft; selection-color: $accent_text;
}
QListWidget::item { padding: 6px 10px; border-radius: 6px; color: $text; }
QListWidget::item:hover { background: $hover; }
QListWidget::item:selected { background: $accent_soft; color: $accent_text; }
#FileList::item:selected { background: $accent_soft; color: $accent_text; }

/* 分组 / 折叠面板 */
QGroupBox {
    background: $panel; border: 1px solid $border; border-radius: 12px;
    margin-top: 14px; padding: 14px 14px 12px 14px;
    font-size: 12px; font-weight: 600; color: $text2;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: $text2; }
QGroupBox:disabled { color: $text3; }
#CollapsibleBtn {
    text-align: left; padding: 10px 12px; font-size: 13px; font-weight: 600;
    color: $text; background: $panel; border: 1px solid $border; border-radius: 10px;
}
#CollapsibleBtn:hover { background: $hover; }
#CollapsibleBtn:checked { color: $accent_text; border-color: $accent; background: $accent_soft; }

/* 日志 / 文本 */
QTextEdit, QPlainTextEdit {
    background: $panel2; color: $text2; border: 1px solid $border; border-radius: 8px;
    font-family: "Cascadia Code", Consolas, monospace; font-size: 12px;
    selection-background-color: $accent; selection-color: #FFFFFF;
}
QTextEdit:focus { border-color: $accent; }

/* 滚动条 */
QScrollBar:vertical { width: 8px; background: transparent; margin: 2px; }
QScrollBar::handle:vertical { background: $scroll; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: $border_strong; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { height: 8px; background: transparent; margin: 2px; }
QScrollBar::handle:horizontal { background: $scroll; border-radius: 4px; min-width: 28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

/* 菜单 / 提示 */
QMenu {
    background: $menu_bg; border: 1px solid $border; border-radius: 12px; padding: 6px;
}
QMenu::item { padding: 7px 22px 7px 14px; border-radius: 6px; color: $text; font-size: 13px; }
QMenu::item:selected { background: $accent_soft; color: $accent_text; }
QMenu::item:disabled { color: $text3; }
QMenu::separator { height: 1px; background: $border; margin: 6px 10px; }
QMenu::icon { padding-left: 10px; }
QToolTip {
    background: $tooltip_bg; color: $text; border: 1px solid $border;
    border-radius: 6px; padding: 6px 8px; font-size: 12px;
}

/* 弹窗统一：对话框、消息框、按钮盒 */
QDialog, QMessageBox, QInputDialog, QColorDialog, QFileDialog { background: $bg; }
QDialog QLabel, QMessageBox QLabel { color: $text; font-size: 13px; }
QDialogButtonBox QPushButton { min-width: 84px; }
QDialogButtonBox QPushButton:default { background: $accent; color: #FFFFFF; border-color: transparent; }
QDialogButtonBox QPushButton:default:hover { background: $accent_hover; }

/* 其他 */
QProgressBar {
    min-height: 8px; max-height: 8px; border: none; border-radius: 4px;
    background: $input_bg; text-align: center; color: transparent;
}
QProgressBar::chunk { border-radius: 4px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent, stop:1 $success); }
QSplitter::handle { background: $border; width: 1px; height: 1px; }
QStatusBar { background: transparent; border-top: 1px solid $border; }
QStatusBar QLabel { color: $text2; font-size: 12px; }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QTabWidget::pane { border: 1px solid $border; border-radius: 10px; }
QTabBar::tab { padding: 7px 14px; color: $text2; border-radius: 8px; }
QTabBar::tab:selected { background: $accent_soft; color: $accent_text; }
""")


def _qss_unified(theme):
    t = dict(TOKENS[theme])
    t["check"] = _svg_uri(_CHECK_SVG.format(c="#FFFFFF"))
    t["dot"] = _svg_uri(_DOT_SVG.format(c=t["accent"]))
    t["chev"] = _svg_uri(_CHEV_DOWN.format(c=t["ink"]))
    t["chev_up"] = _svg_uri(_CHEV_UP.format(c=t["ink"]))
    return _QSS_UNIFIED_TMPL.substitute(t)


# ═══════════════════════════════════════════════════════════
# 图标：统一 1.5px 线性 SVG，随主题着色，替代 Unicode 字符
# ═══════════════════════════════════════════════════════════
_ICON_PATHS = {
    "browse": "<path d='M1.8 8S4.2 3.8 8 3.8 14.2 8 14.2 8 11.8 12.2 8 12.2 1.8 8 1.8 8Z'/><circle cx='8' cy='8' r='2.1'/>",
    "collage": "<rect x='2.2' y='2.2' width='4.6' height='4.6' rx='1'/><rect x='9.2' y='2.2' width='4.6' height='4.6' rx='1'/><rect x='2.2' y='9.2' width='4.6' height='4.6' rx='1'/><rect x='9.2' y='9.2' width='4.6' height='4.6' rx='1'/>",
    "compress": "<path d='M8 2.4v3.4M8 10.2v3.4M2.4 8h3.4M10.2 8h3.4M5.4 5 8 2.4 10.6 5M5.4 11 8 13.6 10.6 11M5 5.4 2.4 8 5 10.6M11 5.4 13.6 8 11 10.6'/>",
    "edit": "<path d='M3 13l.9-3.1 6.7-6.7 2.2 2.2-6.7 6.7L3 13Z'/><path d='M9.8 4.1l2.1 2.1'/>",
    "batch": "<path d='M3 4h10M3 8h10M3 12h6'/>",
    "about": "<circle cx='8' cy='8' r='6'/><path d='M8 7.2v4M8 5h.01'/>",
    "help": "<circle cx='8' cy='8' r='6'/><path d='M6.3 6.2a1.7 1.7 0 1 1 2.4 1.6c-.5.3-.7.6-.7 1.1M8 11.2h.01'/>",
    "sun": "<circle cx='8' cy='8' r='2.6'/><path d='M8 1.6v1.4M8 13v1.4M1.6 8h1.4M13 8h1.4M3.5 3.5l1 1M11.5 11.5l1 1M12.5 3.5l-1 1M4.5 11.5l-1 1'/>",
    "moon": "<path d='M11.6 3.2a5.2 5.2 0 1 0 1.2 7.4 5.8 5.8 0 0 1-1.2-7.4Z'/>",
    "min": "<path d='M3.2 8h9.6'/>",
    "max": "<rect x='3.4' y='3.4' width='9.2' height='9.2' rx='1.4'/>",
    "restore": "<rect x='3.2' y='5.2' width='7.6' height='7.6' rx='1.3'/><path d='M5.4 3.2h7.4v7.4'/>",
    "close": "<path d='M3.6 3.6l8.8 8.8M12.4 3.6l-8.8 8.8'/>",
    "folder": "<path d='M2 4.2h4l1.2 1.5H14v7.1H2V4.2Z'/>",
    "up": "<path d='M8 12.6V4M4.6 7.4 8 4l3.4 3.4'/>",
    "down": "<path d='M8 3.4V12M4.6 8.6 8 12l3.4-3.4'/>",
    "image": "<rect x='2.4' y='3.4' width='11.2' height='9.2' rx='1.4'/><path d='M2.6 10.6 5.6 7.6l2.4 2.4 1.9-1.9 3.4 3.4'/><circle cx='6' cy='6' r='.9'/>",
}


def _svg_icon(name, color="#FFFFFF", size=16):
    """按主题色渲染单色 SVG 图标；无 QtSvg 时返回空图标（不阻断）"""
    path = _ICON_PATHS.get(name, "")
    if not path or QSvgRenderer is None:
        return QIcon()
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='{size}' height='{size}' "
           f"viewBox='0 0 16 16' fill='none' stroke='{color}' stroke-width='1.5' "
           f"stroke-linecap='round' stroke-linejoin='round'>{path}</svg>")
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(p)
    p.end()
    pm.setDevicePixelRatio(2.0)
    return QIcon(pm)


def _style_menu(menu):
    """让圆角菜单真正透明，避免 Windows 上四角露出直角底"""
    menu.setAttribute(Qt.WA_TranslucentBackground, True)
    menu.setWindowFlag(Qt.NoDropShadowWindowHint, False)

QSS_DARK = """
/* ═══════════════════════════════════════════════════════
   拾光 5.1 — Glassmorphism 2.0 Dark Theme
   深色基底 + 玻璃面板 + 紫青色调 + 微交互
   ═══════════════════════════════════════════════════════ */

QMainWindow { background: transparent; }
QPushButton { border: 1px solid transparent; outline: none; font-family: "Microsoft YaHei UI", "PingFang SC", sans-serif; }

/* ── 自定义标题栏 ── */
#TitleBar {
    background: transparent;
    border: none;
    min-height: 40px;
    max-height: 40px;
}
#TitleLabel {
    color: rgba(255, 255, 255, 0.7);
    font-size: 14px;
    font-weight: 600;
    padding-left: 14px;
}
#WinBtn, #WinBtnClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: rgba(255, 255, 255, 0.6);
    font-size: 14px;
    min-width: 40px;
    max-width: 40px;
    min-height: 32px;
    max-height: 32px;
}
#WinBtn:hover {
    background: rgba(255, 255, 255, 0.08);
    color: rgba(255, 255, 255, 0.9);
}
#WinBtnClose:hover {
    background: #E53935;
    color: #FFFFFF;
}

/* ── 玻璃面板通用 ── */
#GlassPanel {
    background: transparent;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
}

/* ── 可折叠面板按钮 ── */
#CollapsibleBtn {
    text-align: left;
    font-weight: 600;
    padding: 10px 12px;
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.04);
    color: rgba(255, 255, 255, 0.85);
    font-size: 13px;
}

/* ── 编辑页专用 ── */
#InfoLabel { color: rgba(255, 255, 255, 0.55); }
#ColorBtn { border-radius: 10px; border: 1px solid rgba(128, 128, 128, 0.3); }
#LogText {
    font-family: "Cascadia Code", Consolas, monospace;
    font-size: 12px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 10px;
    color: rgba(255, 255, 255, 0.7);
}

/* ── 通用标签 ── */
#SectionLabel { font-weight: 600; color: rgba(255, 255, 255, 0.9); }
#SecondaryLabel { color: rgba(255, 255, 255, 0.55); font-size: 13px; }
#HintLabel { color: rgba(255, 255, 255, 0.35); font-size: 12px; }
#CanvasLabel {
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 10px;
}

/* ── 滚动区域 viewport 透明 ── */
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
#CollapsibleContent { background: transparent; border: none; }

/* ── 侧边栏：深色玻璃面板 ── */
#SideBar {
    background: rgba(255, 255, 255, 0.03);
    border-right: 1px solid rgba(255, 255, 255, 0.06);
}
#SideBtn {
    text-align: left; padding: 10px 14px; border-radius: 10px;
    background: transparent; color: rgba(255, 255, 255, 0.55);
    font-size: 14px; font-weight: 500; margin: 3px 10px;
    border: 1px solid transparent;
}
#SideBtn:hover {
    background: rgba(255, 255, 255, 0.06);
    color: rgba(255, 255, 255, 0.85);
    border-color: rgba(255, 255, 255, 0.05);
}
#SideBtn:checked {
    background: rgba(111, 111, 255, 0.12);
    color: #8B8BFF;
    font-weight: 600;
    border: 1px solid rgba(111, 111, 255, 0.2);
}

/* ── 次按钮：玻璃描边按钮 ── */
#TopBtn {
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 10px; padding: 8px 18px;
    color: rgba(255, 255, 255, 0.85); font-size: 13px; font-weight: 500;
}
#TopBtn:hover {
    background: rgba(255, 255, 255, 0.08);
    border-color: rgba(255, 255, 255, 0.18);
}
#TopBtn:pressed { background: rgba(255, 255, 255, 0.03); }

/* ── 主按钮：紫色填充按钮 ── */
#TopBtnPrimary {
    background-color: #6F6FFF; border: 1px solid transparent;
    border-radius: 10px; padding: 8px 22px;
    color: #FFFFFF; font-weight: 600; font-size: 13px;
}
#TopBtnPrimary:hover { background-color: #5B5BFF; }
#TopBtnPrimary:pressed { background-color: #4B4BE3; }

/* ── 文件列表：玻璃卡片 ── */
#FileList {
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px; padding: 8px; outline: none;
}
#FileList::item {
    padding: 10px 12px; border-radius: 8px;
    color: rgba(255, 255, 255, 0.85); font-size: 14px;
    border: none; outline: none; margin: 2px 4px;
}
#FileList::item:selected {
    background: rgba(111, 111, 255, 0.15);
    color: #8B8BFF; border: none; outline: none;
}
#FileList::item:hover {
    background: rgba(255, 255, 255, 0.04);
    border: none; outline: none;
}

/* ── 预览区：深色画布 ── */
#Preview {
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
    color: rgba(255, 255, 255, 0.35); font-size: 14px;
}

/* ── 状态栏 ── */
QStatusBar {
    background: #0a0a1e;
    color: rgba(255, 255, 255, 0.88);
    font-size: 12px;
    border-top: 1px solid rgba(255, 255, 255, 0.05);
    padding: 4px 12px;
}
QStatusBar::item { border: none; }
QStatusBar QLabel { color: rgba(255, 255, 255, 0.88); margin: 0 8px; }
QStackedWidget { background: transparent; }

/* ── 菜单：玻璃弹出层 ── */
QMenu {
    background: rgba(20, 20, 40, 0.85);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 12px; padding: 8px;
}
QMenu::item { padding: 8px 24px; border-radius: 8px; color: rgba(255, 255, 255, 0.85); font-size: 14px; }
QMenu::item:selected { background: rgba(111, 111, 255, 0.15); color: #8B8BFF; }

/* ── 分组框：玻璃容器 ── */
QGroupBox {
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
    margin-top: 16px; padding-top: 16px; padding: 12px;
    font-weight: 600; color: rgba(255, 255, 255, 0.9);
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: rgba(255, 255, 255, 0.65); }

QCheckBox, QRadioButton { color: rgba(255, 255, 255, 0.85); font-size: 14px; spacing: 8px; }
QCheckBox::indicator, QRadioButton::indicator { width: 16px; height: 16px; }
QRadioButton::indicator::unchecked { border: 2px solid rgba(255,255,255,0.2); border-radius: 9px; background: transparent; }
QRadioButton::indicator::checked { border: 2px solid #6F6FFF; border-radius: 9px; background: #6F6FFF; }
QCheckBox::indicator::unchecked { border: 2px solid rgba(255,255,255,0.2); border-radius: 4px; background: transparent; }
QCheckBox::indicator::checked { border: 2px solid #6F6FFF; border-radius: 4px; background: #6F6FFF; }

/* ── 输入框 ── */
QLineEdit {
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 10px; padding: 6px 12px;
    background: rgba(255, 255, 255, 0.05);
    color: rgba(255, 255, 255, 0.9); font-size: 13px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
}
QLineEdit:focus { border-color: #6F6FFF; background: rgba(255, 255, 255, 0.08); }
QLineEdit::placeholder { color: rgba(255, 255, 255, 0.3); }

/* ── 下拉框 ── */
QComboBox {
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 10px; padding: 5px 12px;
    background: rgba(255, 255, 255, 0.05);
    color: rgba(255, 255, 255, 0.9); font-size: 13px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
}
QComboBox:hover { border-color: rgba(255, 255, 255, 0.18); }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background: rgba(20, 20, 40, 0.85);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 10px; padding: 4px;
    selection-background-color: rgba(111, 111, 255, 0.15);
    selection-color: #8B8BFF; color: rgba(255, 255, 255, 0.85);
}

/* ── 进度条 ── */
QProgressBar {
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 8px; text-align: center;
    background: rgba(255, 255, 255, 0.03);
    color: rgba(255, 255, 255, 0.6); height: 20px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6F6FFF, stop:1 #27D2BF);
    border-radius: 7px;
}

/* ── 滑块 ── */
QSlider::groove:horizontal {
    height: 4px; border-radius: 2px;
    background: rgba(255, 255, 255, 0.08);
}
QSlider::sub-page:horizontal {
    background: #6F6FFF; border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 14px; height: 14px; margin: -5px 0;
    border-radius: 7px; background: #FFFFFF;
    border: 2px solid #6F6FFF;
}

/* ── 滚动条 ── */
QScrollBar:vertical { border: none; background: transparent; width: 6px; margin: 0; }
QScrollBar::handle:vertical { background: rgba(255,255,255,0.1); border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: rgba(255,255,255,0.2); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { border: none; background: transparent; height: 6px; margin: 0; }
QScrollBar::handle:horizontal { background: rgba(255,255,255,0.1); border-radius: 3px; min-width: 30px; }
QScrollBar::handle:horizontal:hover { background: rgba(255,255,255,0.2); }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

/* ── 文本编辑 ── */
QTextEdit {
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 8px;
    color: rgba(255, 255, 255, 0.7);
    font-family: "Cascadia Code", "Consolas", monospace; font-size: 12px;
}

/* ── SpinBox ── */
QSpinBox {
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 10px; padding: 4px 10px;
    background: rgba(255, 255, 255, 0.05);
    color: rgba(255, 255, 255, 0.9); font-size: 13px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
}
QSpinBox::up-button, QSpinBox::down-button {
    border: none; background: transparent; width: 0px; height: 0px;
}

/* ── 通用标签 ── */
QLabel { color: rgba(255, 255, 255, 0.85); }

/* ── 工具提示 ── */
QToolTip {
    background: rgba(20, 20, 40, 0.9);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 6px; padding: 4px 8px;
    color: rgba(255, 255, 255, 0.9); font-size: 12px;
}

/* ── 消息框 ── */
QMessageBox { background: #12122a; }
QMessageBox QLabel { color: rgba(255, 255, 255, 0.9); }
"""

QSS_LIGHT = """
/* ═══════════════════════════════════════════════════════
   拾光 5.1 — Glassmorphism 2.0 Light Theme
   浅色基底 + 玻璃面板 + 紫青色调 + 微交互
   ═══════════════════════════════════════════════════════ */

QMainWindow { background: transparent; }
QPushButton { border: 1px solid transparent; outline: none; font-family: "Microsoft YaHei UI", "PingFang SC", sans-serif; }

/* ── 自定义标题栏 ── */
#TitleBar {
    background: transparent;
    border: none;
    min-height: 40px;
    max-height: 40px;
}
#TitleLabel {
    color: #1A1A1A;
    font-size: 14px;
    font-weight: 600;
    padding-left: 14px;
}
#WinBtn, #WinBtnClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #4A4A4A;
    font-size: 14px;
    min-width: 40px;
    max-width: 40px;
    min-height: 32px;
    max-height: 32px;
}
#WinBtn:hover {
    background: rgba(0, 0, 0, 0.12);
    color: #1A1A1A;
}
#WinBtnClose:hover {
    background: #E53935;
    color: #FFFFFF;
}

/* ── 玻璃面板通用 ── */
#GlassPanel {
    background: transparent;
    border: 1px solid rgba(0, 0, 0, 0.12);
    border-radius: 12px;
}

/* ── 可折叠面板按钮 ── */
#CollapsibleBtn {
    text-align: left;
    font-weight: 600;
    padding: 10px 12px;
    border: 1px solid rgba(0, 0, 0, 0.12);
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.6);
    color: #1A1A1A;
    font-size: 13px;
}

/* ── 编辑页专用 ── */
#InfoLabel { color: #4A4A4A; }
#ColorBtn { border-radius: 10px; border: 1px solid rgba(128, 128, 128, 0.3); }
#LogText {
    font-family: "Cascadia Code", Consolas, monospace;
    font-size: 12px;
    background: rgba(255, 255, 255, 0.5);
    border: 1px solid rgba(0, 0, 0, 0.12);
    border-radius: 10px;
    color: #333333;
}

/* ── 通用标签 ── */
#SectionLabel { font-weight: 600; color: #1A1A1A; }
#SecondaryLabel { color: #4A4A4A; font-size: 13px; }
#HintLabel { color: #6B6B6B; font-size: 12px; }
#CanvasLabel {
    background: rgba(255, 255, 255, 0.5);
    border: 1px solid rgba(0, 0, 0, 0.12);
    border-radius: 10px;
}

/* ── 滚动区域 viewport 透明 ── */
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
#CollapsibleContent { background: transparent; border: none; }

/* ── 侧边栏 ── */
#SideBar {
    background: rgba(255, 255, 255, 0.5);
    border-right: 1px solid rgba(0, 0, 0, 0.10);
}
#SideBtn {
    text-align: left; padding: 10px 14px; border-radius: 10px;
    background: transparent; color: #1A1A1A;
    font-size: 14px; font-weight: 500; margin: 3px 10px;
    border: 1px solid transparent;
}
#SideBtn:hover {
    background: rgba(0, 0, 0, 0.08);
    color: #1A1A1A;
    border-color: rgba(0, 0, 0, 0.06);
}
#SideBtn:checked {
    background: rgba(111, 111, 255, 0.1);
    color: #5B5BFF;
    font-weight: 600;
    border: 1px solid rgba(111, 111, 255, 0.2);
}

/* ── 次按钮 ── */
#TopBtn {
    background: rgba(255, 255, 255, 0.6);
    border: 1px solid rgba(0, 0, 0, 0.14);
    border-radius: 10px; padding: 8px 18px;
    color: #1A1A1A; font-size: 13px; font-weight: 500;
}
#TopBtn:hover {
    background: rgba(255, 255, 255, 0.9);
    border-color: rgba(0, 0, 0, 0.15);
}
#TopBtn:pressed { background: rgba(0, 0, 0, 0.06); }

/* ── 主按钮 ── */
#TopBtnPrimary {
    background-color: #6F6FFF; border: 1px solid transparent;
    border-radius: 10px; padding: 8px 22px;
    color: #FFFFFF; font-weight: 600; font-size: 13px;
}
#TopBtnPrimary:hover { background-color: #5B5BFF; }
#TopBtnPrimary:pressed { background-color: #4B4BE3; }

/* ── 文件列表 ── */
#FileList {
    background: rgba(255, 255, 255, 0.5);
    border: 1px solid rgba(0, 0, 0, 0.12);
    border-radius: 12px; padding: 8px; outline: none;
}
#FileList::item {
    padding: 10px 12px; border-radius: 8px;
    color: #1A1A1A; font-size: 14px;
    border: none; outline: none; margin: 2px 4px;
}
#FileList::item:selected {
    background: rgba(111, 111, 255, 0.12);
    color: #5B5BFF; border: none; outline: none;
}
#FileList::item:hover {
    background: rgba(0, 0, 0, 0.06);
    border: none; outline: none;
}

/* ── 预览区 ── */
#Preview {
    background: rgba(255, 255, 255, 0.4);
    border: 1px solid rgba(0, 0, 0, 0.12);
    border-radius: 12px;
    color: #9A9A9A; font-size: 14px;
}

/* ── 状态栏 ── */
QStatusBar {
    background: #f0f1f6;
    color: #3A3A3A;
    font-size: 12px;
    border-top: 1px solid rgba(0, 0, 0, 0.10);
    padding: 4px 12px;
}
QStatusBar::item { border: none; }
QStatusBar QLabel { color: #3A3A3A; margin: 0 8px; }
QStackedWidget { background: transparent; }

/* ── 菜单 ── */
QMenu {
    background: rgba(255, 255, 255, 0.92);
    border: 1px solid rgba(0, 0, 0, 0.14);
    border-radius: 12px; padding: 8px;
}
QMenu::item { padding: 8px 24px; border-radius: 8px; color: #1A1A1A; font-size: 14px; }
QMenu::item:selected { background: rgba(111, 111, 255, 0.12); color: #5B5BFF; }

/* ── 分组框 ── */
QGroupBox {
    background: rgba(255, 255, 255, 0.5);
    border: 1px solid rgba(0, 0, 0, 0.12);
    border-radius: 12px;
    margin-top: 16px; padding-top: 16px; padding: 12px;
    font-weight: 600; color: #1A1A1A;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #4A4A4A; }

QCheckBox, QRadioButton { color: #1A1A1A; font-size: 14px; spacing: 8px; }
QCheckBox::indicator, QRadioButton::indicator { width: 16px; height: 16px; }
QRadioButton::indicator::unchecked { border: 2px solid rgba(0,0,0,0.15); border-radius: 9px; background: transparent; }
QRadioButton::indicator::checked { border: 2px solid #6F6FFF; border-radius: 9px; background: #6F6FFF; }
QCheckBox::indicator::unchecked { border: 2px solid rgba(0,0,0,0.15); border-radius: 4px; background: transparent; }
QCheckBox::indicator::checked { border: 2px solid #6F6FFF; border-radius: 4px; background: #6F6FFF; }

/* ── 输入框 ── */
QLineEdit {
    border: 1px solid rgba(0, 0, 0, 0.1);
    border-radius: 10px; padding: 6px 12px;
    background: rgba(255, 255, 255, 0.6);
    color: #1A1A1A; font-size: 13px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
}
QLineEdit:focus { border-color: #6F6FFF; background: rgba(255, 255, 255, 0.9); }
QLineEdit::placeholder { color: #9A9A9A; }

/* ── 下拉框 ── */
QComboBox {
    border: 1px solid rgba(0, 0, 0, 0.1);
    border-radius: 10px; padding: 5px 12px;
    background: rgba(255, 255, 255, 0.6);
    color: #1A1A1A; font-size: 13px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
}
QComboBox:hover { border-color: rgba(0, 0, 0, 0.18); }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background: rgba(255, 255, 255, 0.95);
    border: 1px solid rgba(0, 0, 0, 0.14);
    border-radius: 10px; padding: 4px;
    selection-background-color: rgba(111, 111, 255, 0.12);
    selection-color: #5B5BFF; color: #1A1A1A;
}

/* ── 进度条 ── */
QProgressBar {
    border: 1px solid rgba(0, 0, 0, 0.12);
    border-radius: 8px; text-align: center;
    background: rgba(0, 0, 0, 0.06);
    color: #4A4A4A; height: 20px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6F6FFF, stop:1 #27D2BF);
    border-radius: 7px;
}

/* ── 滑块 ── */
QSlider::groove:horizontal {
    height: 4px; border-radius: 2px;
    background: rgba(0, 0, 0, 0.14);
}
QSlider::sub-page:horizontal {
    background: #6F6FFF; border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 14px; height: 14px; margin: -5px 0;
    border-radius: 7px; background: #FFFFFF;
    border: 2px solid #6F6FFF;
}

/* ── 滚动条 ── */
QScrollBar:vertical { border: none; background: transparent; width: 6px; margin: 0; }
QScrollBar::handle:vertical { background: rgba(0,0,0,0.1); border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: rgba(0,0,0,0.2); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { border: none; background: transparent; height: 6px; margin: 0; }
QScrollBar::handle:horizontal { background: rgba(0,0,0,0.1); border-radius: 3px; min-width: 30px; }
QScrollBar::handle:horizontal:hover { background: rgba(0,0,0,0.2); }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

/* ── 文本编辑 ── */
QTextEdit {
    background: rgba(255, 255, 255, 0.5);
    border: 1px solid rgba(0, 0, 0, 0.12);
    border-radius: 8px;
    color: #333333;
    font-family: "Cascadia Code", "Consolas", monospace; font-size: 12px;
}

/* ── SpinBox ── */
QSpinBox {
    border: 1px solid rgba(0, 0, 0, 0.1);
    border-radius: 10px; padding: 4px 10px;
    background: rgba(255, 255, 255, 0.6);
    color: #1A1A1A; font-size: 13px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
}
QSpinBox::up-button, QSpinBox::down-button {
    border: none; background: transparent; width: 0px; height: 0px;
}

/* ── 通用标签 ── */
QLabel { color: #1A1A1A; }

/* ── 工具提示 ── */
QToolTip {
    background: rgba(255, 255, 255, 0.95);
    border: 1px solid rgba(0, 0, 0, 0.14);
    border-radius: 6px; padding: 4px 8px;
    color: #1A1A1A; font-size: 12px;
}

/* ── 消息框 ── */
QMessageBox { background: #f4f5fa; }
QMessageBox QLabel { color: #1A1A1A; }
"""

IMG_EXTS = ('.jpg', '.jpeg', '.png', '.bmp', '.webp', '.tif', '.tiff', '.gif', '.ico')
SUPPORTED_READ = IMG_EXTS
SUPPORTED_WRITE = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')
# 批处理可读写的格式（ico 仅用于浏览）
BATCH_EXTS = ('.jpg', '.jpeg', '.png', '.bmp', '.webp', '.tif', '.tiff')
MAX_PIXELS = 50_000_000          # 单张图片像素上限，超出直接拒绝，避免内存爆炸
MAX_CANVAS_SIDE = 12000          # 拼图输出最大边长

# 拼图几何：单元格坐标 (x, y, w, h)，单位为“格”，画布与缩略图共用同一份数据
COLLAGE_LAYOUTS = {
    "2张·横排":      [(0, 0, 1, 1), (1, 0, 1, 1)],
    "2张·竖排":      [(0, 0, 1, 1), (0, 1, 1, 1)],
    "3张·横排":      [(0, 0, 1, 1), (1, 0, 1, 1), (2, 0, 1, 1)],
    "3张·竖排":      [(0, 0, 1, 1), (0, 1, 1, 1), (0, 2, 1, 1)],
    "3张·L形":       [(0, 0, 1, 2), (1, 0, 1, 1), (1, 1, 1, 1)],
    "4张·田字格":    [(0, 0, 1, 1), (1, 0, 1, 1), (0, 1, 1, 1), (1, 1, 1, 1)],
    "4张·横排":      [(0, 0, 1, 1), (1, 0, 1, 1), (2, 0, 1, 1), (3, 0, 1, 1)],
    "5张·L形":       [(0, 0, 2, 2), (2, 0, 1, 1), (3, 0, 1, 1), (2, 1, 1, 1), (3, 1, 1, 1)],
    "5张·2×3缺一":   [(0, 0, 1, 1), (1, 0, 1, 1), (2, 0, 1, 1), (0, 1, 1, 1), (1, 1, 1, 1)],
    "6张·3列2行":    [(0, 0, 1, 1), (1, 0, 1, 1), (2, 0, 1, 1),
                      (0, 1, 1, 1), (1, 1, 1, 1), (2, 1, 1, 1)],
    "6张·2列3行":    [(0, 0, 1, 1), (1, 0, 1, 1), (0, 1, 1, 1),
                      (1, 1, 1, 1), (0, 2, 1, 1), (1, 2, 1, 1)],
    "9张·3×3":       [(0, 0, 1, 1), (1, 0, 1, 1), (2, 0, 1, 1),
                      (0, 1, 1, 1), (1, 1, 1, 1), (2, 1, 1, 1),
                      (0, 2, 1, 1), (1, 2, 1, 1), (2, 2, 1, 1)],
}


def _layout_span(cells):
    """由单元格表推导列数与行数"""
    return (max(c[0] + c[2] for c in cells), max(c[1] + c[3] for c in cells))


# 证件照底色：两页共用同一份标准色，避免批处理与编辑页出现两套值
ID_BG_PRESETS = [("白底", "#FFFFFF"), ("标准蓝", "#438EDB"), ("红底", "#D9001B")]


def _is_image_file(path):
    return os.path.splitext(path)[1].lower() in IMG_EXTS


def _file_filter(write=False):
    exts = SUPPORTED_WRITE if write else SUPPORTED_READ
    return "图片 (" + " ".join("*" + e for e in exts) + ")"


def _last_dir():
    """上次使用的目录，供各页面对话框统一起点"""
    try:
        d = QSettings(APP_ORG, APP_NAME).value("last_dir", "") or ""
    except Exception:
        d = ""
    return d if d and os.path.isdir(d) else ""


def _remember_last_dir(path):
    """记录最近使用的目录（图片取所在目录），供下次对话框定位"""
    if not path:
        return
    d = path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
    if not d or not os.path.isdir(d):
        return
    try:
        QSettings(APP_ORG, APP_NAME).setValue("last_dir", d)
    except Exception:
        log.warning("记录最近目录失败", exc_info=True)


def _fmt_size(n):
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    if n < 1024 * 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB"
    return f"{n / 1024 / 1024 / 1024:.2f} GB"


def _flatten_rgb(img, bg=(255, 255, 255)):
    """把任意模式图片铺白底转 RGB，统一处理 RGBA/LA/P/CMYK"""
    if img.mode == "RGB":
        return img
    if img.mode in ("RGBA", "LA", "P"):
        rgba = img.convert("RGBA")
        base = Image.new("RGB", rgba.size, bg)
        base.paste(rgba, mask=rgba.split()[-1])
        return base
    return img.convert("RGB")


def _open_pil(path, mode="RGB", target_side=None):
    """打开图片：修正 EXIF 方向、检查像素上限，再按需转换模式。
    target_side 用于 JPEG 的 draft 降采样解码，大图压缩/缩放可显著提速。"""
    img = Image.open(path)
    ow, oh = img.size
    if ow * oh > MAX_PIXELS:
        raise ValueError(
            f"图片尺寸过大：{ow}×{oh}（上限 {MAX_PIXELS // 1000000} 百万像素）")
    if target_side and (img.format or "").upper() == "JPEG":
        img.draft("RGB", (target_side * 2, target_side * 2))
    img = ImageOps.exif_transpose(img)
    return _flatten_rgb(img) if mode == "RGB" else img.convert(mode) if mode else img


def _save_image(img, path, quality=None):
    """原子保存：先写同目录临时文件再替换，避免中断留下半文件"""
    suffix = os.path.splitext(path)[1].lower()
    fmt = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG",
           ".webp": "WEBP", ".bmp": "BMP"}.get(suffix)
    if not fmt:
        raise ValueError(f"不支持的输出格式：{suffix or '无扩展名'}")
    kw = {}
    if fmt == "JPEG":
        img = _flatten_rgb(img)
        if quality is not None:
            kw["quality"] = int(quality)
        kw["optimize"] = True
    elif fmt == "PNG":
        kw["optimize"] = True
    elif fmt == "WEBP" and quality is not None:
        kw["quality"] = int(quality)
    tmp = path + ".tmp"
    img.save(tmp, format=fmt, **kw)
    os.replace(tmp, path)


def _unique_path(path):
    """目标已存在时自动追加序号，避免静默覆盖"""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{stem}_{i}{ext}"):
        i += 1
    return f"{stem}_{i}{ext}"


def _validate_output(src, dst, overwrite=False):
    """写盘前统一校验，返回错误文案或 None"""
    s = os.path.normcase(os.path.abspath(src))
    d = os.path.normcase(os.path.abspath(dst))
    if s == d and not overwrite:
        return "输出路径与原文件相同"
    parent = os.path.dirname(d) or "."
    try:
        os.makedirs(parent, exist_ok=True)
    except OSError as e:
        return f"无法创建输出目录：{e}"
    if os.path.exists(d) and not overwrite:
        return "目标文件已存在"
    if not os.access(parent, os.W_OK):
        return "输出目录不可写"
    try:
        if shutil.disk_usage(parent).free < 2 * 1024 * 1024:
            return "磁盘剩余空间不足"
    except OSError:
        pass
    if sys.platform == "win32" and len(os.path.abspath(dst)) > 240:
        return "输出路径过长（超过 240 字符）"
    return None


def _recycle_file(path):
    """删除到回收站（Windows），失败则退回普通删除。返回是否成功。"""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class SHFILEOPSTRUCTW(ctypes.Structure):
                _fields_ = [
                    ("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
                    ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR),
                ]

            FO_DELETE = 3
            FOF_ALLOWUNDO, FOF_NOCONFIRMATION, FOF_SILENT = 0x40, 0x10, 0x04
            buf = ctypes.create_unicode_buffer(path + "\0", len(path) + 2)
            op = SHFILEOPSTRUCTW(None, FO_DELETE,
                                 ctypes.cast(buf, wintypes.LPCWSTR), None,
                                 FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT,
                                 False, None, None)
            return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0
        except Exception:
            log.exception("移入回收站失败，改为直接删除")
    try:
        os.remove(path)
        return True
    except OSError:
        return False


def _confirm_overwrites(parent, paths):
    """批量覆盖前的一次性确认；paths 为空表示无需确认"""
    if not paths:
        return True
    sample = "\n".join("· " + os.path.basename(p) for p in paths[:5])
    more = f"\n… 共 {len(paths)} 个文件" if len(paths) > 5 else ""
    reply = QMessageBox.question(
        parent, "确认覆盖",
        f"以下文件将被覆盖，且无法撤销：\n{sample}{more}\n\n是否继续？",
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    return reply == QMessageBox.Yes


def _error(parent, title, exc, hint=""):
    """统一错误出口：中文结论 + 原因 + 日志路径"""
    log.exception(title)
    detail = str(exc) or exc.__class__.__name__
    text = f"{hint}\n\n原因：{detail}" if hint else f"{detail}"
    QMessageBox.critical(parent, title, text + f"\n\n日志：{LOG_FILE}")


def _luminance(hex_color):
    c = QColor(hex_color)
    return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()


def _cover_crop(img, size):
    """按目标尺寸等比铺满并居中裁剪"""
    w, h = size
    scale = max(w / max(img.width, 1), h / max(img.height, 1))
    nw = max(1, int(img.width * scale + 0.5))
    nh = max(1, int(img.height * scale + 0.5))
    resized = img.resize((nw, nh), Image.LANCZOS)
    left = (nw - w) // 2
    top = (nh - h) // 2
    return resized.crop((left, top, left + w, top + h))


_CHECKER_CACHE = {}


def _checkerboard(size, block=12):
    """透明区域的棋盘格底：按尺寸缓存，避免每帧重画"""
    if size in _CHECKER_CACHE:
        return _CHECKER_CACHE[size].copy()
    w, h = size
    img = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(img)
    c = (228, 228, 238)
    for y in range(0, h, block):
        for x in range(0, w, block):
            if (x // block + y // block) % 2:
                d.rectangle([x, y, x + block - 1, y + block - 1], fill=c)
    if len(_CHECKER_CACHE) > 3:
        _CHECKER_CACHE.clear()
    _CHECKER_CACHE[size] = img
    return img.copy()


def _rotate_image(img, ang):
    """按角度顺时针旋转；90 的倍数用无损 transpose，避免透明边与插值误差"""
    ang = int(ang) % 360
    ops = {90: Image.ROTATE_90, 180: Image.ROTATE_180, 270: Image.ROTATE_270}
    if ang in ops:
        return img.transpose(ops[ang])
    return img.rotate(-ang, expand=True, resample=Image.BICUBIC)


def _pil_to_pixmap(img):
    rgb = img if img.mode == "RGB" else _flatten_rgb(img)
    data = rgb.tobytes("raw", "RGB")
    qimg = QImage(data, rgb.width, rgb.height, rgb.width * 3, QImage.Format_RGB888).copy()
    return QPixmap.fromImage(qimg)


def _print_image(parent, path):
    """统一打印：优先 QPrinter 打印对话框，缺失时退回系统打印动词"""
    if QPrinter is None or QPrintDialog is None:
        try:
            starter = getattr(os, "startfile", None)
            if starter is None:
                raise OSError("当前系统不支持打印动词")
            starter(path, "print")
        except Exception as e:
            _error(parent, "打印失败", e, "当前系统不支持打印")
        return
    printer = QPrinter(QPrinter.HighResolution)
    dlg = QPrintDialog(printer, parent)
    dlg.setWindowTitle("打印图片")
    if dlg.exec() != QDialog.Accepted:
        return
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    img = reader.read()
    if img.isNull():
        QMessageBox.warning(parent, "打印失败", "图片无法解码")
        return
    painter = QPainter(printer)
    rect = painter.viewport()
    size = img.size()
    size.scale(rect.size(), Qt.KeepAspectRatio)
    painter.setViewport(rect.x(), rect.y(), size.width(), size.height())
    painter.setWindow(img.rect())
    painter.drawImage(0, 0, img)
    painter.end()
    log.info("已发送打印任务: %s", path)

class ImageStage(QWidget):
    """统一的图片展示舞台：自适应窗口、Ctrl+滚轮缩放、拖动平移、透明棋盘格"""
    wheelStep = Signal(int)

    def __init__(self, placeholder="", parent=None):
        super().__init__(parent)
        self._pm = None
        self._movie = None
        self._placeholder = placeholder
        self._fit = True
        self._zoom = 1.0
        self._offset = QPoint(0, 0)
        self._drag_from = None
        self._has_alpha = False
        self._checker = None
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    # ── 数据接口 ──
    def set_image(self, pm, has_alpha=False, placeholder=None):
        self.stop_movie()
        if placeholder is not None:
            self._placeholder = placeholder
        self._pm = pm
        self._has_alpha = bool(has_alpha)
        self._fit = True
        self._offset = QPoint(0, 0)
        self.update()

    def set_movie(self, movie):
        self.stop_movie()
        self._pm = None
        self._movie = movie
        self._fit = True
        self._offset = QPoint(0, 0)
        movie.frameChanged.connect(self.update)
        movie.start()
        self.update()

    def stop_movie(self):
        if self._movie is not None:
            try:
                self._movie.stop()
            except RuntimeError:
                pass
            self._movie = None

    def clear(self, placeholder=None):
        self.stop_movie()
        if placeholder is not None:
            self._placeholder = placeholder
        self._pm = None
        self.update()

    def current_pixmap(self):
        if self._movie is not None:
            return self._movie.currentPixmap()
        return self._pm

    # ── 主题与棋盘格 ──
    def _theme(self):
        app = QApplication.instance()
        return getattr(app, "_current_theme", "dark") if app else "dark"

    def _checker_brush(self):
        if self._checker is None:
            tile = QPixmap(16, 16)
            tile.fill(QColor("#FFFFFF"))
            p = QPainter(tile)
            c = QColor("#E4E4EE")
            p.fillRect(0, 0, 8, 8, c)
            p.fillRect(8, 8, 8, 8, c)
            p.end()
            self._checker = QBrush(tile)
        return self._checker

    def _scale(self, pm):
        if self._fit:
            return min(self.width() / max(pm.width(), 1),
                       self.height() / max(pm.height(), 1))
        return self._zoom

    def _clamp_offset(self, pm, s):
        w, h = int(pm.width() * s), int(pm.height() * s)
        lx = max(0, (w - self.width()) // 2 + 24)
        ly = max(0, (h - self.height()) // 2 + 24)
        self._offset.setX(max(-lx, min(lx, self._offset.x())))
        self._offset.setY(max(-ly, min(ly, self._offset.y())))

    def _rounded_path(self):
        path = QPainterPath()
        path.addRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 12, 12)
        return path

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        dark = self._theme() == "dark"
        bg = QColor("#101026") if dark else QColor("#FBFBFE")
        border = QColor(255, 255, 255, 26) if dark else QColor(0, 0, 0, 26)
        text = QColor(255, 255, 255, 110) if dark else QColor(0, 0, 0, 110)
        p.setPen(QPen(border, 1))
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 12, 12)

        pm = self.current_pixmap()
        if pm is None or pm.isNull():
            p.setPen(text)
            p.drawText(self.rect(), Qt.AlignCenter, self._placeholder)
            p.end()
            return

        s = self._scale(pm)
        w, h = max(1, int(pm.width() * s)), max(1, int(pm.height() * s))
        self._clamp_offset(pm, s)
        x = (self.width() - w) // 2 + self._offset.x()
        y = (self.height() - h) // 2 + self._offset.y()
        target = QRect(x, y, w, h)

        p.setClipPath(self._rounded_path())
        if self._has_alpha:
            p.fillRect(target, self._checker_brush())
        p.drawPixmap(target, pm)
        p.end()

    # ── 交互 ──
    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            pm = self.current_pixmap()
            if pm is None:
                return
            factor = 1.1 if e.angleDelta().y() > 0 else 1 / 1.1
            self._zoom = max(0.05, min(8.0, self._scale(pm) * factor))
            self._fit = False
            self.update()
            e.accept()
        else:
            if e.angleDelta().y():
                self.wheelStep.emit(-1 if e.angleDelta().y() > 0 else 1)
            e.accept()

    def mouseDoubleClickEvent(self, e):
        if self.current_pixmap() is None:
            return
        self._fit = not self._fit
        if not self._fit:
            self._zoom = 1.0
        self._offset = QPoint(0, 0)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and not self._fit:
            self._drag_from = e.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag_from is not None:
            p = e.position().toPoint()
            self._offset += p - self._drag_from
            self._drag_from = p
            self.update()

    def mouseReleaseEvent(self, e):
        self._drag_from = None
        self.unsetCursor()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._fit:
            self.update()


# ─── 浏览页 ───


def _natural_key(name):
    """自然排序：2.jpg 排在 10.jpg 之前"""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def _thumb_cache_path(path, size):
    try:
        mtime = int(os.path.getmtime(path))
    except OSError:
        mtime = 0
    key = hashlib.md5(f"{os.path.abspath(path)}|{mtime}|{size}".encode("utf-8")).hexdigest()
    return os.path.join(CACHE_DIR, "thumbs", key + ".png")


def _load_thumb(path, size):
    """缩略图：优先磁盘缓存，否则用 QImageReader 降采样解码后回写缓存"""
    cache = _thumb_cache_path(path, size)
    if os.path.exists(cache):
        img = QImage(cache)
        if not img.isNull():
            return img
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    src = reader.size()
    if src.isValid():
        reader.setScaledSize(src.scaled(QSize(size, size), Qt.KeepAspectRatio))
    img = reader.read()
    if img.isNull():
        return None
    try:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        img.save(cache, "PNG")
    except OSError:
        log.warning("缩略图缓存写入失败", exc_info=True)
    return img


class _ThumbSignals(QObject):
    ready = Signal(str, QImage)
    failed = Signal(str)


class _ThumbTask(QRunnable):
    """后台缩略图任务，避免进入目录时卡住 UI"""

    def __init__(self, path, size, signals):
        super().__init__()
        self.path = path
        self.size = size
        self.signals = signals

    def run(self):
        try:
            img = _load_thumb(self.path, self.size)
        except Exception:
            img = None
        if img is None:
            self.signals.failed.emit(self.path)
        else:
            self.signals.ready.emit(self.path, img)


class ViewerPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.current_folder = ""
        self._thumbs = {}
        self._items = {}
        self._pending = set()
        self._movie = None
        self._preview_pm = None
        self._grid = False
        self._last_filter = ""
        self._thumb_signals = _ThumbSignals()
        self._thumb_signals.ready.connect(self._on_thumb_ready)
        self._thumb_signals.failed.connect(self._on_thumb_failed)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(4)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        # 顶部按钮栏
        top = QHBoxLayout(); top.setSpacing(8)
        b1 = QPushButton("打开图片"); b1.setObjectName("TopBtn")
        b2 = QPushButton("打开文件夹"); b2.setObjectName("TopBtn")
        b3 = QPushButton("上一张"); b3.setObjectName("TopBtn")
        b4 = QPushButton("下一张"); b4.setObjectName("TopBtn")
        b5 = QPushButton("复制路径"); b5.setObjectName("TopBtn")
        b_print = QPushButton("打印"); b_print.setObjectName("TopBtn")
        self.view_btn = QPushButton("缩略图"); self.view_btn.setObjectName("TopBtn")
        self.view_btn.setCheckable(True)
        self.view_btn.setToolTip("在列表与缩略图墙之间切换")
        top.addWidget(b1); top.addWidget(b2); top.addWidget(b3); top.addWidget(b4)
        top.addWidget(b5); top.addWidget(b_print); top.addWidget(self.view_btn)
        top.addStretch()
        lay.addLayout(top)
        self.b_prev, self.b_next, self.b_copy, self.b_print = b3, b4, b5, b_print

        # 当前路径（面包屑）+ 排序 / 筛选 / 最近
        nav_row = QHBoxLayout(); nav_row.setSpacing(8)
        self.path_label = QLabel("未选择文件夹")
        self.path_label.setObjectName("SecondaryLabel")
        self.path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        nav_row.addWidget(self.path_label, 1)
        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["按名称", "按时间", "按大小"])
        self.sort_combo.setMaximumWidth(110)
        self.sort_combo.currentIndexChanged.connect(self._resort)
        nav_row.addWidget(self.sort_combo)
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("筛选文件名")
        self.filter_edit.setMaximumWidth(160)
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.textChanged.connect(self._apply_filter)
        nav_row.addWidget(self.filter_edit)
        self.recent_btn = QToolButton()
        self.recent_btn.setText("最近")
        self.recent_btn.setObjectName("TopBtn")
        self.recent_btn.setPopupMode(QToolButton.InstantPopup)
        self.recent_menu = QMenu(self.recent_btn)
        _style_menu(self.recent_menu)
        self.recent_btn.setMenu(self.recent_menu)
        nav_row.addWidget(self.recent_btn)
        lay.addLayout(nav_row)

        # 主体：左列表 + 右预览
        body = QHBoxLayout(); body.setSpacing(12)
        self.file_list = QListWidget(); self.file_list.setObjectName("FileList")
        self.file_list.setMaximumWidth(260)
        self.file_list.setIconSize(QSize(22, 22))
        self.file_list.setUniformItemSizes(True)
        self.file_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.file_list.customContextMenuRequested.connect(self._show_context_menu)
        body.addWidget(self.file_list)

        self.preview = ImageStage("打开一张图片开始浏览")
        body.addWidget(self.preview, stretch=1)
        lay.addLayout(body, stretch=1)

        # 底部信息栏
        self.info_label = QLabel("就绪")
        self.info_label.setObjectName("SecondaryLabel")
        lay.addWidget(self.info_label)

        # 信号
        b1.clicked.connect(self.open_files)
        b2.clicked.connect(self.open_folder)
        b3.clicked.connect(self.prev_image)
        b4.clicked.connect(self.next_image)
        b5.clicked.connect(self.copy_path)
        b_print.clicked.connect(self.print_image)
        self.view_btn.toggled.connect(self._toggle_view)
        self.preview.wheelStep.connect(self._step_image)
        self.file_list.currentItemChanged.connect(self.show_image)
        self.file_list.itemDoubleClicked.connect(self._on_item_double_click)
        for keys, fn in (("Left", self.prev_image), ("Right", self.next_image),
                         ("Space", self._toggle_fullscreen), ("Delete", self._delete_current)):
            sc = QShortcut(QKeySequence(keys), self)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)
        self._update_actions()

    def _toggle_fullscreen(self):
        win = self.window()
        if win.isFullScreen():
            win.showNormal()
        else:
            win.showFullScreen()

    def _delete_current(self):
        cur = self.file_list.currentItem()
        if cur is not None and cur.data(Qt.UserRole + 1) == "file":
            self._delete_item(cur)

    def _toggle_view(self, checked):
        """列表 / 缩略图墙切换"""
        self._grid = bool(checked)
        if self._grid:
            self.file_list.setViewMode(QListView.IconMode)
            self.file_list.setResizeMode(QListView.Adjust)
            self.file_list.setMovement(QListView.Static)
            self.file_list.setWrapping(True)
            self.file_list.setGridSize(QSize(140, 140))
            self.file_list.setIconSize(QSize(110, 110))
            self.file_list.setSpacing(4)
            self.file_list.setWordWrap(True)
            self.file_list.setMaximumWidth(16777215)
        else:
            self.file_list.setViewMode(QListView.ListMode)
            self.file_list.setWrapping(False)
            self.file_list.setIconSize(QSize(22, 22))
            self.file_list.setSpacing(0)
            self.file_list.setWordWrap(False)
            self.file_list.setMaximumWidth(260)
        thumb_size = 110 if self._grid else 22
        for path, item in self._items.items():
            pm = self._thumbs.get(path)
            if pm is not None:
                item.setIcon(QIcon(pm.scaled(thumb_size, thumb_size,
                                             Qt.KeepAspectRatio, Qt.SmoothTransformation)))

    def _placeholder_icon(self, size):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(128, 128, 128, 45))
        p.drawRoundedRect(0, 0, size, size, 8, 8)
        p.end()
        return QIcon(pm)

    def _on_thumb_ready(self, path, img):
        self._pending.discard(path)
        item = self._items.get(path)
        if item is None:
            return
        pm = QPixmap.fromImage(img)
        if pm.isNull():
            return
        self._thumbs[path] = pm
        size = 110 if self._grid else 22
        item.setIcon(QIcon(pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)))

    def _on_thumb_failed(self, path):
        self._pending.discard(path)

    def _request_thumb(self, path):
        if path in self._thumbs or path in self._pending:
            return
        self._pending.add(path)
        self._pool.start(_ThumbTask(path, 160, self._thumb_signals))

    def _fill_folder(self, d, select=None):
        """列出目录：返回上级 / 子文件夹 / 图片，并异步生成缩略图"""
        self.current_folder = d
        self.path_label.setText(d)
        self.path_label.setToolTip(d)
        self.file_list.clear()
        self._items.clear()
        self._thumbs.clear()
        self._pending.clear()
        try:
            names = sorted(os.listdir(d), key=_natural_key)
        except OSError as e:
            log.warning("读取目录失败: %s", d, exc_info=True)
            self.app.set_status(f"读取目录失败：{e}", "error")
            return 0
        dirs, imgs = [], []
        for n in names:
            fp = os.path.join(d, n)
            if os.path.isdir(fp):
                dirs.append(n)
            elif os.path.isfile(fp) and _is_image_file(fp):
                imgs.append(n)
        parent = os.path.dirname(os.path.normpath(d))
        if parent and parent != os.path.normpath(d):
            it = QListWidgetItem("返回上级")
            it.setData(Qt.UserRole, parent)
            it.setData(Qt.UserRole + 1, "up")
            it.setIcon(_svg_icon("up", TOKENS[self.app._current_theme]["text2"]))
            self.file_list.addItem(it)
        for n in dirs:
            fp = os.path.join(d, n)
            it = QListWidgetItem(n)
            it.setData(Qt.UserRole, fp)
            it.setData(Qt.UserRole + 1, "dir")
            it.setIcon(_svg_icon("folder", TOKENS[self.app._current_theme]["text2"]))
            self.file_list.addItem(it)
        icon_size = 110 if self._grid else 22
        for n in self._sort_names(imgs, d):
            fp = os.path.join(d, n)
            it = QListWidgetItem(n)
            it.setData(Qt.UserRole, fp)
            it.setData(Qt.UserRole + 1, "file")
            it.setIcon(self._placeholder_icon(icon_size))
            self.file_list.addItem(it)
            self._items[fp] = it
        for fp in self._items:
            self._request_thumb(fp)
        if select:
            it = self._items.get(select)
            if it is not None:
                self.file_list.setCurrentItem(it)
        elif imgs:
            self.file_list.setCurrentRow(self.file_list.count() - len(imgs))
        if not imgs:
            self.preview.clear("该文件夹中没有图片")
            self.info_label.setText("—")
        self._update_actions()
        self._remember_dir(d)
        self._refresh_recent()
        self._apply_filter(self.filter_edit.text())
        return len(imgs)

    def _sort_names(self, names, folder):
        """按当前排序方式排列文件名：0 名称 / 1 时间 / 2 大小"""
        mode = self.sort_combo.currentIndex() if hasattr(self, "sort_combo") else 0
        if mode == 0:
            return sorted(names, key=_natural_key)
        key_fn = os.path.getmtime if mode == 1 else os.path.getsize

        def _key(n):
            try:
                return key_fn(os.path.join(folder, n))
            except OSError:
                return 0
        return sorted(names, key=_key, reverse=True)

    def _resort(self, *args):
        """切换排序后重新加载当前目录，保留当前选中项"""
        if not self.current_folder:
            return
        cur = self.file_list.currentItem()
        sel = cur.data(Qt.UserRole) if cur is not None else None
        self._fill_folder(self.current_folder, select=sel)

    def _apply_filter(self, text):
        """文件名筛选：只隐藏图片项，文件夹与返回上级始终可见"""
        kw = (text or "").strip().lower()
        was_active = bool(self._last_filter)
        self._last_filter = kw
        for path, item in self._items.items():
            item.setHidden(bool(kw) and kw not in os.path.basename(path).lower())
        if kw:
            visible = sum(1 for i in self._items.values() if not i.isHidden())
            self.info_label.setText(f"筛选「{text.strip()}」：{visible} / {len(self._items)} 张")
        elif was_active:
            cur = self.file_list.currentItem()
            if cur is not None:
                self.show_image(cur, None)

    def _remember_dir(self, d):
        """记录最近打开的目录（最多 8 条），用于「最近」下拉"""
        if not d or not os.path.isdir(d):
            return
        try:
            s = QSettings(APP_ORG, APP_NAME)
            dirs = s.value("recent_dirs", []) or []
            if isinstance(dirs, str):
                dirs = [dirs]
            dirs = [x for x in dirs if x and os.path.isdir(x) and x != d]
            dirs.insert(0, d)
            s.setValue("recent_dirs", dirs[:8])
            s.setValue("last_dir", d)
        except Exception:
            log.warning("记录最近目录失败", exc_info=True)

    def _refresh_recent(self):
        """重建「最近」菜单"""
        self.recent_menu.clear()
        try:
            s = QSettings(APP_ORG, APP_NAME)
            dirs = s.value("recent_dirs", []) or []
            if isinstance(dirs, str):
                dirs = [dirs]
        except Exception:
            dirs = []
        dirs = [d for d in dirs if d and os.path.isdir(d)]
        if not dirs:
            act = QAction("暂无最近目录", self)
            act.setEnabled(False)
            self.recent_menu.addAction(act)
            return
        for d in dirs[:8]:
            act = QAction(d, self)
            act.triggered.connect(lambda _=False, path=d: self._open_recent(path))
            self.recent_menu.addAction(act)
        self.recent_menu.addSeparator()
        act_clear = QAction("清空最近记录", self)
        act_clear.triggered.connect(self._clear_recent)
        self.recent_menu.addAction(act_clear)

    def _open_recent(self, d):
        n = self._fill_folder(d)
        self.app.set_status(f"已打开：{d}，共 {n} 张图片")

    def _clear_recent(self):
        try:
            QSettings(APP_ORG, APP_NAME).setValue("recent_dirs", [])
        except Exception:
            log.warning("清空最近目录失败", exc_info=True)
        self._refresh_recent()
        self.app.set_status("已清空最近目录")

    def _update_actions(self):
        cur = self.file_list.currentItem()
        kind = cur.data(Qt.UserRole + 1) if cur is not None else None
        has_img = bool(self._items)
        self.b_prev.setEnabled(has_img)
        self.b_next.setEnabled(has_img)
        self.b_copy.setEnabled(cur is not None)
        self.b_print.setEnabled(kind == "file")

    def _on_item_double_click(self, item):
        """双击：文件夹/返回上级 进入；图片打开大图预览"""
        if item is None:
            return
        kind = item.data(Qt.UserRole + 1)
        path = item.data(Qt.UserRole)
        if kind in ("dir", "up"):
            n = self._fill_folder(path)
            self.app.set_status(f"已进入：{path}，共 {n} 张图片")
        else:
            self.show_image(item, None)

    def open_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "打开图片", self.current_folder, _file_filter())
        if files:
            folder = os.path.dirname(files[0])
            n = self._fill_folder(folder, select=files[0])
            self.app.set_status(f"已加载 {n} 张图片")

    def open_folder(self):
        d = QFileDialog.getExistingDirectory(self, "打开文件夹", self.current_folder)
        if d:
            n = self._fill_folder(d)
            if n > 0:
                self.app.set_status(f"已打开文件夹：{os.path.basename(d)}，共 {n} 张图片")
            else:
                self.app.set_status("该文件夹中没有图片")

    def show_image(self, cur, prev):
        self._update_actions()
        if cur is None:
            return
        kind = cur.data(Qt.UserRole + 1)
        path = cur.data(Qt.UserRole)
        if kind in ("dir", "up"):
            self.info_label.setText("双击进入该文件夹")
            return
        suffix = os.path.splitext(path)[1].lower()
        if suffix == ".gif":
            movie = QMovie(path)
            if movie.isValid():
                self.preview.set_movie(movie)
                self.info_label.setText(f"{os.path.basename(path)}  ·  GIF 动图")
                return
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        img = reader.read()
        if img.isNull():
            self.preview.clear("无法显示该图片（格式不支持或文件已损坏）")
            self.info_label.setText(f"{os.path.basename(path)}  ·  无法解码")
            self.app.set_status("图片解码失败", "error")
            return
        pm = QPixmap.fromImage(img)
        self.preview.set_image(pm, img.hasAlphaChannel(), "打开一张图片开始浏览")
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        self.info_label.setText(
            f"{os.path.basename(path)}  ·  {pm.width()}×{pm.height()}  ·  {_fmt_size(size)}")

    def _step_image(self, delta):
        """上/下一张：只在图片项之间移动，跳过文件夹"""
        n = self.file_list.count()
        if n == 0:
            return
        r = self.file_list.currentRow() + delta
        while 0 <= r < n:
            if self.file_list.item(r).data(Qt.UserRole + 1) == "file":
                self.file_list.setCurrentRow(r)
                return
            r += delta

    def prev_image(self):
        self._step_image(-1)

    def next_image(self):
        self._step_image(1)

    def copy_path(self):
        cur = self.file_list.currentItem()
        if cur:
            path = cur.data(Qt.UserRole)
            QApplication.clipboard().setText(path)
            self.app.set_status("已复制路径到剪贴板")
        else:
            self.app.set_status("请先选择一个文件", "warn")

    def print_image(self):
        cur = self.file_list.currentItem()
        if not cur or cur.data(Qt.UserRole + 1) != "file":
            self.app.set_status("请先选择一张图片", "warn")
            return
        _print_image(self, cur.data(Qt.UserRole))

    def _show_context_menu(self, pos: QPoint):
        item = self.file_list.itemAt(pos)
        if not item:
            return
        kind = item.data(Qt.UserRole + 1)
        if kind in ("dir", "up"):
            menu = QMenu(self)
            _style_menu(menu)
            act_enter = QAction("进入文件夹", self)
            act_copy_dir = QAction("复制路径", self)
            menu.addAction(act_enter)
            menu.addAction(act_copy_dir)
            act = menu.exec(self.file_list.mapToGlobal(pos))
            dpath = item.data(Qt.UserRole)
            if act == act_enter:
                n = self._fill_folder(dpath)
                self.app.set_status(f"已进入: {dpath}，共 {n} 张图片")
            elif act == act_copy_dir:
                QApplication.clipboard().setText(dpath)
                self.app.set_status("已复制路径到剪贴板")
            return
        menu = QMenu(self)
        _style_menu(menu)
        # 第一组：管理操作
        act_rename = QAction("重命名", self)
        act_delete = QAction("删除", self)
        menu.addAction(act_rename)
        menu.addAction(act_delete)
        menu.addSeparator()
        # 第二组：文件操作
        act_print = QAction("打印", self)
        act_copy = QAction("复制路径", self)
        act_open_folder = QAction("打开所在文件夹", self)
        menu.addAction(act_print)
        menu.addAction(act_copy)
        menu.addAction(act_open_folder)
        menu.addSeparator()
        # 第三组：跳转操作
        act_edit = QAction("编辑", self)
        act_compress = QAction("压缩", self)
        act_collage = QAction("添加到拼图", self)
        act_batch = QAction("添加到批处理", self)
        menu.addAction(act_edit)
        menu.addAction(act_compress)
        menu.addAction(act_collage)
        menu.addAction(act_batch)
        act = menu.exec(self.file_list.mapToGlobal(pos))
        path = item.data(Qt.UserRole)
        if act == act_edit:
            ep = self.app.page("EditPage")
            if ep is not None:
                ep._load(path)
            self.app.switch_page(3)
        elif act == act_compress:
            cpage = self.app.page("CompressPage")
            if cpage is not None and path not in cpage.files:
                cpage.files.append(path)
                it = QListWidgetItem(os.path.basename(path))
                it.setData(Qt.UserRole, path)
                cpage.file_list.addItem(it)
                cpage._update_size()
            self.app.switch_page(2)
        elif act == act_collage:
            cpage = self.app.page("CollagePage")
            if cpage is not None:
                it = QListWidgetItem(os.path.basename(path))
                it.setData(Qt.UserRole, path)
                cpage.img_list.addItem(it)
            self.app.switch_page(1)
        elif act == act_batch:
            bpage = self.app.page("BatchPage")
            if bpage is not None and not bpage.src_edit.text():
                bpage.src_edit.setText(os.path.dirname(path))
            self.app.switch_page(4)
        elif act == act_print:
            _print_image(self, path)
        elif act == act_copy:
            QApplication.clipboard().setText(path)
            self.app.set_status("已复制路径")
        elif act == act_open_folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))
        elif act == act_rename:
            self._rename_item(item)
        elif act == act_delete:
            self._delete_item(item)

    def _rename_item(self, item):
        old_path = item.data(Qt.UserRole)
        old_name = os.path.basename(old_path)
        new_name, ok = QInputDialog.getText(self, "重命名", "新文件名：", text=old_name)
        if not ok or not new_name or new_name == old_name:
            return
        if re.search(r'[<>:"/\\|?*]', new_name) or new_name.strip() != new_name:
            QMessageBox.warning(self, "重命名失败", "文件名包含非法字符或首尾空格")
            return
        old_ext = os.path.splitext(old_name)[1]
        if not os.path.splitext(new_name)[1]:
            new_name += old_ext
        elif os.path.splitext(new_name)[1].lower() != old_ext.lower():
            reply = QMessageBox.question(
                self, "确认", "新扩展名与原文件不同，可能导致无法打开。仍要继续？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply != QMessageBox.Yes:
                return
        new_path = os.path.join(os.path.dirname(old_path), new_name)
        if (os.path.normcase(new_path) != os.path.normcase(old_path)
                and os.path.exists(new_path)):
            QMessageBox.warning(self, "重命名失败", "同名文件已存在")
            return
        try:
            os.rename(old_path, new_path)
        except OSError as e:
            _error(self, "重命名失败", e, "文件可能被占用，或跨磁盘移动不被支持")
            return
        if item in self._items.values():
            self._items.pop(old_path, None)
            self._items[new_path] = item
        item.setText(new_name)
        item.setData(Qt.UserRole, new_path)
        if self.file_list.currentItem() is item:
            self.show_image(item, None)
        self.app.set_status(f"已重命名为：{new_name}", "success")

    def _delete_item(self, item):
        path = item.data(Qt.UserRole)
        name = os.path.basename(path)
        reply = QMessageBox.question(
            self, "删除", f"将「{name}」移入回收站？\n（可从回收站还原）",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply != QMessageBox.Yes:
            return
        if not _recycle_file(path):
            QMessageBox.warning(self, "删除失败", "无法移入回收站，请检查文件是否被占用")
            return
        self._items.pop(path, None)
        self._thumbs.pop(path, None)
        self.file_list.takeItem(self.file_list.row(item))
        if not self._items:
            self.preview.clear("该文件夹中没有图片")
        self._update_actions()
        self.app.set_status(f"已移入回收站：{name}", "success")

# ─── 拼图页 ───
class CollagePage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.images = []
        self.paths = []
        self.bg_color = "#FFFFFF"
        self.result_img = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        # 主体：左面板 + 右预览
        body = QHBoxLayout(); body.setSpacing(16)

        # 左面板
        left = QVBoxLayout(); left.setSpacing(12)
        # 布局选择
        lay_label = QLabel("选择布局"); lay_label.setObjectName("SectionLabel")
        left.addWidget(lay_label)
        self.layout_group = QButtonGroup(self)
        layout_grid = QGridLayout(); layout_grid.setSpacing(6)
        self.layout_var = "2张·横排"
        names = list(COLLAGE_LAYOUTS.keys())
        for idx, name in enumerate(names):
            row = idx // 2
            col = idx % 2
            thumb = self._make_layout_thumb(COLLAGE_LAYOUTS[name])
            rb = QRadioButton(name)
            rb.toggled.connect(lambda checked, n=name: self._on_layout_change(n) if checked else None)
            self.layout_group.addButton(rb)
            wrap = QHBoxLayout(); wrap.setSpacing(8); wrap.setContentsMargins(0, 0, 0, 0)
            wrap.addWidget(thumb)
            wrap.addWidget(rb)
            wrap_w = QWidget(); wrap_w.setLayout(wrap)
            layout_grid.addWidget(wrap_w, row, col)
            if idx == 0:
                rb.setChecked(True)
        left.addLayout(layout_grid)

        # 图片列表
        list_label = QLabel("图片列表"); list_label.setObjectName("SectionLabel")
        left.addWidget(list_label)
        self.img_list = QListWidget(); self.img_list.setObjectName("FileList")
        self.img_list.setMaximumHeight(200)
        self.img_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.img_list.setToolTip("可拖动调整顺序")
        left.addWidget(self.img_list)
        self.count_label = QLabel("已导入 0 张")
        self.count_label.setObjectName("SecondaryLabel")
        left.addWidget(self.count_label)

        # 列表按钮
        btn_row = QHBoxLayout(); btn_row.setSpacing(8)
        self.b_add = QPushButton("添加"); self.b_add.setObjectName("TopBtn")
        self.b_up = QPushButton("上移"); self.b_up.setObjectName("TopBtn")
        self.b_down = QPushButton("下移"); self.b_down.setObjectName("TopBtn")
        self.b_del = QPushButton("移除"); self.b_del.setObjectName("TopBtn")
        self.b_clear = QPushButton("清空"); self.b_clear.setObjectName("TopBtn")
        ink = TOKENS[self.app._current_theme]["text2"]
        self.b_up.setIcon(_svg_icon("up", ink))
        self.b_down.setIcon(_svg_icon("down", ink))
        self._page_icons = [(self.b_up, "up"), (self.b_down, "down")]
        for b in (self.b_add, self.b_up, self.b_down, self.b_del, self.b_clear):
            btn_row.addWidget(b)
        left.addLayout(btn_row)

        # 设置
        set_label = QLabel("拼图设置"); set_label.setObjectName("SectionLabel")
        left.addWidget(set_label)
        set_grid = QGridLayout(); set_grid.setSpacing(8)
        set_grid.setColumnStretch(1, 1)
        set_grid.addWidget(QLabel("间距"), 0, 0)
        self.spacing_slider = QSlider(Qt.Horizontal); self.spacing_slider.setRange(0, 50); self.spacing_slider.setValue(8)
        self.spacing_label = QLabel("8px")
        self.spacing_label.setMinimumWidth(42)
        self.spacing_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.spacing_slider.valueChanged.connect(lambda v: self.spacing_label.setText(f"{v}px"))
        set_grid.addWidget(self.spacing_slider, 0, 1)
        set_grid.addWidget(self.spacing_label, 0, 2)
        set_grid.addWidget(QLabel("圆角"), 1, 0)
        self.radius_slider = QSlider(Qt.Horizontal); self.radius_slider.setRange(0, 50); self.radius_slider.setValue(0)
        self.radius_label = QLabel("0px")
        self.radius_label.setMinimumWidth(42)
        self.radius_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.radius_slider.valueChanged.connect(lambda v: self.radius_label.setText(f"{v}px"))
        set_grid.addWidget(self.radius_slider, 1, 1)
        set_grid.addWidget(self.radius_label, 1, 2)
        set_grid.addWidget(QLabel("背景色"), 2, 0)
        self.bg_btn = QPushButton("白色"); self.bg_btn.setObjectName("TopBtn")
        self.bg_btn.clicked.connect(self._pick_bg)
        self._update_bg_btn()
        set_grid.addWidget(self.bg_btn, 2, 1, 1, 2)
        set_grid.addWidget(QLabel("导出质量"), 3, 0)
        self.quality_slider = QSlider(Qt.Horizontal); self.quality_slider.setRange(10, 100); self.quality_slider.setValue(95)
        self.quality_label = QLabel("95%")
        self.quality_label.setMinimumWidth(42)
        self.quality_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.quality_slider.valueChanged.connect(lambda v: self.quality_label.setText(f"{v}%"))
        set_grid.addWidget(self.quality_slider, 3, 1)
        set_grid.addWidget(self.quality_label, 3, 2)
        left.addLayout(set_grid)

        # 生成按钮
        gen_row = QHBoxLayout(); gen_row.setSpacing(8); gen_row.setContentsMargins(0, 0, 0, 8)
        self.b_gen = AnimatedButton("生成拼图"); self.b_gen.setObjectName("TopBtnPrimary")
        self.b_export = QPushButton("导出"); self.b_export.setObjectName("TopBtn")
        self.b_copy = QPushButton("复制到剪贴板"); self.b_copy.setObjectName("TopBtn")
        gen_row.addWidget(self.b_gen); gen_row.addWidget(self.b_export); gen_row.addWidget(self.b_copy)
        left.addLayout(gen_row)
        body.addLayout(left, stretch=2)

        # 右预览
        right = QVBoxLayout(); right.setSpacing(8)
        preview_label = QLabel("预览"); preview_label.setObjectName("SectionLabel")
        right.addWidget(preview_label)
        self.preview = ImageStage("添加图片后点击生成拼图预览")
        right.addWidget(self.preview, stretch=1)
        body.addLayout(right, stretch=3)
        lay.addLayout(body, stretch=1)

        # 信号
        self.b_add.clicked.connect(self._add_images)
        self.b_up.clicked.connect(self._move_up)
        self.b_down.clicked.connect(self._move_down)
        self.b_del.clicked.connect(self._remove_selected)
        self.b_clear.clicked.connect(self._clear_all)
        self.b_gen.clicked.connect(self._generate)
        self.b_export.clicked.connect(self._export)
        self.b_copy.clicked.connect(self._copy_clipboard)
        self.img_list.model().rowsMoved.connect(self._sync_order_from_list)
        self.img_list.currentRowChanged.connect(lambda _: self._update_buttons())
        self._update_buttons()
        self.load_settings()

    def load_settings(self):
        s = QSettings(APP_ORG, APP_NAME)
        try:
            self.spacing_slider.setValue(int(s.value("collage/spacing", 8)))
            self.radius_slider.setValue(int(s.value("collage/radius", 0)))
            self.quality_slider.setValue(int(s.value("collage/quality", 95)))
            bg = str(s.value("collage/bg", self.bg_color))
            if re.fullmatch(r"#[0-9A-Fa-f]{6}", bg):
                self.bg_color = bg
                self._update_bg_btn()
        except (TypeError, ValueError):
            log.warning("恢复拼图参数失败", exc_info=True)

    def save_settings(self):
        s = QSettings(APP_ORG, APP_NAME)
        s.setValue("collage/spacing", self.spacing_slider.value())
        s.setValue("collage/radius", self.radius_slider.value())
        s.setValue("collage/quality", self.quality_slider.value())
        s.setValue("collage/bg", self.bg_color)

    def _sync_order_from_list(self, *args):
        """拖拽排序后把列表顺序同步回内存数组"""
        order = [self.img_list.item(i).data(Qt.UserRole)
                 for i in range(self.img_list.count())]
        by_path = dict(zip(self.paths, self.images))
        self.paths = [p for p in order if p in by_path]
        self.images = [by_path[p] for p in self.paths]

    def _update_buttons(self):
        row = self.img_list.currentRow()
        n = self.img_list.count()
        self.b_up.setEnabled(row > 0)
        self.b_down.setEnabled(0 <= row < n - 1)
        self.b_del.setEnabled(row >= 0)
        self.b_clear.setEnabled(n > 0)
        self.b_export.setEnabled(self.result_img is not None)
        self.b_copy.setEnabled(self.result_img is not None)

    def _make_layout_thumb(self, cells):
        """布局示意图：与生成逻辑共用同一份单元格几何"""
        W, H = 48, 36
        pad = 2
        cols, rows = _layout_span(cells)
        cw = (W - pad * (cols + 1)) / cols
        ch = (H - pad * (rows + 1)) / rows
        thumb = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(thumb)
        for (x, y, w, h) in cells:
            x0 = pad + x * (cw + pad)
            y0 = pad + y * (ch + pad)
            x1 = x0 + w * cw + (w - 1) * pad
            y1 = y0 + h * ch + (h - 1) * pad
            draw.rounded_rectangle([x0, y0, x1, y1], 3, fill=(111, 111, 255, 150))
        data = thumb.tobytes("raw", "RGBA")
        qimg = QImage(data, W, H, W * 4, QImage.Format_RGBA8888).copy()
        lab = QLabel()
        lab.setPixmap(QPixmap.fromImage(qimg))
        lab.setFixedSize(W, H)
        return lab

    def _on_layout_change(self, name):
        self.layout_var = name
        cells = COLLAGE_LAYOUTS.get(name, [])
        self.app.set_status(f"当前布局需要 {len(cells)} 张，已添加 {len(self.images)} 张")

    def _add_images(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择图片", _last_dir(), _file_filter())
        self.add_paths(files)

    def add_paths(self, files):
        """供文件对话框与拖拽共用的导入入口"""
        added = 0
        errors = []
        for f in files:
            if not _is_image_file(f) or not os.path.isfile(f):
                continue
            if any(os.path.normcase(f) == os.path.normcase(p) for p in self.paths):
                continue
            try:
                img = _open_pil(f, "RGB")
            except Exception as e:
                errors.append(f"{os.path.basename(f)}：{e}")
                continue
            self.paths.append(f)
            self.images.append(img)
            it = QListWidgetItem(os.path.basename(f))
            it.setData(Qt.UserRole, f)
            self.img_list.addItem(it)
            added += 1
            _remember_last_dir(f)
        if added:
            self._on_layout_change(self.layout_var)
            self._update_count()
            self.img_list.setCurrentRow(self.img_list.count() - 1)
        if errors:
            QMessageBox.warning(self, "部分图片无法打开", "\n".join(errors[:8]))
        return added

    def _update_count(self):
        needed = len(COLLAGE_LAYOUTS.get(self.layout_var, []))
        self.count_label.setText(f"已导入 {len(self.images)} 张 · 当前布局需要 {needed} 张")
        self._update_buttons()

    def _move_up(self):
        row = self.img_list.currentRow()
        if row <= 0:
            return
        self.images[row], self.images[row - 1] = self.images[row - 1], self.images[row]
        self.paths[row], self.paths[row - 1] = self.paths[row - 1], self.paths[row]
        cur = self.img_list.takeItem(row)
        self.img_list.insertItem(row - 1, cur)
        self.img_list.setCurrentRow(row - 1)

    def _move_down(self):
        row = self.img_list.currentRow()
        if row < 0 or row >= self.img_list.count() - 1:
            return
        self.images[row], self.images[row + 1] = self.images[row + 1], self.images[row]
        self.paths[row], self.paths[row + 1] = self.paths[row + 1], self.paths[row]
        cur = self.img_list.takeItem(row)
        self.img_list.insertItem(row + 1, cur)
        self.img_list.setCurrentRow(row + 1)

    def _remove_selected(self):
        row = self.img_list.currentRow()
        if row < 0:
            return
        del self.images[row]
        del self.paths[row]
        self.img_list.takeItem(row)
        self._update_count()

    def _clear_all(self):
        self.images.clear()
        self.paths.clear()
        self.img_list.clear()
        self.result_img = None
        self.preview.clear("添加图片后点击生成拼图预览")
        self._update_count()

    def _pick_bg(self):
        color = QColorDialog.getColor(QColor(self.bg_color), self, "选择背景色")
        if color.isValid():
            self.bg_color = color.name()
            self._update_bg_btn()

    def _update_bg_btn(self):
        self.bg_btn.setText(self.bg_color.upper())
        text = "#222222" if _luminance(self.bg_color) > 150 else "#FFFFFF"
        self.bg_btn.setStyleSheet(
            f"background:{self.bg_color}; color:{text}; border-radius:8px;"
            " border:1px solid rgba(128,128,128,0.35);")

    def _generate(self):
        if len(self.images) < 2:
            QMessageBox.warning(self, "提示", "至少需要 2 张图片才能拼图")
            return
        cells = COLLAGE_LAYOUTS.get(self.layout_var, [])
        needed = len(cells)
        if len(self.images) < needed:
            self.app.set_status(f"该布局需要 {needed} 张，当前只有 {len(self.images)} 张", "warn")
            return
        spacing = self.spacing_slider.value()
        radius = self.radius_slider.value()
        imgs = self.images[:needed]
        max_w = max(img.width for img in imgs)
        max_h = max(img.height for img in imgs)
        cols, rows = _layout_span(cells)
        cw = cols * max_w + (cols - 1) * spacing
        ch = rows * max_h + (rows - 1) * spacing
        if max(cw, ch) > MAX_CANVAS_SIDE:  # 超大输出自动降采样，避免内存爆掉
            k = MAX_CANVAS_SIDE / max(cw, ch)
            max_w = max(1, int(max_w * k))
            max_h = max(1, int(max_h * k))
            cw = cols * max_w + (cols - 1) * spacing
            ch = rows * max_h + (rows - 1) * spacing
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            canvas = Image.new("RGB", (cw, ch), self.bg_color)
            for img, (cx, cy, wspan, hspan) in zip(imgs, cells):
                x = cx * (max_w + spacing)
                y = cy * (max_h + spacing)
                w = wspan * max_w + (wspan - 1) * spacing
                h = hspan * max_h + (hspan - 1) * spacing
                tile = _cover_crop(img, (w, h))
                if radius > 0:
                    mask = Image.new("L", (w, h), 0)
                    ImageDraw.Draw(mask).rounded_rectangle(
                        [0, 0, w - 1, h - 1], min(radius, min(w, h) // 2), fill=255)
                    canvas.paste(tile, (x, y), mask)
                else:
                    canvas.paste(tile, (x, y))
        finally:
            QApplication.restoreOverrideCursor()
        self.result_img = canvas
        self.preview.set_image(_pil_to_pixmap(canvas), False, "添加图片后点击生成拼图预览")
        self._update_buttons()
        self.app.set_status(f"拼图已生成：{canvas.width}×{canvas.height}", "success")

    def _export(self):
        if self.result_img is None:
            QMessageBox.warning(self, "提示", "请先生成拼图")
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出拼图", "collage.png",
                                              "PNG (*.png);;JPEG (*.jpg *.jpeg);;WebP (*.webp);;BMP (*.bmp)")
        if not path:
            return
        if not os.path.splitext(path)[1]:
            path += ".png"
        try:
            err = _validate_output(path, path, overwrite=True)
            if err:
                QMessageBox.warning(self, "导出失败", err)
                return
            _save_image(self.result_img, path, self.quality_slider.value())
            self.app.set_status(f"已导出：{path}", "success")
        except Exception as e:
            _error(self, "导出失败", e, "请检查目标路径与磁盘空间")

    def _copy_clipboard(self):
        """把生成的拼图复制到系统剪贴板"""
        if self.result_img is None:
            QMessageBox.warning(self, "提示", "请先生成拼图")
            return
        try:
            buf = io.BytesIO()
            self.result_img.save(buf, format="PNG")
            pm = QPixmap()
            pm.loadFromData(buf.getvalue(), "PNG")
            if pm.isNull():
                self.app.set_status("复制失败：图片转换异常")
                return
            QApplication.clipboard().setPixmap(pm)
            self.app.set_status("已复制到剪贴板")
        except Exception as e:
            self.app.set_status(f"复制失败: {e}")

# ─── 压缩页 ───
class _FuncWorker(QThread):
    """把耗时任务放到后台线程执行；任务函数通过 worker 的 progress/log 回报进度"""
    progress = Signal(int, int, str)
    log = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, func, parent=None):
        super().__init__(parent)
        self._func = func
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def is_cancelled(self):
        return self._cancel

    def run(self):
        try:
            self.done.emit(self._func(self))
        except Exception as e:
            log.exception("后台任务失败")
            self.failed.emit(str(e))


class CompressPage(QWidget):
    FMT_CHOICES = [("保持原格式", "keep"), ("统一 JPEG", ".jpg"), ("统一 WebP", ".webp")]

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.files = []
        self._worker = None
        self._busy = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        body = QHBoxLayout(); body.setSpacing(16)
        left = QVBoxLayout(); left.setSpacing(10)
        g_list = QGroupBox("待压缩文件")
        left.addWidget(g_list, 1)
        glay = QVBoxLayout(g_list); glay.setSpacing(8); glay.setContentsMargins(16, 20, 16, 16)
        self.file_list = QListWidget(); self.file_list.setObjectName("FileList")
        glay.addWidget(self.file_list, stretch=1)
        btn_row = QHBoxLayout(); btn_row.setSpacing(8)
        self.b_add = QPushButton("添加文件"); self.b_add.setObjectName("TopBtn")
        self.b_folder = QPushButton("添加文件夹"); self.b_folder.setObjectName("TopBtn")
        self.b_rm = QPushButton("移除"); self.b_rm.setObjectName("TopBtn")
        self.b_clr = QPushButton("清空"); self.b_clr.setObjectName("TopBtn")
        for b in (self.b_add, self.b_folder, self.b_rm, self.b_clr):
            btn_row.addWidget(b)
        btn_row.addStretch()
        glay.addLayout(btn_row)
        self.size_label = QLabel("共 0 个文件，总大小 0 B")
        self.size_label.setObjectName("SecondaryLabel")
        glay.addWidget(self.size_label)
        body.addLayout(left, stretch=1)

        right = QVBoxLayout(); right.setSpacing(14)
        g_quality = QGroupBox("压缩设置")
        qlay = QGridLayout(g_quality); qlay.setSpacing(10); qlay.setContentsMargins(16, 20, 16, 16)
        qlay.setColumnStretch(1, 1)
        qlay.addWidget(QLabel("输出格式"), 0, 0)
        self.fmt_combo = QComboBox()
        for label, _ in self.FMT_CHOICES:
            self.fmt_combo.addItem(label)
        qlay.addWidget(self.fmt_combo, 0, 1, 1, 2)
        qlay.addWidget(QLabel("JPEG 质量"), 1, 0)
        self.quality_slider = QSlider(Qt.Horizontal)
        self.quality_slider.setRange(10, 100)
        self.quality_slider.setValue(85)
        self.quality_label = QLabel("85%")
        self.quality_label.setMinimumWidth(42)
        self.quality_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        qlay.addWidget(self.quality_slider, 1, 1)
        qlay.addWidget(self.quality_label, 1, 2)
        self.quality_tip = QLabel("PNG 为无损压缩，质量参数仅对 JPEG / WebP 生效")
        self.quality_tip.setObjectName("HintLabel")
        self.quality_tip.setWordWrap(True)
        qlay.addWidget(self.quality_tip, 2, 0, 1, 3)
        self.resize_cb = QCheckBox("限制最大尺寸（长边超过则等比缩小）")
        self.max_dim = QSpinBox(); self.max_dim.setRange(200, 10000); self.max_dim.setValue(1920)
        self.max_dim.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.max_dim.setEnabled(False)
        self.resize_cb.toggled.connect(self.max_dim.setEnabled)
        qlay.addWidget(self.resize_cb, 3, 0, 1, 3)
        px_label = QLabel("px"); px_label.setObjectName("HintLabel")
        px_h = QHBoxLayout(); px_h.setSpacing(4)
        px_h.addWidget(self.max_dim); px_h.addWidget(px_label); px_h.addStretch()
        qlay.addLayout(px_h, 4, 0, 1, 3)
        tip = QLabel("例如原图 4000×3000，设 1920px 则等比缩为 1920×1440")
        tip.setObjectName("HintLabel")
        tip.setWordWrap(True)
        qlay.addWidget(tip, 5, 0, 1, 3)
        self.del_cb = QCheckBox("压缩后删除原图（移入回收站）")
        qlay.addWidget(self.del_cb, 6, 0, 1, 3)
        self.est_label = QLabel("估计压缩后大小：—")
        self.est_label.setObjectName("SecondaryLabel")
        self.est_label.setWordWrap(True)
        qlay.addWidget(self.est_label, 7, 0, 1, 3)
        right.addWidget(g_quality)

        g_out = QGroupBox("输出")
        olay = QVBoxLayout(g_out); olay.setSpacing(10); olay.setContentsMargins(16, 20, 16, 16)
        self.same_dir_rb = QRadioButton("输出到原文件目录（加后缀）")
        self.custom_rb = QRadioButton("输出到指定文件夹")
        self.same_dir_rb.setChecked(True)
        olay.addWidget(self.same_dir_rb)
        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.out_dir_edit = QLineEdit(); self.out_dir_edit.setReadOnly(True)
        self.out_dir_edit.setEnabled(False)
        b_browse = QPushButton("浏览"); b_browse.setObjectName("TopBtn")
        b_browse.clicked.connect(self._pick_out_dir)
        self.custom_rb.toggled.connect(self.out_dir_edit.setEnabled)
        self.custom_rb.toggled.connect(b_browse.setEnabled)
        dir_row.addWidget(self.custom_rb)
        dir_row.addWidget(self.out_dir_edit, 1)
        dir_row.addWidget(b_browse)
        olay.addLayout(dir_row)
        suf_row = QHBoxLayout()
        suf_row.setSpacing(8)
        suf_row.addWidget(QLabel("文件名后缀"))
        self.suffix_edit = QLineEdit("_compressed"); self.suffix_edit.setMaximumWidth(140)
        suf_row.addWidget(self.suffix_edit)
        self.suffix_hint = QLabel("输出到原目录时使用；留空表示覆盖原文件")
        self.suffix_hint.setObjectName("HintLabel")
        suf_row.addWidget(self.suffix_hint)
        suf_row.addStretch()
        olay.addLayout(suf_row)
        right.addWidget(g_out)

        b_row = QHBoxLayout(); b_row.setSpacing(8)
        self.b_preview = QPushButton("预览选中"); self.b_preview.setObjectName("TopBtn")
        self.b_start = AnimatedButton("开始压缩"); self.b_start.setObjectName("TopBtnPrimary")
        self.b_cancel = QPushButton("取消"); self.b_cancel.setObjectName("TopBtn")
        self.b_cancel.setEnabled(False)
        b_row.addWidget(self.b_preview); b_row.addWidget(self.b_start); b_row.addWidget(self.b_cancel)
        right.addLayout(b_row)
        self.progress = QProgressBar(); self.progress.setValue(0)
        right.addWidget(self.progress)
        right.addStretch()
        body.addLayout(right, stretch=1)
        lay.addLayout(body, stretch=1)

        self._est_timer = QTimer(self)
        self._est_timer.setSingleShot(True)
        self._est_timer.timeout.connect(self._refresh_estimate)

        self.b_add.clicked.connect(self._add_files)
        self.b_folder.clicked.connect(self._add_folder)
        self.b_rm.clicked.connect(self._remove_selected)
        self.b_clr.clicked.connect(self._clear_list)
        self.b_start.clicked.connect(self._compress)
        self.b_cancel.clicked.connect(self._cancel)
        self.b_preview.clicked.connect(self._preview_single)
        self.quality_slider.valueChanged.connect(lambda v: self.quality_label.setText(f"{v}%"))
        self.quality_slider.valueChanged.connect(lambda _: self._schedule_estimate())
        self.resize_cb.toggled.connect(lambda _: self._schedule_estimate())
        self.max_dim.valueChanged.connect(lambda _: self._schedule_estimate())
        self.load_settings()

    def load_settings(self):
        """恢复上次的压缩参数，避免每次重设"""
        s = QSettings(APP_ORG, APP_NAME)
        try:
            self.quality_slider.setValue(int(s.value("compress/quality", 85)))
            idx = int(s.value("compress/fmt", 0))
            self.fmt_combo.setCurrentIndex(max(0, min(self.fmt_combo.count() - 1, idx)))
            self.suffix_edit.setText(str(s.value("compress/suffix", "_compressed")))
            self.resize_cb.setChecked(str(s.value("compress/resize", "false")).lower() == "true")
            self.max_dim.setValue(int(s.value("compress/max_dim", 1920)))
            self.del_cb.setChecked(str(s.value("compress/del_orig", "false")).lower() == "true")
        except (TypeError, ValueError):
            log.warning("恢复压缩参数失败", exc_info=True)

    def save_settings(self):
        s = QSettings(APP_ORG, APP_NAME)
        s.setValue("compress/quality", self.quality_slider.value())
        s.setValue("compress/fmt", self.fmt_combo.currentIndex())
        s.setValue("compress/suffix", self.suffix_edit.text())
        s.setValue("compress/resize", self.resize_cb.isChecked())
        s.setValue("compress/max_dim", self.max_dim.value())
        s.setValue("compress/del_orig", self.del_cb.isChecked())

    def _add_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择图片", _last_dir(), _file_filter())
        added = 0
        for f in files:
            if not _is_image_file(f) or not os.path.isfile(f):
                continue
            if any(os.path.normcase(f) == os.path.normcase(p) for p in self.files):
                continue
            try:
                size = os.path.getsize(f)
            except OSError:
                continue
            self.files.append(f)
            it = QListWidgetItem(f"{os.path.basename(f)}  ({_fmt_size(size)})")
            it.setData(Qt.UserRole, f)
            self.file_list.addItem(it)
            added += 1
        if added:
            _remember_last_dir(self.files[-1])
            self._update_size()

    def _add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "选择文件夹", _last_dir())
        if not d:
            return
        _remember_last_dir(d)
        count = 0
        for root_dir, _, fns in os.walk(d):
            for fn in sorted(fns, key=_natural_key):
                fp = os.path.join(root_dir, fn)
                if not _is_image_file(fp):
                    continue
                if any(os.path.normcase(fp) == os.path.normcase(p) for p in self.files):
                    continue
                try:
                    size = os.path.getsize(fp)
                except OSError:
                    continue
                self.files.append(fp)
                it = QListWidgetItem(f"{os.path.relpath(fp, d)}  ({_fmt_size(size)})")
                it.setData(Qt.UserRole, fp)
                self.file_list.addItem(it)
                count += 1
        self._update_size()
        if count == 0:
            QMessageBox.information(self, "提示", "该文件夹中没有可压缩的图片")

    def _remove_selected(self):
        rows = sorted({self.file_list.row(i) for i in self.file_list.selectedItems()},
                      reverse=True)
        for row in rows:
            if 0 <= row < len(self.files):
                del self.files[row]
                self.file_list.takeItem(row)
        self._update_size()

    def _clear_list(self):
        self.files.clear()
        self.file_list.clear()
        self._update_size()

    def _update_size(self):
        total = 0
        for f in self.files:
            try:
                total += os.path.getsize(f)
            except OSError:
                pass
        self.size_label.setText(f"共 {len(self.files)} 个文件，总大小 {_fmt_size(total)}")
        self.b_rm.setEnabled(bool(self.files))
        self.b_clr.setEnabled(bool(self.files))
        self.b_start.setEnabled(bool(self.files) and not self._busy)
        self._schedule_estimate()

    def _target_ext(self, path):
        idx = max(0, self.fmt_combo.currentIndex())
        ext = self.FMT_CHOICES[idx][1]
        if ext != "keep":
            return ext
        cur = os.path.splitext(path)[1].lower()
        return cur if cur in SUPPORTED_WRITE else ".png"

    def _target_path(self, path, out_dir, suffix):
        stem, _ = os.path.splitext(os.path.basename(path))
        ext = self._target_ext(path)
        if out_dir:
            return os.path.join(out_dir, stem + ext)
        return os.path.join(os.path.dirname(path), f"{stem}{suffix}{ext}")

    def _schedule_estimate(self):
        self._est_timer.start(350)

    def _refresh_estimate(self):
        if not self.files:
            self.est_label.setText("估计压缩后大小：—")
            return
        try:
            src = self.files[0]
            img = _open_pil(src, "RGB")
            max_dim = self.max_dim.value() if self.resize_cb.isChecked() else None
            if max_dim:
                img.thumbnail((max_dim, max_dim), Image.LANCZOS)
            buf = io.BytesIO()
            ext = self._target_ext(src)
            fmt = "PNG" if ext == ".png" else ("WEBP" if ext == ".webp" else "JPEG")
            kw = {} if fmt == "PNG" else {"quality": self.quality_slider.value()}
            img.save(buf, format=fmt, **kw)
            ratio = buf.tell() / max(1, os.path.getsize(src))
            total = 0
            for f in self.files:
                try:
                    total += os.path.getsize(f)
                except OSError:
                    pass
            self.est_label.setText(
                f"估计压缩后大小：≈ {_fmt_size(int(total * ratio))}（按首张推算）")
        except Exception as e:
            self.est_label.setText(f"估计压缩后大小：—（{e}）")

    def _pick_out_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择输出文件夹")
        if d:
            self.out_dir_edit.setText(d)

    def _preview_single(self):
        row = self.file_list.currentRow()
        if row < 0 or row >= len(self.files):
            self.app.set_status("请先在列表中选择一个文件", "warn")
            return
        path = self.files[row]
        quality = self.quality_slider.value()
        max_dim = self.max_dim.value() if self.resize_cb.isChecked() else None
        try:
            original = _open_pil(path, "RGB")
            img = original.copy()
            if max_dim:
                img.thumbnail((max_dim, max_dim), Image.LANCZOS)
            buf = io.BytesIO()
            ext = self._target_ext(path)
            fmt = "PNG" if ext == ".png" else ("WEBP" if ext == ".webp" else "JPEG")
            kw = {} if fmt == "PNG" else {"quality": quality}
            img.save(buf, format=fmt, **kw)
            comp_size = buf.tell()
            buf.seek(0)
            compressed = Image.open(buf)
        except Exception as e:
            _error(self, "预览失败", e)
            return
        orig_size = os.path.getsize(path)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"压缩预览 — {os.path.basename(path)}")
        dlg.resize(900, 620)
        dl = QVBoxLayout(dlg); dl.setContentsMargins(16, 16, 16, 16); dl.setSpacing(10)
        split = QSplitter(Qt.Horizontal)
        left_w = QWidget(); ll = QVBoxLayout(left_w); ll.setContentsMargins(0, 0, 0, 0)
        li = ImageStage("原图"); li.set_image(_pil_to_pixmap(original))
        ll.addWidget(li, 1)
        lcap = QLabel(f"原图 · {original.width}×{original.height} · {_fmt_size(orig_size)}")
        lcap.setObjectName("SecondaryLabel"); lcap.setAlignment(Qt.AlignCenter)
        ll.addWidget(lcap)
        right_w = QWidget(); rl = QVBoxLayout(right_w); rl.setContentsMargins(0, 0, 0, 0)
        ri = ImageStage("压缩后"); ri.set_image(_pil_to_pixmap(compressed))
        rl.addWidget(ri, 1)
        rcap = QLabel(f"压缩后 · {compressed.width}×{compressed.height} · {_fmt_size(comp_size)}")
        rcap.setObjectName("SecondaryLabel"); rcap.setAlignment(Qt.AlignCenter)
        rl.addWidget(rcap)
        split.addWidget(left_w); split.addWidget(right_w)
        split.setSizes([450, 450])
        dl.addWidget(split, 1)
        saved = orig_size - comp_size
        pct = comp_size / orig_size * 100 if orig_size > 0 else 0
        fmt_name = {".png": "PNG", ".webp": "WebP"}.get(ext, "JPEG")
        info = QLabel(
            f"输出格式：{fmt_name} · 最大尺寸：{'≤' + str(max_dim) + 'px' if max_dim else '不限制'}"
            f" · 节省 {_fmt_size(max(0, saved))}（{100 - pct:.1f}%）")
        info.setObjectName("SecondaryLabel")
        info.setWordWrap(True)
        dl.addWidget(info)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(dlg.reject)
        box.accepted.connect(dlg.accept)
        dl.addWidget(box)
        dlg.exec()

    def _set_busy(self, busy):
        self._busy = busy
        for w in (self.b_add, self.b_folder, self.b_rm, self.b_clr,
                  self.b_preview, self.b_start):
            w.setEnabled(not busy)
        if not busy:
            self._update_size()
        self.b_cancel.setEnabled(busy)

    def _cancel(self):
        if self._worker is not None:
            self._worker.cancel()
            self.app.set_status("正在取消…", "warn")

    def _on_progress(self, i, total, name):
        self.progress.setMaximum(total)
        self.progress.setValue(i)
        self.app.set_status(f"正在压缩 {i}/{total}：{name}")

    def _compress(self):
        if self._busy or not self.files:
            return
        quality = self.quality_slider.value()
        max_dim = self.max_dim.value() if self.resize_cb.isChecked() else None
        suffix = self.suffix_edit.text().strip()
        del_orig = self.del_cb.isChecked()
        same_dir = self.same_dir_rb.isChecked()
        out_dir = "" if same_dir else self.out_dir_edit.text()
        if not same_dir and not out_dir:
            QMessageBox.warning(self, "提示", "请选择输出文件夹")
            return
        if same_dir and not suffix and del_orig:
            QMessageBox.warning(
                self, "设置冲突",
                "后缀为空时会覆盖原文件，无法同时删除原图。\n请填写后缀或取消勾选。")
            return
        plan = []
        conflicts = []
        for path in list(self.files):
            dst = self._target_path(path, out_dir, suffix)
            plan.append((path, dst))
            if os.path.exists(dst):
                conflicts.append(dst)
        if conflicts and not _confirm_overwrites(self, conflicts):
            return
        self.progress.setMaximum(len(plan))
        self.progress.setValue(0)
        self._set_busy(True)
        self.app.set_status(f"正在压缩 {len(plan)} 个文件…")
        self._worker = _FuncWorker(
            lambda w: self._compress_job(w, plan, quality, max_dim, del_orig))
        self._worker.progress.connect(self._on_progress)
        self._worker.done.connect(self._on_compress_done)
        self._worker.failed.connect(self._on_compress_failed)
        self._worker.start()

    def _compress_job(self, worker, plan, quality, max_dim, del_orig):
        ok = 0
        errors = []
        before_all = after_all = 0
        for i, (src, dst) in enumerate(plan):
            if worker.is_cancelled():
                break
            try:
                before = os.path.getsize(src)
                img = _open_pil(src, "RGB")
                if max_dim:
                    img.thumbnail((max_dim, max_dim), Image.LANCZOS)
                err = _validate_output(src, dst, overwrite=True)
                if err:
                    raise OSError(err)
                _save_image(img, dst, quality)
                after = os.path.getsize(dst)
                before_all += before
                after_all += after
                if del_orig and os.path.normcase(os.path.abspath(dst)) != \
                        os.path.normcase(os.path.abspath(src)):
                    _recycle_file(src)
                ok += 1
            except Exception as e:
                errors.append(f"{os.path.basename(src)}：{e}")
                worker.log.emit(f"✗ {os.path.basename(src)}：{e}")
            worker.progress.emit(i + 1, len(plan), os.path.basename(src))
        return {"ok": ok, "total": len(plan), "errors": errors,
                "before": before_all, "after": after_all,
                "cancelled": worker.is_cancelled()}

    def _on_compress_failed(self, msg):
        self._set_busy(False)
        _error(self, "压缩失败", RuntimeError(msg))

    def _on_compress_done(self, result):
        self._set_busy(False)
        if self._worker is not None:
            self._worker.wait(50)
            self._worker = None
        ok, total = result["ok"], result["total"]
        errors = result["errors"]
        head = "已取消" if result["cancelled"] else "压缩完成"
        msg = f"{head}：成功 {ok}/{total} 个"
        if result["before"]:
            pct = result["after"] / result["before"] * 100
            msg += f"\n{_fmt_size(result['before'])} → {_fmt_size(result['after'])}（{pct:.1f}%）"
        if errors:
            msg += "\n失败：\n" + "\n".join(errors[:5])
            QMessageBox.warning(self, head, msg)
        else:
            QMessageBox.information(self, head, msg)
        self.app.set_status(msg.splitlines()[0], "success" if not errors else "warn")
        self._update_size()

# ─── 编辑页 ───
# -*- coding: utf-8 -*-
# ─── 编辑页 ───
class CanvasLabel(QLabel):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(360, 280)
        self.setObjectName("CanvasLabel")
        self.dragging = False
        self.start_pos = None
        self.cur_pos = None
        self.persistent_rect = None
        self.preview_rotated = None

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.page.base is not None:
            p = e.position().toPoint()
            hit = self.page._hit_wm(p)
            if hit:
                self.page._sel_wm = hit
                self.page._wm_drag = (p.x() - hit["x"], p.y() - hit["y"])
                self.dragging = False
                self.update()
                return
            self.page._sel_wm = None
            if self.page.tool is not None:
                self.dragging = True
                self.start_pos = p
                self.cur_pos = p
                self.page._on_press(p)
                self.update()

    def mouseMoveEvent(self, e):
        if self.page._wm_drag is not None:
            p = e.position().toPoint()
            ox, oy = self.page._wm_drag
            if self.page._sel_wm:
                self.page._sel_wm["x"] = p.x() - ox
                self.page._sel_wm["y"] = p.y() - oy
                # 节流刷新
                if not hasattr(self.page, '_wm_drag_timer'):
                    self.page._wm_drag_timer = None
                if self.page._wm_drag_timer is None:
                    self.page._wm_drag_timer = self.page.startTimer(16)
            return
        if self.dragging:
            p = e.position().toPoint()
            if self.page.tool == "裁剪" and self.start_pos:
                ratio_text = self.page.crop_ratio.currentText()
                if ratio_text != "自由":
                    ratio_map = {"1:1": 1.0, "4:3": 4/3, "3:2": 3/2, "16:9": 16/9, "9:16": 9/16}
                    target_ratio = ratio_map.get(ratio_text, 0)
                    if target_ratio > 0:
                        dx = p.x() - self.start_pos.x()
                        dy = p.y() - self.start_pos.y()
                        aw = abs(dx)
                        ah = abs(dy)
                        if target_ratio >= 1:
                            if aw / max(ah, 1) > target_ratio:
                                dy = int(aw / target_ratio * (1 if dy >= 0 else -1))
                            else:
                                dx = int(ah * target_ratio * (1 if dx >= 0 else -1))
                        else:
                            if ah / max(aw, 1) > (1/target_ratio):
                                dx = int(ah * target_ratio * (1 if dx >= 0 else -1))
                            else:
                                dy = int(aw / target_ratio * (1 if dy >= 0 else -1))
                        p = QPoint(self.start_pos.x() + dx, self.start_pos.y() + dy)
            self.cur_pos = p
            self.page._on_move(self.cur_pos)
            self.update()

    def mouseReleaseEvent(self, e):
        if self.page._wm_drag is not None:
            self.page._wm_drag = None
            if hasattr(self.page, '_wm_drag_timer') and self.page._wm_drag_timer is not None:
                self.page.killTimer(self.page._wm_drag_timer)
                self.page._wm_drag_timer = None
            self.page._refresh()
            self.page._push_undo()
            self.update()
            return
        if e.button() == Qt.LeftButton and self.dragging:
            self.dragging = False
            if self.start_pos and self.cur_pos:
                self.page._on_release(self.start_pos, self.cur_pos)
                if self.page.tool == "裁剪":
                    self.persistent_rect = QRect(self.start_pos, self.cur_pos)
                else:
                    self.persistent_rect = None
            self.start_pos = None
            self.cur_pos = None
            self.update()

    def mouseDoubleClickEvent(self, e): pass

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.dragging and self.start_pos and self.cur_pos:
            t = self.page.tool
            painter = QPainter(self)
            pen = QPen(QColor(111, 111, 255), 2, Qt.DashLine)
            painter.setPen(pen)
            if t == "直线":
                painter.drawLine(self.start_pos, self.cur_pos)
            elif t == "箭头":
                import math
                painter.drawLine(self.start_pos, self.cur_pos)
                dx = self.cur_pos.x()-self.start_pos.x()
                dy = self.cur_pos.y()-self.start_pos.y()
                ang = math.atan2(dy, dx); al = 14
                a1 = ang + math.radians(150); a2 = ang - math.radians(150)
                p3 = QPointF(self.cur_pos.x()+al*math.cos(a1), self.cur_pos.y()+al*math.sin(a1))
                p4 = QPointF(self.cur_pos.x()+al*math.cos(a2), self.cur_pos.y()+al*math.sin(a2))
                painter.setBrush(QBrush(QColor(111, 111, 255)))
                painter.drawPolygon(QPolygonF([QPointF(self.cur_pos), p3, p4]))
            elif t == "画圈":
                painter.drawEllipse(QRect(self.start_pos, self.cur_pos).normalized())
            else:
                painter.drawRect(QRect(self.start_pos, self.cur_pos))
            painter.end()
        elif self.persistent_rect is not None:
            painter = QPainter(self)
            pen = QPen(QColor(111, 111, 255), 2, Qt.DashLine)
            painter.setPen(pen)
            painter.drawRect(self.persistent_rect)
            painter.end()
        elif self.page._sel_wm is not None:
            wm = self.page._sel_wm
            if hasattr(self.page, '_disp_scale'):
                s = self.page._disp_scale
                ox, oy = self.page._disp_off
                rx = wm["x"] * s + ox
                ry = wm["y"] * s + oy
                rw = wm["img"].width * s
                rh = wm["img"].height * s
                painter = QPainter(self)
                pen = QPen(QColor(111, 111, 255), 2, Qt.DashLine)
                painter.setPen(pen)
                painter.drawRect(QRectF(rx-4, ry-4, rw+8, rh+8))
                painter.end()


class CollapsibleGroupBox(QWidget):
    """可折叠的分组框"""
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self._title = title
        lay = QVBoxLayout(self); lay.setContentsMargins(0,0,0,0); lay.setSpacing(0)
        self.btn = QPushButton("▼ " + title)
        self.btn.setObjectName("CollapsibleBtn")
        self.btn.setCheckable(True)
        self.btn.clicked.connect(self.toggle)
        lay.addWidget(self.btn)
        self.content = QWidget()
        self.content.setObjectName("CollapsibleContent")
        self.content_lay = QVBoxLayout(self.content); self.content_lay.setContentsMargins(0,8,0,4); self.content_lay.setSpacing(6)
        lay.addWidget(self.content)
        self._collapsed = False
        self.btn.setChecked(True)

    def toggle(self):
        self.set_collapsed(not self._collapsed)

    def set_collapsed(self, collapsed):
        self._collapsed = bool(collapsed)
        self.content.setVisible(not self._collapsed)
        self.btn.setChecked(not self._collapsed)
        self.btn.setText(("▶ " if self._collapsed else "▼ ") + self._title)

    def addWidget(self, w):
        self.content_lay.addWidget(w)

    def addLayout(self, l):
        self.content_lay.addLayout(l)


class EditPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.base = None
        self.original = None
        self.file_path = None
        self.undo_stack = []
        self.redo_stack = []
        self.tool = None
        self.draw_color = "#FF0000"
        self.wm_items = []
        self._pending_crop = None
        self._rembg_session = None
        self._mask_model_path = ""
        self._sel_wm = None
        self._wm_drag = None
        self._wm_drag_timer = None
        self.twm_color = "#FFFFFF"
        # 证件照换背景：默认标准蓝，上次选择优先
        saved_bg = str(QSettings(APP_ORG, APP_NAME).value("edit/id_bg", ""))
        self.id_bg_color = saved_bg if re.fullmatch(r"#[0-9A-Fa-f]{6}", saved_bg) else "#438EDB"
        self.id_chip_buttons = []
        self._disp_cache = None      # 降采样底图缓存：(版本, 画布尺寸, PIL 图)
        self._base_ver = 0
        self._preview_override = None
        self._rotate_snapshot = None
        self._ai_busy = False
        self.wm_rot = 0
        self._wm_img_path = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        top = QHBoxLayout(); top.setSpacing(8)
        b_open = QPushButton("打开图片"); b_open.setObjectName("TopBtn")
        b_save = AnimatedButton("保存"); b_save.setObjectName("TopBtnPrimary")
        b_undo = QPushButton("撤销"); b_undo.setObjectName("TopBtn")
        b_redo = QPushButton("重做"); b_redo.setObjectName("TopBtn")
        b_reset = QPushButton("重置"); b_reset.setObjectName("TopBtn")
        b_copy = QPushButton("复制到剪贴板"); b_copy.setObjectName("TopBtn")
        top.addWidget(b_open); top.addWidget(b_save); top.addWidget(b_copy)
        top.addWidget(b_undo); top.addWidget(b_redo); top.addWidget(b_reset)
        top.addStretch()
        self.info_label = QLabel("未打开图片")
        self.info_label.setObjectName("InfoLabel")
        top.addWidget(self.info_label)
        lay.addLayout(top)
        self.b_undo, self.b_redo = b_undo, b_redo

        body = QHBoxLayout(); body.setSpacing(12)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumWidth(300); self.scroll.setMaximumWidth(360)
        self.scroll.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.viewport().setAutoFillBackground(False)
        panel = QWidget()
        panel.setAutoFillBackground(False)
        pl = QVBoxLayout(panel); pl.setSpacing(12); pl.setContentsMargins(0,0,0,0)

        g_tool = CollapsibleGroupBox("标注工具")
        tl = QGridLayout(); g_tool.content_lay.addLayout(tl); tl.setSpacing(6); tl.setContentsMargins(16,20,16,16)
        self.tool_group = QButtonGroup(self)
        for i, t in enumerate(["打码", "矩形框", "箭头", "直线", "画圈"]):
            rb = QRadioButton(t)
            rb.toggled.connect(lambda checked, x=t: checked and self._on_tool_toggle(x))
            self.tool_group.addButton(rb)
            tl.addWidget(rb, i // 3, i % 3)
        tl.addWidget(QLabel("颜色:"), 2, 0)
        self.color_btn = QPushButton(""); self.color_btn.setFixedSize(40, 28)
        self.color_btn.setObjectName("ColorBtn")
        self.color_btn.clicked.connect(self._pick_color)
        self.color_btn.setStyleSheet(f"background:{self.draw_color}; border-radius:10px; border:1px solid rgba(128,128,128,0.3);")
        tl.addWidget(self.color_btn, 2, 1, 1, 2)
        tl.addWidget(QLabel("粗细:"), 3, 0)
        self.width_slider = QSlider(Qt.Horizontal); self.width_slider.setRange(1, 20); self.width_slider.setValue(3)
        tl.addWidget(self.width_slider, 3, 1, 1, 2)
        tl.addWidget(QLabel("打码强度:"), 4, 0)
        self.mosaic_slider = QSlider(Qt.Horizontal); self.mosaic_slider.setRange(4, 64); self.mosaic_slider.setValue(16)
        tl.addWidget(self.mosaic_slider, 4, 1, 1, 2)
        pl.addWidget(g_tool)

        g_crop = CollapsibleGroupBox("裁剪")
        cl = QGridLayout(); g_crop.content_lay.addLayout(cl); cl.setSpacing(8); cl.setContentsMargins(16,20,16,16)
        rb_crop = QRadioButton("裁剪工具")
        rb_crop.toggled.connect(lambda checked: checked and setattr(self, 'tool', '裁剪'))
        self.tool_group.addButton(rb_crop)
        cl.addWidget(rb_crop, 0, 0)
        cl.addWidget(QLabel("锁定比例:"), 0, 1)
        self.crop_ratio = QComboBox(); self.crop_ratio.addItems(["自由", "1:1", "4:3", "3:2", "16:9", "9:16"])
        cl.addWidget(self.crop_ratio, 0, 2)
        self.crop_info = QLabel("选「裁剪工具」后在图上拖动，点应用裁剪")
        self.crop_info.setObjectName("SecondaryLabel"); self.crop_info.setWordWrap(True)
        cl.addWidget(self.crop_info, 1, 0, 1, 3)
        b_do_crop = AnimatedButton("应用裁剪"); b_do_crop.setObjectName("TopBtnPrimary")
        b_do_crop.clicked.connect(self._do_crop)
        cl.addWidget(b_do_crop, 2, 0, 1, 3)
        pl.addWidget(g_crop)

        g_rot = CollapsibleGroupBox("旋转 / 翻转")
        rl = QGridLayout(); g_rot.content_lay.addLayout(rl); rl.setSpacing(8); rl.setContentsMargins(16,20,16,16)
        rl.setColumnStretch(1, 1)
        rl.addWidget(QLabel("角度:"), 0, 0)
        self.angle_spin = QSpinBox(); self.angle_spin.setRange(-360, 360)
        self.angle_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        rl.addWidget(self.angle_spin, 0, 1)
        deg_label = QLabel("°"); deg_label.setObjectName("HintLabel")
        rl.addWidget(deg_label, 0, 2)
        self.angle_slider = QSlider(Qt.Horizontal); self.angle_slider.setRange(-360, 360)
        self.angle_slider.valueChanged.connect(self.angle_spin.setValue)
        self.angle_slider.sliderPressed.connect(self._begin_rotate_preview)
        self.angle_slider.valueChanged.connect(self._preview_rotate)
        self.angle_slider.sliderReleased.connect(self._apply_rotate)
        self.angle_spin.valueChanged.connect(self.angle_slider.setValue)
        rl.addWidget(self.angle_slider, 1, 0, 1, 2)
        rl.addWidget(QLabel("拖动滑块预览，松手应用"), 2, 0, 1, 2)
        b_row = QHBoxLayout(); b_row.setSpacing(6)
        for txt, ang in [("左90", 90), ("右90", -90), ("180", 180)]:
            b = QPushButton(txt); b.setObjectName("TopBtn")
            b.clicked.connect(lambda checked, a=ang: self._quick_rotate(a))
            b_row.addWidget(b)
        rl.addLayout(b_row, 3, 0, 1, 2)
        f_row = QHBoxLayout(); f_row.setSpacing(6)
        b_fh = QPushButton("水平翻转"); b_fh.setObjectName("TopBtn")
        b_fv = QPushButton("垂直翻转"); b_fv.setObjectName("TopBtn")
        b_fh.clicked.connect(lambda: self._flip("h")); b_fv.clicked.connect(lambda: self._flip("v"))
        f_row.addWidget(b_fh); f_row.addWidget(b_fv)
        rl.addLayout(f_row, 4, 0, 1, 2)
        pl.addWidget(g_rot)

        g_adj = CollapsibleGroupBox("调整")
        al = QGridLayout(); g_adj.content_lay.addLayout(al); al.setSpacing(8); al.setContentsMargins(16,20,16,16)
        al.setColumnStretch(1, 1)
        self.sliders = {}
        for i, (name, lo, hi, val) in enumerate([
            ("亮度", 20, 200, 100), ("对比度", 20, 250, 100),
            ("饱和度", 0, 250, 100), ("锐度", 0, 300, 100)]):
            al.addWidget(QLabel(name), i, 0)
            sl = QSlider(Qt.Horizontal); sl.setRange(lo, hi); sl.setValue(val)
            lb = QLabel(f"{val}%")
            sl.valueChanged.connect(lambda v, l=lb: l.setText(f"{v}%"))
            al.addWidget(sl, i, 1); al.addWidget(lb, i, 2)
            self.sliders[name] = (sl, lb)
        b_apply = AnimatedButton("应用调整"); b_apply.setObjectName("TopBtnPrimary")
        b_apply.clicked.connect(self._apply_adjust)
        al.addWidget(b_apply, 4, 0, 1, 3)
        pl.addWidget(g_adj)

        g_eff = CollapsibleGroupBox("效果")
        el = QGridLayout(); g_eff.content_lay.addLayout(el); el.setSpacing(6); el.setContentsMargins(16,20,16,16)
        el.setColumnStretch(0, 1); el.setColumnStretch(1, 1)
        for i, (txt, key) in enumerate([("灰度","gray"),("反色","invert"),("模糊","blur"),("锐化","sharpen")]):
            b = QPushButton(txt); b.setObjectName("TopBtn")
            b.clicked.connect(lambda checked, k=key: self._apply_effect(k))
            el.addWidget(b, i // 2, i % 2)
        b_aibg = AnimatedButton("AI 去背景"); b_aibg.setObjectName("TopBtnPrimary")
        b_aibg.clicked.connect(self._remove_bg)
        el.addWidget(b_aibg, 2, 0, 1, 2)
        pl.addWidget(g_eff)

        g_id = CollapsibleGroupBox("证件照换背景")
        il = QGridLayout(); g_id.content_lay.addLayout(il); il.setSpacing(8); il.setContentsMargins(16,20,16,16)
        il.setColumnStretch(1, 1)
        il.addWidget(QLabel("底色:"), 0, 0)
        id_row = QHBoxLayout(); id_row.setSpacing(8)
        for name, hexc in ID_BG_PRESETS:
            b = QPushButton(name)
            b.setMinimumSize(58, 30); b.setMaximumHeight(30)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.clicked.connect(lambda _, c=hexc, btn=b: self._pick_id_preset(c, btn))
            self.id_chip_buttons.append((b, hexc))
            id_row.addWidget(b)
        self.id_custom_chip = QPushButton("自定义")
        self.id_custom_chip.setMinimumSize(58, 30); self.id_custom_chip.setMaximumHeight(30)
        self.id_custom_chip.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.id_custom_chip.clicked.connect(self._pick_id_custom)
        id_row.addWidget(self.id_custom_chip)
        id_row.addStretch()
        il.addLayout(id_row, 0, 1, 1, 2)
        id_note = QLabel("AI 自动识别人物，把纯色底证件照换成所选底色，适合白 / 蓝 / 红底互转")
        id_note.setObjectName("SecondaryLabel"); id_note.setWordWrap(True)
        il.addWidget(id_note, 1, 0, 1, 3)
        size_row = QHBoxLayout(); size_row.setSpacing(8)
        size_row.addWidget(QLabel("输出尺寸"))
        self.id_size_combo = QComboBox()
        self.id_size_combo.addItem("原始尺寸")
        for _name in PHOTO_SIZES:
            self.id_size_combo.addItem(_name)
        self.id_size_combo.setToolTip("按证件照标准尺寸等比裁切输出（300dpi 像素）")
        size_row.addWidget(self.id_size_combo, 1)
        il.addLayout(size_row, 2, 0, 1, 3)
        b_idbg = AnimatedButton("一键换背景"); b_idbg.setObjectName("TopBtnPrimary")
        b_idbg.clicked.connect(self._change_id_bg)
        il.addWidget(b_idbg, 3, 0, 1, 3)
        self._refresh_id_chips()
        pl.addWidget(g_id)

        g_twm = CollapsibleGroupBox("文字水印")
        tl2 = QGridLayout(); g_twm.content_lay.addLayout(tl2); tl2.setSpacing(6); tl2.setContentsMargins(16,20,16,16)
        tl2.setColumnStretch(1, 1)
        tl2.setColumnStretch(3, 1)
        tl2.addWidget(QLabel("文字"), 0, 0)
        self.twm_text = QLineEdit("拾光")
        self.twm_text.setPlaceholderText("水印文字")
        tl2.addWidget(self.twm_text, 0, 1, 1, 3)
        tl2.addWidget(QLabel("字号"), 1, 0)
        self.twm_size = QSpinBox()
        self.twm_size.setRange(1, 30)
        self.twm_size.setValue(5)
        self.twm_size.setSuffix(" %")
        self.twm_size.setToolTip("按图片短边百分比计算，保证大图小图观感一致")
        tl2.addWidget(self.twm_size, 1, 1)
        size_hint = QLabel("按短边百分比")
        size_hint.setObjectName("HintLabel")
        tl2.addWidget(size_hint, 1, 2, 1, 2)
        tl2.addWidget(QLabel("颜色"), 2, 0)
        self.twm_color_btn = QPushButton(""); self.twm_color_btn.setFixedSize(40, 28)
        self.twm_color_btn.setObjectName("ColorBtn")
        self.twm_color_btn.clicked.connect(self._pick_twm_color)
        self.twm_color_btn.setStyleSheet(f"background:{self.twm_color}; border-radius:10px; border:1px solid rgba(128,128,128,0.3);")
        tl2.addWidget(self.twm_color_btn, 2, 1)
        tl2.addWidget(QLabel("不透明度"), 2, 2)
        self.twm_alpha = QSlider(Qt.Horizontal); self.twm_alpha.setRange(5, 100); self.twm_alpha.setValue(60)
        tl2.addWidget(self.twm_alpha, 2, 3)
        tl2.addWidget(QLabel("旋转"), 3, 0)
        self.twm_rot_slider = QSlider(Qt.Horizontal)
        self.twm_rot_slider.setRange(-90, 90)
        self.twm_rot_slider.setValue(0)
        tl2.addWidget(self.twm_rot_slider, 3, 1, 1, 2)
        self.twm_rot_label = QLabel("0°")
        self.twm_rot_label.setObjectName("HintLabel")
        tl2.addWidget(self.twm_rot_label, 3, 3)
        b_twm = AnimatedButton("添加文字水印"); b_twm.setObjectName("TopBtnPrimary")
        b_twm.clicked.connect(self._add_text_wm)
        tl2.addWidget(b_twm, 4, 0, 1, 4)
        pl.addWidget(g_twm)

        g_iwm = CollapsibleGroupBox("图片水印")
        il = QGridLayout(); g_iwm.content_lay.addLayout(il); il.setSpacing(6); il.setContentsMargins(16,20,16,16)
        il.setColumnStretch(1, 1)
        b_iwm_pick = QPushButton("选择水印图"); b_iwm_pick.setObjectName("TopBtn")
        b_iwm_pick.clicked.connect(self._pick_wm_img)
        il.addWidget(b_iwm_pick, 0, 0)
        self.iwm_name = QLabel("未选择"); self.iwm_name.setObjectName("SecondaryLabel")
        il.addWidget(self.iwm_name, 0, 1, 1, 2)
        il.addWidget(QLabel("透明度:"), 1, 0)
        self.iwm_alpha = QSlider(Qt.Horizontal); self.iwm_alpha.setRange(10, 100); self.iwm_alpha.setValue(50)
        il.addWidget(self.iwm_alpha, 1, 1, 1, 2)
        il.addWidget(QLabel("缩放:"), 2, 0)
        self.iwm_scale = QSlider(Qt.Horizontal); self.iwm_scale.setRange(10, 200); self.iwm_scale.setValue(100)
        il.addWidget(self.iwm_scale, 2, 1, 1, 2)
        self.twm_size.valueChanged.connect(lambda: self._update_sel_wm())
        self.twm_alpha.valueChanged.connect(lambda: self._update_sel_wm())
        self.twm_rot_slider.valueChanged.connect(self._on_wm_rot_change)
        self.iwm_alpha.valueChanged.connect(lambda: self._update_sel_wm())
        self.iwm_scale.valueChanged.connect(lambda: self._update_sel_wm())
        b_iwm = AnimatedButton("添加图片水印"); b_iwm.setObjectName("TopBtnPrimary")
        b_iwm.clicked.connect(self._add_img_wm)
        il.addWidget(b_iwm, 3, 0, 1, 2)
        b_del_wm = QPushButton("删除水印"); b_del_wm.setObjectName("TopBtn")
        b_del_wm.clicked.connect(self._del_selected_wm)
        il.addWidget(b_del_wm, 3, 2)
        pl.addWidget(g_iwm)
        # 默认收起低频分组，减少首屏视觉噪音（裁剪与证件照保持展开）
        for g in (g_tool, g_eff, g_twm, g_iwm):
            g.set_collapsed(True)
        pl.addStretch()
        self.scroll.setWidget(panel)
        body.addWidget(self.scroll)

        self.canvas = CanvasLabel(self)
        body.addWidget(self.canvas, stretch=1)
        lay.addLayout(body, stretch=1)

        b_open.clicked.connect(self._open)
        b_save.clicked.connect(self._save)
        b_copy.clicked.connect(self._copy_clipboard)
        b_undo.clicked.connect(self._undo)
        b_redo.clicked.connect(self._redo)
        b_reset.clicked.connect(self._reset)
        self._update_undo_buttons()
        self._sc_cancel = QShortcut(QKeySequence("Esc"), self)
        self._sc_cancel.setContext(Qt.WidgetWithChildrenShortcut)
        self._sc_cancel.activated.connect(self._cancel_ai)

    def _open(self):
        path, _ = QFileDialog.getOpenFileName(self, "打开图片", _last_dir(), _file_filter())
        if path:
            self._load(path)

    def _load(self, path):
        try:
            img = _open_pil(path, "RGBA")
        except Exception as e:
            _error(self, "无法打开图片", e, "文件可能已损坏，或尺寸超过限制")
            return
        self.file_path = path
        _remember_last_dir(path)
        self.original = img.copy()
        self.base = img.copy()
        self.wm_items = []
        self._sel_wm = None
        self._pending_crop = None
        self._preview_override = None
        self._rotate_snapshot = None
        self._base_ver += 1
        self._disp_cache = None
        self.canvas.persistent_rect = None
        self.tool = None
        for rb in self.tool_group.buttons():
            rb.blockSignals(True)
            rb.setChecked(False)
            rb.blockSignals(False)
        self.angle_slider.blockSignals(True)
        self.angle_slider.setValue(0)
        self.angle_slider.blockSignals(False)
        self.angle_spin.blockSignals(True)
        self.angle_spin.setValue(0)
        self.angle_spin.blockSignals(False)
        for sl, lb in self.sliders.values():
            sl.blockSignals(True)
            sl.setValue(100)
            sl.blockSignals(False)
            lb.setText("100%")
        self.twm_size.setValue(5)
        self.twm_alpha.setValue(60)
        self.twm_rot_slider.setValue(0)
        self.crop_info.setText("选「裁剪工具」后在图上拖动，点应用裁剪")
        self.undo_stack = [self._snapshot()]
        self.redo_stack = []
        self._update_undo_buttons()
        self._refresh()
        self.info_label.setText(f"{os.path.basename(path)}  {img.width}×{img.height}")
        self.app.set_status(f"已打开：{os.path.basename(path)}")

    def timerEvent(self, event):
        if hasattr(self, '_wm_drag_timer') and self._wm_drag_timer == event.timerId():
            self._refresh(fast=True)

    def _hit_wm(self, p):
        if not hasattr(self, '_disp_scale'): return None
        ox, oy = self._disp_off
        s = self._disp_scale
        ix = int((p.x() - ox) / s)
        iy = int((p.y() - oy) / s)
        for wm in reversed(self.wm_items):
            if wm["x"] <= ix <= wm["x"] + wm["img"].width and wm["y"] <= iy <= wm["y"] + wm["img"].height:
                return wm
        return None

    def _display_source(self):
        """缓存一份不超过 2400px 的底图，避免每次刷新都缩放全分辨率原图"""
        key = (self._base_ver, self._preview_override is not None)
        if self._disp_cache is not None and self._disp_cache[0] == key:
            return self._disp_cache[1]
        src = self._preview_override if self._preview_override is not None else self.base
        w, h = src.size
        k = min(1.0, 2400 / max(w, h))
        if k < 1.0:
            src = src.resize((max(1, int(w * k)), max(1, int(h * k))), Image.LANCZOS)
        else:
            src = src.copy()
        self._disp_cache = (key, src)
        return src

    def _refresh(self, fast=False):
        if self.base is None:
            return
        src = self._display_source()
        cw = max(self.canvas.width() - 24, 320)
        ch = max(self.canvas.height() - 24, 240)
        scale = min(cw / src.width, ch / src.height)
        sw, sh = max(1, int(src.width * scale)), max(1, int(src.height * scale))
        disp = src.resize((sw, sh), Image.BILINEAR if fast else Image.LANCZOS).convert("RGBA")
        for wm in self.wm_items:
            wmx, wmy = int(wm["x"] * scale), int(wm["y"] * scale)
            wmw, wmh = int(wm["img"].width * scale), int(wm["img"].height * scale)
            if wmw > 0 and wmh > 0:
                wm_small = wm["img"].resize((wmw, wmh), Image.BILINEAR)
                disp.paste(wm_small, (wmx, wmy), wm_small)
        self._disp_scale = scale
        self._disp_off = ((self.canvas.width() - disp.width) // 2,
                          (self.canvas.height() - disp.height) // 2)
        alpha = disp.split()[3]
        if alpha.getextrema()[0] < 255:
            bg = _checkerboard(disp.size)
            bg.paste(disp, mask=alpha)
        else:
            dark = getattr(QApplication.instance(), "_current_theme", "dark") == "dark"
            bg = Image.new("RGB", disp.size, (18, 18, 40) if dark else (250, 250, 253))
            bg.paste(disp, mask=alpha)
        self.canvas.setPixmap(_pil_to_pixmap(bg))

    # ── 撤销 / 重做：图像与水印一起快照，数量与内存双上限 ──
    def _snapshot(self):
        return (self.base.copy() if self.base is not None else None,
                [dict(w) for w in self.wm_items])

    def _snapshot_bytes(self, snap):
        img = snap[0]
        return img.width * img.height * 4 if img is not None else 0

    def _invalidate(self):
        self._base_ver += 1
        self._disp_cache = None

    def _push_undo(self):
        self._invalidate()
        self.undo_stack.append(self._snapshot())
        while len(self.undo_stack) > 8:
            self.undo_stack.pop(0)
        while len(self.undo_stack) > 2 and \
                sum(self._snapshot_bytes(s) for s in self.undo_stack) > 600 * 1024 * 1024:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self._update_undo_buttons()

    def _restore(self, snap):
        self.base = snap[0].copy() if snap[0] is not None else None
        self.wm_items = [dict(w) for w in snap[1]]
        self._sel_wm = None
        self._preview_override = None
        self._base_ver += 1
        self._disp_cache = None
        self._refresh()
        self._update_undo_buttons()

    def _undo(self):
        if len(self.undo_stack) > 1:
            self.redo_stack.append(self.undo_stack.pop())
            self._restore(self.undo_stack[-1])
            self.app.set_status("已撤销")
        self._update_undo_buttons()

    def _redo(self):
        if self.redo_stack:
            self.undo_stack.append(self.redo_stack.pop())
            self._restore(self.undo_stack[-1])
            self.app.set_status("已重做")
        self._update_undo_buttons()

    def _update_undo_buttons(self):
        if hasattr(self, "b_undo"):
            self.b_undo.setEnabled(len(self.undo_stack) > 1)
            self.b_redo.setEnabled(bool(self.redo_stack))

    def _reset(self):
        if self.base is None:
            return
        self.base = self.original.copy()
        self.wm_items = []
        self._sel_wm = None
        self._pending_crop = None
        self._preview_override = None
        self.canvas.persistent_rect = None
        for sl, lb in self.sliders.values():
            sl.blockSignals(True)
            sl.setValue(100)
            sl.blockSignals(False)
            lb.setText("100%")
        self.angle_slider.blockSignals(True)
        self.angle_slider.setValue(0)
        self.angle_slider.blockSignals(False)
        self.angle_spin.blockSignals(True)
        self.angle_spin.setValue(0)
        self.angle_spin.blockSignals(False)
        self._base_ver += 1
        self._disp_cache = None
        self.undo_stack = [self._snapshot()]
        self.redo_stack = []
        self._refresh()
        self._update_undo_buttons()
        self.app.set_status("已重置为原图")

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self.draw_color), self, "选择标注颜色")
        if c.isValid():
            self.draw_color = c.name()
            self.color_btn.setStyleSheet(
                f"background:{c.name()}; border-radius:10px;"
                " border:1px solid rgba(128,128,128,0.3);")

    def _to_img(self, p):
        s = self._disp_scale
        ox, oy = self._disp_off
        return (int((p.x() - ox) / s), int((p.y() - oy) / s))

    def _on_release(self, p1, p2):
        if self.base is None: return
        x1, y1 = self._to_img(p1); x2, y2 = self._to_img(p2)
        rgb = self.base.convert("RGB")
        draw = ImageDraw.Draw(rgb)
        w = self.width_slider.value()
        if self.tool in ("裁剪", "打码", "矩形框"):
            ax1, ax2 = sorted([x1, x2]); ay1, ay2 = sorted([y1, y2])
            if ax2-ax1 < 3 or ay2-ay1 < 3: return
            if self.tool == "裁剪":
                self._pending_crop = (ax1, ay1, ax2, ay2)
                self.crop_info.setText(f"选区: {ax2-ax1}×{ay2-ay1}px，点应用裁剪")
            elif self.tool == "打码":
                block = self.mosaic_slider.value()
                region = rgb.crop((ax1, ay1, ax2, ay2))
                small = region.resize((max(1, region.width//block), max(1, region.height//block)), Image.BILINEAR)
                region = small.resize(region.size, Image.NEAREST)
                rgb.paste(region, (ax1, ay1, ax2, ay2))
                self.base = rgb.convert("RGBA"); self._push_undo(); self._refresh()
            elif self.tool == "矩形框":
                draw.rectangle([ax1, ay1, ax2, ay2], outline=self.draw_color, width=w)
                self.base = rgb.convert("RGBA"); self._push_undo(); self._refresh()
        elif self.tool == "直线":
            if abs(x2-x1) < 3 and abs(y2-y1) < 3: return
            draw.line([x1, y1, x2, y2], fill=self.draw_color, width=w)
            self.base = rgb.convert("RGBA"); self._push_undo(); self._refresh()
        elif self.tool == "箭头":
            if abs(x2-x1) < 3 and abs(y2-y1) < 3: return
            import math
            draw.line([x1, y1, x2, y2], fill=self.draw_color, width=w)
            ang = math.atan2(y2-y1, x2-x1); al = 12 + w*2
            a1 = ang + math.radians(150); a2 = ang - math.radians(150)
            p3 = (x2 + al*math.cos(a1), y2 + al*math.sin(a1))
            p4 = (x2 + al*math.cos(a2), y2 + al*math.sin(a2))
            draw.polygon([(x2,y2), p3, p4], fill=self.draw_color)
            self.base = rgb.convert("RGBA"); self._push_undo(); self._refresh()
        elif self.tool == "画圈":
            ax1, ax2 = sorted([x1, x2]); ay1, ay2 = sorted([y1, y2])
            if ax2-ax1 < 3 or ay2-ay1 < 3: return
            draw.ellipse([ax1, ay1, ax2, ay2], outline=self.draw_color, width=w)
            self.base = rgb.convert("RGBA"); self._push_undo(); self._refresh()

    def _do_crop(self):
        if not self._pending_crop or self.base is None: return
        self.canvas.persistent_rect = None
        x1,y1,x2,y2 = self._pending_crop
        ratio = self.crop_ratio.currentText()
        if ratio != "自由":
            rw, rh = {"1:1":(1,1),"4:3":(4,3),"3:2":(3,2),"16:9":(16,9),"9:16":(9,16)}[ratio]
            cw_, ch_ = x2-x1, y2-y1
            if cw_/ch_ > rw/rh:
                nh = int(cw_/(rw/rh)); dy = (nh-ch_)//2; y1-=dy; y2+=dy
            else:
                nw = int(ch_*(rw/rh)); dx = (nw-cw_)//2; x1-=dx; x2+=dx
        x1=max(0,x1); y1=max(0,y1); x2=min(self.base.width,x2); y2=min(self.base.height,y2)
        self.base = self.base.crop((x1,y1,x2,y2))
        self._push_undo(); self._refresh()
        self._pending_crop = None
        self.crop_info.setText("选「裁剪」后在图上拖动")

    def _begin_rotate_preview(self):
        if self.base is not None:
            self._rotate_snapshot = self.base.copy()

    def _preview_rotate(self, ang):
        """拖动角度滑块时的实时预览：只用降采样副本，松手才动全分辨率"""
        if self.base is None:
            return
        if self._rotate_snapshot is None:
            self._rotate_snapshot = self.base.copy()
        small = self._rotate_snapshot
        w, h = small.size
        k = min(1.0, 1200 / max(w, h))
        if k < 1.0:
            small = small.resize((max(1, int(w * k)), max(1, int(h * k))), Image.BILINEAR)
        self._preview_override = small.rotate(-ang, expand=True, resample=Image.BICUBIC)
        self._base_ver += 1
        self._disp_cache = None
        self._refresh(fast=True)

    def _apply_rotate(self):
        if self.base is None:
            return
        ang = self.angle_slider.value()
        snap = self._rotate_snapshot
        self._rotate_snapshot = None
        self._preview_override = None
        self._disp_cache = None
        if ang == 0:
            if snap is not None:
                self.base = snap
            self._refresh()
            return
        self.base = _rotate_image(snap if snap is not None else self.base, ang)
        self._push_undo()
        self._refresh()
        self.app.set_status(f"已旋转 {ang}°", "success")

    def _quick_rotate(self, ang):
        if self.base is None:
            return
        self.angle_slider.blockSignals(True)
        self.angle_slider.setValue(0)
        self.angle_slider.blockSignals(False)
        self.angle_spin.blockSignals(True)
        self.angle_spin.setValue(0)
        self.angle_spin.blockSignals(False)
        self.base = _rotate_image(self.base, ang)
        self._push_undo()
        self._refresh()

    def _flip(self, d):
        if self.base is None:
            return
        if d == "h":
            self.base = self.base.transpose(Image.FLIP_LEFT_RIGHT)
        else:
            self.base = self.base.transpose(Image.FLIP_TOP_BOTTOM)
        self._push_undo()
        self._refresh()

    def _apply_adjust(self):
        if self.base is None:
            return
        alpha = self.base.getchannel("A") if "A" in self.base.getbands() else None
        img = self.base.convert("RGB")
        for n, (sl, lb) in self.sliders.items():
            v = sl.value() / 100.0
            if v == 1.0:
                continue
            if n == "亮度":
                img = ImageEnhance.Brightness(img).enhance(v)
            elif n == "对比度":
                img = ImageEnhance.Contrast(img).enhance(v)
            elif n == "饱和度":
                img = ImageEnhance.Color(img).enhance(v)
            elif n == "锐度":
                img = ImageEnhance.Sharpness(img).enhance(v)
        out = img.convert("RGBA")
        if alpha is not None:
            out.putalpha(alpha)
        self.base = out
        self._push_undo()
        self._refresh()
        for sl, lb in self.sliders.values():
            sl.blockSignals(True)
            sl.setValue(100)
            sl.blockSignals(False)
            lb.setText("100%")
        self.app.set_status("已应用调整", "success")

    def _apply_effect(self, key):
        if self.base is None:
            return
        alpha = self.base.getchannel("A") if "A" in self.base.getbands() else None
        img = self.base.convert("RGB")
        if key == "gray":
            img = img.convert("L").convert("RGB")
        elif key == "invert":
            from PIL import ImageChops
            img = ImageChops.invert(img)
        elif key == "blur":
            img = img.filter(ImageFilter.GaussianBlur(radius=3))
        elif key == "sharpen":
            img = img.filter(ImageFilter.SHARPEN)
        out = img.convert("RGBA")
        if alpha is not None:
            out.putalpha(alpha)
        self.base = out
        self._push_undo()
        self._refresh()

    def _infer_subject_mask(self, rgb_img):
        """主体分割，返回与原图同尺寸的 L 蒙版（255=主体，0=背景）。
        优先级：BiRefNet-Portrait（1024，logits→sigmoid，边缘最佳）→
        RMBG-1.4（1024，输出已含 sigmoid）→ u2net（320）。
        AI 去背景与证件照换背景共用；模型缺失抛 FileNotFoundError。"""
        import numpy as np
        import onnxruntime as ort
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        # (路径, 输入尺寸, 输出处理方式)  mode: sigmoid=图外sigmoid; calibrated=已在0..1做min-max
        candidates = [
            (os.path.join(base_dir, "models", "birefnet", "model.onnx"), 1024, "sigmoid"),
            (os.path.join(base_dir, "models", "rmbg", "model.onnx"), 1024, "calibrated"),
            (os.path.join(base_dir, "models", "u2net", "u2net.onnx"), 320, "calibrated"),
            (os.path.join(DATA_DIR, "models", "birefnet", "model.onnx"), 1024, "sigmoid"),
            (os.path.join(DATA_DIR, "models", "rmbg", "model.onnx"), 1024, "calibrated"),
            (os.path.join(DATA_DIR, "models", "u2net", "u2net.onnx"), 320, "calibrated"),
        ]
        chosen = None
        for p, size, mode in candidates:
            if os.path.exists(p):
                chosen = (p, size, mode)
                break
        if chosen is None:
            raise FileNotFoundError(candidates[0][0])
        model_path, size, mode = chosen
        if self._rembg_session is None or getattr(self, "_mask_model_path", "") != model_path:
            opt = ort.SessionOptions()
            opt.intra_op_num_threads = max(2, (os.cpu_count() or 4) // 2)
            self._rembg_session = ort.InferenceSession(
                model_path, sess_options=opt, providers=["CPUExecutionProvider"])
            self._mask_model_path = model_path
        w, h = rgb_img.size
        img = rgb_img.resize((size, size), Image.BILINEAR)
        arr = np.array(img).astype(np.float32) / 255.0
        # ImageNet 归一化（三者通用）
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        arr = (arr - mean) / std
        arr = arr.transpose(2, 0, 1)[np.newaxis, ...]  # 1,3,size,size
        input_name = self._rembg_session.get_inputs()[0].name
        outputs = self._rembg_session.run(None, {input_name: arr})
        mask = outputs[-1][0, 0]
        if mode == "sigmoid":
            # BiRefNet 输出 logits，先 sigmoid；不做 min-max，避免把弱背景拉伸成主体（空洞）
            mask = 1.0 / (1.0 + np.exp(-mask))
            mask = np.clip((mask - 0.02) / 0.98, 0, 1)
        else:
            mask = (mask - mask.min()) / (mask.max() - mask.min() + 1e-8)
            # 轻微压低暗部
            mask = np.clip((mask - 0.05) / 0.95, 0, 1)
        mask_img = Image.fromarray((mask * 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)
        return mask_img

    def _shrink_mask(self, mask_img, px=1, feather=0.8):
        """收缩主体蒙版外圈并轻羽化，切掉原底色残留环，避免换底后出现毛边。"""
        import numpy as np
        a = np.asarray(mask_img).astype(np.float32) / 255.0
        core = (a > 0.55).astype(np.float32)  # 只保留高置信主体
        m = core
        for _ in range(px):
            k = m.copy()
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1),
                           (-1, -1), (-1, 1), (1, -1), (1, 1)):
                k = np.minimum(k, np.roll(np.roll(m, dy, axis=0), dx, axis=1))
            m = k
        out = Image.fromarray((m * 255).astype(np.uint8))
        if feather > 0:
            out = out.filter(ImageFilter.GaussianBlur(radius=feather))
        return out

    def _remove_bg(self):
        if self.base is None or self._ai_busy:
            return
        rgb = self.base.convert("RGB")

        def job(_w):
            return self._infer_subject_mask(rgb)

        def apply(mask):
            result = self.base.convert("RGBA")
            result.putalpha(mask)
            self.base = result
            self._push_undo()
            self._refresh()
            self.app.set_status("抠图完成", "success")

        self._run_ai(job, "AI 识别人物中…", apply, "抠图失败")

    def _run_ai(self, job, busy_text, on_done, title):
        """统一的 AI 异步入口：后台推理 + 忙碌光标 + 结果回主线程应用"""
        if self._ai_busy:
            self.app.set_status("已有 AI 任务在执行", "warn")
            return
        self._ai_busy = True
        self.app.set_status(busy_text)
        QApplication.setOverrideCursor(Qt.BusyCursor)
        self._ai_worker = _FuncWorker(job)
        self._ai_worker.done.connect(lambda res: self._on_ai_done(res, on_done))
        self._ai_worker.failed.connect(lambda msg: self._on_ai_failed(msg, title))
        self._ai_worker.start()

    def _on_ai_done(self, result, on_done):
        self._ai_busy = False
        QApplication.restoreOverrideCursor()
        if self._ai_worker is not None:
            self._ai_worker.wait(50)
            self._ai_worker = None
        try:
            on_done(result)
        except Exception as e:
            _error(self, "AI 处理失败", e)

    def _on_ai_failed(self, msg, title):
        self._ai_busy = False
        QApplication.restoreOverrideCursor()
        if self._ai_worker is not None:
            self._ai_worker.wait(50)
            self._ai_worker = None
        if "models" in msg or "模型" in msg or ".onnx" in msg:
            hint = os.path.join(_data_dir(), "models", "birefnet", "model.onnx")
            QMessageBox.warning(
                self, title,
                "未找到本地 AI 模型。\n\n请把模型放到：\n"
                f"{hint}\n\n"
                "也支持 models/rmbg/model.onnx（兜底）与 models/u2net/u2net.onnx（回退）。\n"
                "模型仅在本地推理，不联网、不上传图片。")
        else:
            _error(self, title, RuntimeError(msg))

    def _cancel_ai(self):
        if self._ai_busy and self._ai_worker is not None:
            self._ai_worker.cancel()
            self.app.set_status("已请求取消，等待当前推理结束…", "warn")

    # ── 证件照一键换背景 ──────────────────────────────────────
    def _pick_id_preset(self, hexc, btn):
        self.id_bg_color = hexc
        QSettings(APP_ORG, APP_NAME).setValue("edit/id_bg", hexc)
        self._refresh_id_chips()

    def _pick_id_custom(self):
        c = QColorDialog.getColor(QColor(self.id_bg_color), self, "选择证件照底色")
        if c.isValid():
            self.id_bg_color = c.name()
            QSettings(APP_ORG, APP_NAME).setValue("edit/id_bg", self.id_bg_color)
            self._refresh_id_chips()

    def _refresh_id_chips(self):
        """刷新色块选中态：选中项加描边，文字按底色亮度自适应"""
        accent = TOKENS[self.app._current_theme]["accent"]
        for btn, hexc in self.id_chip_buttons:
            selected = (hexc.upper() == self.id_bg_color.upper())
            border = f"2px solid {accent}" if selected else "1px solid rgba(128,128,128,0.35)"
            txt = "#222222" if _luminance(hexc) > 150 else "#FFFFFF"
            btn.setStyleSheet(
                f"background:{hexc}; color:{txt}; border-radius:10px;"
                f" border:{border}; padding:2px;")
        txt = "#222222" if _luminance(self.id_bg_color) > 150 else "#FFFFFF"
        self.id_custom_chip.setStyleSheet(
            f"background:{self.id_bg_color}; color:{txt}; border-radius:10px;"
            " border:1px dashed rgba(128,128,128,0.6); padding:2px;")

    def _change_id_bg(self):
        if self.base is None:
            QMessageBox.information(self, "提示", "请先打开一张证件照")
            return
        rgb = self.base.convert("RGB")
        target = self.id_size_combo.currentText() if hasattr(self, "id_size_combo") else "原始尺寸"

        def job(_w):
            mask = self._infer_subject_mask(rgb)
            return self._shrink_mask(mask, px=1, feather=1.0)

        def apply(mask):
            qc = QColor(self.id_bg_color)
            bg = Image.new("RGB", rgb.size, (qc.red(), qc.green(), qc.blue()))
            out = bg.copy()
            out.paste(rgb, mask)
            result = out.convert("RGBA")
            if target in PHOTO_SIZES:
                result = _cover_crop(result.convert("RGB"), PHOTO_SIZES[target]).convert("RGBA")
            self.base = result
            self._push_undo()
            self._refresh()
            self.info_label.setText(f"证件照 · {result.width}×{result.height}")
            self.app.set_status("证件照背景已替换", "success")

        self._run_ai(job, "AI 识别人物、替换底色中…", apply, "换背景失败")

    def _add_text_wm(self):
        if self.base is None:
            return
        txt = self.twm_text.text().strip()
        if not txt:
            QMessageBox.information(self, "提示", "请输入文字内容")
            return
        wm = self._make_text_wm(txt)
        item = {"img": wm,
                "x": (self.base.width - wm.width) // 2,
                "y": (self.base.height - wm.height) // 2,
                "type": "text", "txt": txt}
        self.wm_items.append(item)
        self._sel_wm = item
        self._push_undo()
        self._refresh()
        self.app.set_status("文字水印已添加", "success")

    def _wm_font(self, px):
        """字体候选链：优先系统中文黑体，缺失时逐级回退，避免静默变成 10px 点阵"""
        windir = os.environ.get("WINDIR", r"C:\Windows")
        cands = ["msyh.ttc", "msyhbd.ttc", "simhei.ttf", "simsun.ttc",
                 os.path.join(windir, "Fonts", "msyh.ttc"),
                 os.path.join(windir, "Fonts", "simhei.ttf"),
                 "/System/Library/Fonts/PingFang.ttc",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "DejaVuSans.ttf"]
        for name in cands:
            try:
                return ImageFont.truetype(name, px)
            except Exception:
                continue
        log.warning("未找到可用字体，水印使用内置点阵字体")
        return ImageFont.load_default()

    def _make_text_wm(self, txt):
        if self.base is None:
            return Image.new("RGBA", (10, 10))
        pct = max(1, self.twm_size.value())
        px = max(12, int(min(self.base.size) * pct / 100))
        alpha = int(self.twm_alpha.value() * 2.55)
        font = self._wm_font(px)
        tmp = Image.new("RGBA", (10, 10))
        d = ImageDraw.Draw(tmp)
        bbox = d.textbbox((0, 0), txt, font=font)
        pad = max(4, px // 5)
        tw = max(1, bbox[2] - bbox[0] + pad * 2)
        th = max(1, bbox[3] - bbox[1] + pad * 2)
        layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        rgb = self.twm_color.lstrip("#")
        r, g, b = int(rgb[0:2], 16), int(rgb[2:4], 16), int(rgb[4:6], 16)
        ImageDraw.Draw(layer).text((pad - bbox[0], pad - bbox[1]), txt,
                                   fill=(r, g, b, alpha), font=font)
        rot = self.twm_rot_slider.value()
        if rot:
            layer = layer.rotate(rot, expand=True, resample=Image.BICUBIC)
        return layer

    def _on_wm_rot_change(self, v):
        self.twm_rot_label.setText(f"{v}°")
        self.wm_rot = v
        self._update_sel_wm()

    def _pick_twm_color(self):
        c = QColorDialog.getColor(QColor(self.twm_color), self, "选择水印颜色")
        if not c.isValid():
            return
        self.twm_color = c.name().upper()
        self.twm_color_btn.setStyleSheet(
            f"background:{self.twm_color}; border-radius:10px;"
            " border:1px solid rgba(128,128,128,0.3);")
        if not self._sel_wm or self._sel_wm.get("type") != "text":
            for wm in reversed(self.wm_items):
                if wm.get("type") == "text":
                    self._sel_wm = wm
                    break
        if self._sel_wm and self._sel_wm.get("type") == "text":
            self._update_sel_wm()

    def _update_sel_wm(self):
        if not self._sel_wm: return
        old = self._sel_wm
        if old.get("type") == "text":
            wm = self._make_text_wm(old["txt"])
            old["img"] = wm
        elif old.get("type") == "image":
            # 重新应用透明度和缩放
            wm = Image.open(old["src"]).convert("RGBA")
            scale = self.iwm_scale.value() / 100.0
            wm = wm.resize((int(wm.width*scale), int(wm.height*scale)), Image.LANCZOS)
            alpha = self.iwm_alpha.value() / 100.0
            a = wm.split()[3].point(lambda p: int(p*alpha))
            wm.putalpha(a)
            old["img"] = wm
        self._refresh()

    def _del_selected_wm(self):
        if self._sel_wm not in self.wm_items:
            self.app.set_status("请先点击选中一个水印", "warn")
            return
        self.wm_items.remove(self._sel_wm)
        self._sel_wm = None
        self._push_undo()
        self._refresh()
        self.app.set_status("水印已删除", "success")

    def _pick_wm_img(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择水印图", "", "图片 (*.png *.jpg *.jpeg *.webp)")
        if path:
            self._wm_img_path = path
            self.iwm_name.setText(os.path.basename(path))

    def _add_img_wm(self):
        if self.base is None:
            QMessageBox.information(self, "提示", "请先打开一张图片")
            return
        if not self._wm_img_path:
            QMessageBox.information(self, "提示", "请先选择水印图")
            return
        try:
            wm = Image.open(self._wm_img_path).convert("RGBA")
            scale = self.iwm_scale.value() / 100.0
            wm = wm.resize((max(1, int(wm.width * scale)),
                            max(1, int(wm.height * scale))), Image.LANCZOS)
            alpha = self.iwm_alpha.value() / 100.0
            a = wm.split()[3].point(lambda p: int(p * alpha))
            wm.putalpha(a)
            item = {"img": wm,
                    "x": (self.base.width - wm.width) // 2,
                    "y": (self.base.height - wm.height) // 2,
                    "type": "image", "src": self._wm_img_path}
            self.wm_items.append(item)
            self._sel_wm = item
            self._push_undo()
            self._refresh()
            self.app.set_status("图片水印已添加", "success")
        except Exception as e:
            _error(self, "添加图片水印失败", e)

    def _composite_result(self):
        """底图 + 全部水印合成，供保存/复制共用"""
        img = self.base.copy()
        for wm in self.wm_items:
            overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
            overlay.paste(wm["img"], (wm["x"], wm["y"]), wm["img"])
            img = Image.alpha_composite(img, overlay)
        return img

    def _save(self):
        if self.base is None:
            return
        default = os.path.basename(self.file_path) if self.file_path else "edited.png"
        path, _ = QFileDialog.getSaveFileName(
            self, "保存图片", default,
            "PNG (*.png);;JPEG (*.jpg *.jpeg);;WebP (*.webp);;BMP (*.bmp)")
        if not path:
            return
        if not os.path.splitext(path)[1]:
            path += ".png"
        try:
            self.app.set_status("正在保存…")
            _save_image(self._composite_result(), path, 95)
            self.file_path = path
            self.info_label.setText(os.path.basename(path))
            self.app.set_status(f"已保存：{path}", "success")
        except Exception as e:
            _error(self, "保存失败", e, "请检查目标路径、格式与磁盘空间")

    def _copy_clipboard(self):
        """把当前编辑结果（含水印）复制到系统剪贴板"""
        if self.base is None:
            self.app.set_status("没有图片可复制", "warn")
            return
        try:
            img = self._composite_result()
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            pm = QPixmap()
            pm.loadFromData(buf.getvalue(), "PNG")
            if pm.isNull():
                self.app.set_status("复制失败：图片转换异常", "error")
                return
            QApplication.clipboard().setPixmap(pm)
            self.app.set_status("已复制到剪贴板", "success")
        except Exception as e:
            _error(self, "复制失败", e)


PHOTO_SIZES = {
    "1寸（25×35mm）": (295, 413),
    "2寸（35×49mm）": (413, 579),
    "小2寸（35×45mm）": (413, 531),
    "大1寸（33×48mm）": (390, 567),
}

class BatchPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self._build_ui()

    def _build_ui(self):
        lay = QHBoxLayout(self); lay.setContentsMargins(20, 18, 20, 18); lay.setSpacing(16)

        # 左栏
        left = QVBoxLayout(); left.setSpacing(12)
        lay.addLayout(left, 1)

        g_src = QGroupBox("源文件夹")
        sl = QVBoxLayout(g_src); sl.setContentsMargins(16, 20, 16, 16); sl.setSpacing(8)
        row = QHBoxLayout(); row.setSpacing(8)
        self.src_edit = QLineEdit(); self.src_edit.setPlaceholderText("选择包含图片的文件夹")
        row.addWidget(self.src_edit)
        b_pick = QPushButton("浏览"); b_pick.setObjectName("TopBtn")
        b_pick.clicked.connect(self._pick_src)
        row.addWidget(b_pick)
        sl.addLayout(row)
        self.src_count = QLabel("尚未选择")
        self.src_count.setObjectName("SecondaryLabel")
        sl.addWidget(self.src_count)
        left.addWidget(g_src)

        g_task = QGroupBox("任务类型")
        tl = QVBoxLayout(g_task); tl.setContentsMargins(16, 20, 16, 16); tl.setSpacing(8)
        self.task_group = QButtonGroup(self)
        self.tasks = ["批量压缩图片", "批量修改尺寸", "批量转换格式", "批量生成证件照"]
        for i, t in enumerate(self.tasks):
            rb = QRadioButton(t)
            if i == 0:
                rb.setChecked(True)
            self.task_group.addButton(rb, i)
            rb.toggled.connect(self._on_task_change)
            tl.addWidget(rb)
        left.addWidget(g_task)

        self.g_param = QGroupBox("任务参数")
        pl = QVBoxLayout(self.g_param); pl.setContentsMargins(16, 20, 16, 16)
        self.param_stack = QStackedWidget()
        self._build_param_pages()
        pl.addWidget(self.param_stack)
        left.addWidget(self.g_param)
        left.addStretch()

        # 右栏
        right = QVBoxLayout(); right.setSpacing(12)
        lay.addLayout(right, 1)

        g_out = QGroupBox("输出设置")
        ol = QVBoxLayout(g_out); ol.setContentsMargins(16, 20, 16, 16); ol.setSpacing(8)
        row2 = QHBoxLayout(); row2.setSpacing(8)
        row2.addWidget(QLabel("输出目录"))
        self.out_edit = QLineEdit()
        row2.addWidget(self.out_edit)
        b_out = QPushButton("浏览"); b_out.setObjectName("TopBtn")
        b_out.clicked.connect(self._pick_out)
        row2.addWidget(b_out)
        ol.addLayout(row2)
        self.overwrite_chk = QCheckBox("覆盖已存在的文件（默认自动加序号，不覆盖）")
        ol.addWidget(self.overwrite_chk)
        self.subdir_chk = QCheckBox("保留子目录结构"); self.subdir_chk.setChecked(True)
        ol.addWidget(self.subdir_chk)
        right.addWidget(g_out)

        b_row = QHBoxLayout(); b_row.setSpacing(8)
        self.b_run = AnimatedButton("开始批处理"); self.b_run.setObjectName("TopBtnPrimary")
        self.b_run.clicked.connect(self._run_batch)
        self.b_cancel = QPushButton("取消"); self.b_cancel.setObjectName("TopBtn")
        self.b_cancel.setEnabled(False)
        self.b_cancel.clicked.connect(self._cancel_batch)
        self.b_open_out = QPushButton("打开输出目录"); self.b_open_out.setObjectName("TopBtn")
        self.b_open_out.setEnabled(False)
        self.b_open_out.clicked.connect(self._open_output)
        self.b_export_log = QPushButton("导出日志"); self.b_export_log.setObjectName("TopBtn")
        self.b_export_log.clicked.connect(self._export_log)
        b_row.addWidget(self.b_run); b_row.addWidget(self.b_cancel)
        b_row.addWidget(self.b_open_out); b_row.addWidget(self.b_export_log)
        right.addLayout(b_row)

        self.progress = QProgressBar()
        right.addWidget(self.progress)
        self.log_text = QTextEdit(); self.log_text.setReadOnly(True)
        self.log_text.setObjectName("LogText")
        right.addWidget(self.log_text, 1)
        self._worker = None
        self._busy = False
        self._last_out = ""

    def _build_param_pages(self):
        # 0 压缩
        w0 = QWidget(); l0 = QVBoxLayout(w0); l0.setContentsMargins(0, 0, 0, 0); l0.setSpacing(8)
        r0 = QHBoxLayout(); r0.setSpacing(8)
        r0.addWidget(QLabel("JPEG 质量"))
        self.b_quality = QSlider(Qt.Horizontal); self.b_quality.setRange(10, 100); self.b_quality.setValue(85)
        self.b_quality_label = QLabel("85%"); self.b_quality_label.setMinimumWidth(42)
        self.b_quality.valueChanged.connect(lambda v: self.b_quality_label.setText(f"{v}%"))
        r0.addWidget(self.b_quality, 1); r0.addWidget(self.b_quality_label)
        l0.addLayout(r0)
        self.b_resize_chk = QCheckBox("限制最大尺寸（长边超过则等比缩小）")
        l0.addWidget(self.b_resize_chk)
        r0b = QHBoxLayout(); r0b.setSpacing(6)
        self.b_max_dim = QSpinBox(); self.b_max_dim.setRange(200, 10000); self.b_max_dim.setValue(1920)
        self.b_max_dim.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.b_max_dim.setEnabled(False)
        self.b_resize_chk.toggled.connect(self.b_max_dim.setEnabled)
        px = QLabel("px"); px.setObjectName("HintLabel")
        r0b.addWidget(self.b_max_dim); r0b.addWidget(px); r0b.addStretch()
        l0.addLayout(r0b)
        l0.addStretch()
        self.param_stack.addWidget(w0)

        # 1 改尺寸
        w1 = QWidget(); l1 = QVBoxLayout(w1); l1.setContentsMargins(0, 0, 0, 0); l1.setSpacing(8)
        r1 = QHBoxLayout(); r1.setSpacing(6)
        r1.addWidget(QLabel("宽"))
        self.rw = QSpinBox(); self.rw.setRange(10, 10000); self.rw.setValue(800)
        self.rw.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        r1.addWidget(self.rw)
        r1.addWidget(QLabel("高"))
        self.rh = QSpinBox(); self.rh.setRange(10, 10000); self.rh.setValue(600)
        self.rh.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        r1.addWidget(self.rh)
        r1.addWidget(QLabel("px")); r1.addStretch()
        l1.addLayout(r1)
        self.keep_ratio = QCheckBox("保持宽高比（较长边适配）"); self.keep_ratio.setChecked(True)
        l1.addWidget(self.keep_ratio)
        l1.addStretch()
        self.param_stack.addWidget(w1)

        # 2 转格式
        w2 = QWidget(); l2 = QVBoxLayout(w2); l2.setContentsMargins(0, 0, 0, 0); l2.setSpacing(8)
        r2 = QHBoxLayout(); r2.setSpacing(8)
        r2.addWidget(QLabel("目标格式"))
        self.b_fmt_combo = QComboBox()
        self.b_fmt_combo.addItems(["JPEG (.jpg)", "PNG (.png)", "WebP (.webp)", "BMP (.bmp)"])
        r2.addWidget(self.b_fmt_combo, 1)
        l2.addLayout(r2)
        self.del_orig = QCheckBox("转换后删除原文件（移入回收站）")
        l2.addWidget(self.del_orig)
        l2.addStretch()
        self.param_stack.addWidget(w2)

        # 3 证件照
        w3 = QWidget(); l3 = QVBoxLayout(w3); l3.setContentsMargins(0, 0, 0, 0); l3.setSpacing(8)
        r3 = QHBoxLayout(); r3.setSpacing(8)
        r3.addWidget(QLabel("尺寸"))
        self.b_size_combo = QComboBox()
        for name in PHOTO_SIZES:
            self.b_size_combo.addItem(name)
        r3.addWidget(self.b_size_combo, 1)
        l3.addLayout(r3)
        r3b = QHBoxLayout(); r3b.setSpacing(8)
        r3b.addWidget(QLabel("背景"))
        self.b_bg_combo = QComboBox()
        for name, _hex in ID_BG_PRESETS:
            self.b_bg_combo.addItem(name)
        self.b_bg_combo.setCurrentIndex(1)
        r3b.addWidget(self.b_bg_combo, 1)
        l3.addLayout(r3b)
        self.auto_crop = QCheckBox("按证件照比例等比裁剪（不拉伸人像）"); self.auto_crop.setChecked(True)
        l3.addWidget(self.auto_crop)
        l3.addStretch()
        self.param_stack.addWidget(w3)

    def _on_task_change(self, checked):
        if not checked:
            return
        idx = self.task_group.checkedId()
        if 0 <= idx < self.param_stack.count():
            self.param_stack.setCurrentIndex(idx)

    def _pick_src(self):
        d = QFileDialog.getExistingDirectory(self, "选择源文件夹", _last_dir())
        if not d:
            return
        _remember_last_dir(d)
        self.src_edit.setText(d)
        count = 0
        for _root, _, files in os.walk(d):
            for f in files:
                if os.path.splitext(f)[1].lower() in BATCH_EXTS:
                    count += 1
        self.src_count.setText(f"找到 {count} 个图片文件")
        self.app.set_status(f"源文件夹：{d}（{count} 个图片）")

    def _pick_out(self):
        d = QFileDialog.getExistingDirectory(self, "选择输出目录", _last_dir())
        if d:
            _remember_last_dir(d)
            self.out_edit.setText(d)

    def _log(self, msg):
        self.log_text.append(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

    def _batch_params(self, idx):
        overwrite = self.overwrite_chk.isChecked()
        if idx == 0:
            return {"quality": self.b_quality.value(),
                    "max_dim": self.b_max_dim.value() if self.b_resize_chk.isChecked() else None,
                    "overwrite": overwrite}
        if idx == 1:
            return {"w": self.rw.value(), "h": self.rh.value(),
                    "keep": self.keep_ratio.isChecked(), "overwrite": overwrite}
        if idx == 2:
            fmts = {"JPEG (.jpg)": ".jpg", "PNG (.png)": ".png",
                    "WebP (.webp)": ".webp", "BMP (.bmp)": ".bmp"}
            return {"fmt_ext": fmts[self.b_fmt_combo.currentText()],
                    "del_orig": self.del_orig.isChecked(), "overwrite": overwrite}
        return {"size": PHOTO_SIZES[self.b_size_combo.currentText()],
                "bg": ID_BG_PRESETS[self.b_bg_combo.currentIndex()][1],
                "auto_crop": self.auto_crop.isChecked(), "overwrite": overwrite}

    def _batch_target(self, idx, fp, td, fn, p):
        stem = os.path.splitext(fn)[0]
        if idx == 2:
            return os.path.join(td, stem + p["fmt_ext"])
        if idx == 3:
            return os.path.join(td, stem + "_证件照.jpg")
        ext = os.path.splitext(fn)[1].lower()
        if idx == 0 and ext not in SUPPORTED_WRITE:
            ext = ".jpg"
        return os.path.join(td, stem + ext)

    def _resolve_dst(self, dst, overwrite):
        if not overwrite and os.path.exists(dst):
            return _unique_path(dst)
        return dst

    def _process_one(self, idx, fp, td, fn, p):
        """单个文件的处理逻辑（在后台线程执行，不触碰任何 UI）"""
        os.makedirs(td, exist_ok=True)
        if idx == 0:
            img = _open_pil(fp, "RGB", p["max_dim"])
            if p["max_dim"]:
                img.thumbnail((p["max_dim"], p["max_dim"]), Image.LANCZOS)
            dst = self._resolve_dst(self._batch_target(idx, fp, td, fn, p), p["overwrite"])
            _save_image(img, dst, p["quality"])
        elif idx == 1:
            img = _open_pil(fp, None, max(p["w"], p["h"]))
            if p["keep"]:
                img = img.copy()
                img.thumbnail((p["w"], p["h"]), Image.LANCZOS)
            else:
                img = img.resize((p["w"], p["h"]), Image.LANCZOS)
            dst = self._resolve_dst(self._batch_target(idx, fp, td, fn, p), p["overwrite"])
            _save_image(img, dst, 95)
        elif idx == 2:
            ext = p["fmt_ext"]
            dst = self._resolve_dst(self._batch_target(idx, fp, td, fn, p), p["overwrite"])
            img = _open_pil(fp, "RGB" if ext == ".jpg" else "RGBA")
            _save_image(img, dst, 92)
            if p["del_orig"] and os.path.normcase(os.path.abspath(dst)) != \
                    os.path.normcase(os.path.abspath(fp)):
                _recycle_file(fp)
        else:
            target = p["size"]
            r, g, b = (int(p["bg"][i:i + 2], 16) for i in (1, 3, 5))
            img = _open_pil(fp, "RGB")
            img = _cover_crop(img, target) if p["auto_crop"] else img.resize(target, Image.LANCZOS)
            canvas = Image.new("RGB", target, (r, g, b))
            canvas.paste(img, (0, 0))
            dst = self._resolve_dst(self._batch_target(idx, fp, td, fn, p), p["overwrite"])
            _save_image(canvas, dst, 92)
        return dst

    def _set_busy(self, busy):
        self._busy = busy
        self.b_run.setEnabled(not busy)
        self.b_cancel.setEnabled(busy)
        self.g_param.setEnabled(not busy)
        self.src_edit.setEnabled(not busy)
        self.out_edit.setEnabled(not busy)

    def _cancel_batch(self):
        if self._worker is not None:
            self._worker.cancel()
            self.app.set_status("正在取消…", "warn")
            self._log("已请求取消，当前文件处理完后停止")

    def _open_output(self):
        if self._last_out and os.path.isdir(self._last_out):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._last_out))

    def _export_log(self):
        if not self.log_text.toPlainText().strip():
            self.app.set_status("日志为空", "warn")
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出日志", "批处理日志.txt", "文本 (*.txt)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.log_text.toPlainText())
            self.app.set_status(f"日志已导出：{path}", "success")
        except OSError as e:
            _error(self, "导出日志失败", e)

    def _run_batch(self):
        if self._busy:
            return
        src = self.src_edit.text().strip()
        out = self.out_edit.text().strip()
        idx = self.task_group.checkedId()
        if not src or not os.path.isdir(src):
            QMessageBox.warning(self, "提示", "请选择有效的源文件夹")
            return
        if not out:
            QMessageBox.warning(self, "提示", "请选择输出目录")
            return
        if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(out)):
            reply = QMessageBox.question(
                self, "输出目录与源文件夹相同",
                "输出会写回源文件夹，可能覆盖原图。是否继续？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply != QMessageBox.Yes:
                return
        keep_subdir = self.subdir_chk.isChecked()
        files = []
        for root_dir, _, filenames in os.walk(src):
            for fn in sorted(filenames, key=_natural_key):
                if os.path.splitext(fn)[1].lower() not in BATCH_EXTS:
                    continue
                rel = os.path.relpath(root_dir, src)
                td = out if (rel == "." or not keep_subdir) else os.path.join(out, rel)
                files.append((os.path.join(root_dir, fn), td, fn))
        if not files:
            QMessageBox.information(self, "提示", "没有找到可处理的图片")
            return
        params = self._batch_params(idx)
        if params["overwrite"]:
            conflicts = [self._batch_target(idx, fp, td, fn, params)
                         for fp, td, fn in files]
            conflicts = [p for p in conflicts if os.path.exists(p)]
            if conflicts and not _confirm_overwrites(self, conflicts):
                return
        self.log_text.clear()
        self.progress.setMaximum(len(files))
        self.progress.setValue(0)
        self._set_busy(True)
        self._last_out = out
        self.b_open_out.setEnabled(True)
        self.app.set_status(f"正在批处理 {len(files)} 个文件…")
        self._log(f"开始批处理：{len(files)} 个文件 · {self.tasks[idx]}")
        self._worker = _FuncWorker(lambda w: self._batch_job(w, files, idx, params))
        self._worker.progress.connect(self._on_batch_progress)
        self._worker.log.connect(self._log)
        self._worker.done.connect(self._on_batch_done)
        self._worker.failed.connect(self._on_batch_failed)
        self._worker.start()

    def _batch_job(self, worker, files, idx, params):
        ok = 0
        errors = []
        for i, (fp, td, fn) in enumerate(files):
            if worker.is_cancelled():
                break
            try:
                dst = self._process_one(idx, fp, td, fn, params)
                ok += 1
                worker.log.emit(f"✓ {fn} → {os.path.basename(dst)}")
            except Exception as e:
                errors.append(f"{fn}: {e}")
                worker.log.emit(f"✗ {fn}: {e}")
            worker.progress.emit(i + 1, len(files), fn)
        return {"ok": ok, "total": len(files), "errors": errors,
                "cancelled": worker.is_cancelled()}

    def _on_batch_progress(self, i, total, name):
        self.progress.setMaximum(total)
        self.progress.setValue(i)
        self.app.set_status(f"批处理 {i}/{total}：{name}")

    def _on_batch_failed(self, msg):
        self._set_busy(False)
        _error(self, "批处理失败", RuntimeError(msg))

    def _on_batch_done(self, result):
        self._set_busy(False)
        if self._worker is not None:
            self._worker.wait(50)
            self._worker = None
        ok, total = result["ok"], result["total"]
        errors = result["errors"]
        head = "已取消" if result["cancelled"] else "批处理完成"
        self._log(f"{head}：{ok}/{total} 成功，{len(errors)} 失败")
        msg = (f"已取消：成功 {ok}/{total} 个" if result["cancelled"]
               else f"完成：成功 {ok}/{total} 个")
        if errors:
            msg += f"\n失败 {len(errors)} 个（详见日志）"
            QMessageBox.warning(self, head, msg)
        else:
            QMessageBox.information(self, head, msg)
        self.app.set_status(msg.splitlines()[0], "success" if not errors else "warn")

# ─── 主窗口 ───
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"拾光 {APP_VERSION}")
        self.setWindowIcon(QIcon(_app_icon_path()))
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMinimumSize(1024, 700)
        self.setAcceptDrops(True)
        self._dragging = False
        self._corner_radius = 12
        self.settings = QSettings(APP_ORG, APP_NAME)
        self._theme_name = self.settings.value("theme", "dark") or "dark"
        self._last_dir = self.settings.value("last_dir", "") or ""
        if not self.settings.contains("geometry"):
            self.resize(1280, 820)
            self.move(100, 100)

        central = QWidget(); self.setCentralWidget(central)
        central.setAutoFillBackground(False)
        central.setAttribute(Qt.WA_TranslucentBackground)
        main_lay = QVBoxLayout(central); main_lay.setContentsMargins(0, 0, 0, 0); main_lay.setSpacing(0)

        # ── 玻璃背景层（大椭圆光晕）──
        self._bg = GlassBackground(central)
        self._bg.lower()
        self._current_theme = "dark"

        # ── 自定义标题栏 ──
        title_bar = QFrame(); title_bar.setObjectName("TitleBar")
        title_bar.setAttribute(Qt.WA_TranslucentBackground)
        title_bar.setAutoFillBackground(False)
        title_bar.setContextMenuPolicy(Qt.CustomContextMenu)
        title_bar.customContextMenuRequested.connect(
            lambda p: self._show_title_menu(title_bar.mapToGlobal(p)))
        title_lay = QHBoxLayout(title_bar); title_lay.setContentsMargins(0, 0, 0, 0); title_lay.setSpacing(0)
        logo = QLabel()
        logo.setPixmap(QIcon(_app_icon_path()).pixmap(20, 20))
        title_lay.addWidget(logo)
        title_label = QLabel(f"拾光 {APP_VERSION}"); title_label.setObjectName("TitleLabel")
        title_lay.addWidget(title_label)
        title_lay.addStretch()
        ink = TOKENS[self._theme_name]["text2"]
        self._theme_btn = QPushButton()
        self._theme_btn.setObjectName("WinBtn")
        self._theme_btn.setIcon(_svg_icon("moon" if self._theme_name == "dark" else "sun", ink))
        self._theme_btn.setIconSize(QSize(16, 16))
        self._theme_btn.setToolTip("切换深色/浅色主题")
        self._theme_btn.setCursor(Qt.PointingHandCursor)
        self._theme_btn.setFocusPolicy(Qt.NoFocus)
        self._theme_btn.clicked.connect(self._toggle_theme)
        title_lay.addWidget(self._theme_btn)
        btn_min = QPushButton(); btn_min.setObjectName("WinBtn")
        btn_min.setIcon(_svg_icon("min", ink)); btn_min.setIconSize(QSize(16, 16))
        btn_min.setToolTip("最小化")
        btn_max = QPushButton(); btn_max.setObjectName("WinBtn")
        btn_max.setIcon(_svg_icon("max", ink)); btn_max.setIconSize(QSize(16, 16))
        btn_max.setToolTip("最大化")
        btn_close = QPushButton()
        btn_close.setObjectName("WinBtnClose")
        btn_close.setIcon(_svg_icon("close", ink)); btn_close.setIconSize(QSize(16, 16))
        btn_close.setToolTip("关闭")
        self._win_icons = [(btn_min, "min"), (btn_max, "max"), (btn_close, "close")]
        btn_min.clicked.connect(self.showMinimized)
        btn_max.clicked.connect(self._toggle_max)
        btn_close.clicked.connect(self.close)
        for b in (btn_min, btn_max, btn_close):
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            title_lay.addWidget(b)
        self._btn_max = btn_max
        main_lay.addWidget(title_bar)

        # ── 主体区域 ──
        body = QWidget()
        body.setAttribute(Qt.WA_TranslucentBackground)
        body.setAutoFillBackground(False)
        root = QHBoxLayout(body); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)

        # ── 侧边栏 ──
        side = QFrame(); side.setObjectName("SideBar"); side.setFixedWidth(160)
        side_lay = QVBoxLayout(side); side_lay.setContentsMargins(8, 16, 8, 8); side_lay.setSpacing(4)

        # 侧边栏投影
        self._side_shadow = QGraphicsDropShadowEffect()
        self._side_shadow.setBlurRadius(30)
        self._side_shadow.setColor(QColor(0, 0, 0, 120))
        self._side_shadow.setOffset(3, 0)
        side.setGraphicsEffect(self._side_shadow)

        self.nav_btns = []
        self._nav_icons = []
        nav_items = [("浏览", "browse"), ("拼图", "collage"), ("压缩", "compress"),
                     ("编辑", "edit"), ("批处理", "batch")]
        for i, (label, icon_name) in enumerate(nav_items):
            b = AnimatedButton(label); b.setObjectName("SideBtn"); b.setCheckable(True)
            b.setIcon(_svg_icon(icon_name, TOKENS[self._theme_name]["text2"]))
            b.setIconSize(QSize(16, 16))
            b.clicked.connect(lambda checked, idx=i: self.switch_page(idx))
            side_lay.addWidget(b); self.nav_btns.append(b)
            self._nav_icons.append((b, icon_name))
        b_about = AnimatedButton("关于"); b_about.setObjectName("SideBtn")
        b_about.setIcon(_svg_icon("about", TOKENS[self._theme_name]["text2"]))
        b_about.setIconSize(QSize(16, 16))
        b_about.clicked.connect(self._show_about)
        side_lay.addStretch()
        side_lay.addWidget(b_about)
        self._nav_icons.append((b_about, "about"))

        # ── 右侧内容区 ──
        right = QWidget()
        right_lay = QVBoxLayout(right); right_lay.setContentsMargins(0, 0, 0, 0); right_lay.setSpacing(0)
        self.stack = QStackedWidget()
        self.stack.addWidget(ViewerPage(self))
        self.stack.addWidget(CollagePage(self))
        self.stack.addWidget(CompressPage(self))
        self.stack.addWidget(EditPage(self))
        self.stack.addWidget(BatchPage(self))
        right_lay.addWidget(self.stack)
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self._status_label = QLabel("就绪")
        self._status_label.setObjectName("StatusLabel")
        self.status.addWidget(self._status_label, 1)
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(lambda: self._status_label.setText("就绪"))
        root.addWidget(side)
        root.addWidget(right, stretch=1)
        main_lay.addWidget(body, stretch=1)
        self.switch_page(0)
        viewer = self.stack.widget(0)
        if self._last_dir and os.path.isdir(self._last_dir):
            viewer.current_folder = self._last_dir
        self._apply_theme(self._theme_name)
        self._setup_shortcuts()
        self._check_version_update()
        self._restore_window_state()

    # ── 版本更新提示：状态存用户数据目录，写失败也不会反复弹 ──
    def _check_version_update(self):
        state = _load_state()
        if str(state.get("last_version", "")) == APP_VERSION:
            return
        state["last_version"] = APP_VERSION
        _save_state(state)
        QMessageBox.information(
            self, f"拾光 {APP_VERSION} 更新内容",
            f"<h3>拾光 {APP_VERSION}</h3>" +
            "".join(f"<p>· {t}</p>" for t in CHANGELOG.get(APP_VERSION, [])))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_bg'):
            self._bg.setGeometry(self.centralWidget().rect())
            self._bg.update()
        self._apply_round_mask()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self._apply_round_mask()
            if hasattr(self, "_btn_max"):
                self._btn_max.setText("\u29c9" if self.isMaximized() else "\u25a1")

    def _apply_round_mask(self):
        """最大化时取消圆角掩码，普通态才套圆角，避免四角缺口与重绘闪烁"""
        if self.isMaximized() or self.isFullScreen():
            self.clearMask()
            return
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, self.width(), self.height()),
                            self._corner_radius, self._corner_radius)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def nativeEvent(self, eventType, message):
        """无边框窗口的边缘缩放：把 8px 热区映射为系统命中测试结果"""
        if sys.platform == "win32" and eventType == b"windows_generic_MSG" \
                and not self.isMaximized() and not self.isFullScreen():
            try:
                import ctypes
                from ctypes import wintypes
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x0084:  # WM_NCHITTEST
                    x = ctypes.c_short(msg.lParam & 0xFFFF).value
                    y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                    dpr = self.devicePixelRatioF() or 1.0
                    x, y = x / dpr, y / dpr
                    g = self.geometry()
                    b = 8
                    left = x < g.left() + b
                    right = x >= g.right() - b
                    top = y < g.top() + b
                    bottom = y >= g.bottom() - b
                    if left and top:
                        return True, 13
                    if right and top:
                        return True, 14
                    if left and bottom:
                        return True, 16
                    if right and bottom:
                        return True, 17
                    if left:
                        return True, 10
                    if right:
                        return True, 11
                    if top:
                        return True, 12
                    if bottom:
                        return True, 15
            except Exception:
                log.debug("WM_NCHITTEST 处理失败", exc_info=True)
        return super().nativeEvent(eventType, message)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() <= 44:
            self._toggle_max()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() <= 40:
            self._dragging = True
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._dragging:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._dragging = False

    def _toggle_max(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        ink = TOKENS[self._current_theme]["text2"]
        self._btn_max.setIcon(_svg_icon("restore" if self.isMaximized() else "max", ink))
        self._win_icons = [(b, "restore" if (n == "max" and self.isMaximized()) else n)
                           for b, n in self._win_icons]
        self._apply_round_mask()

    def _show_title_menu(self, pos):
        """标题栏右键系统菜单：无边框窗口下补回最小化/最大化/关闭入口"""
        menu = QMenu(self)
        _style_menu(menu)
        act_restore = menu.addAction("还原")
        act_restore.setEnabled(self.isMaximized() or self.isFullScreen())
        act_min = menu.addAction("最小化")
        act_max = menu.addAction("最大化")
        act_max.setEnabled(not self.isMaximized())
        menu.addSeparator()
        act_close = menu.addAction("关闭")
        act = menu.exec(pos)
        if act == act_restore:
            self.showNormal()
            ink = TOKENS[self._current_theme]["text2"]
            self._btn_max.setIcon(_svg_icon("max", ink))
            self._apply_round_mask()
        elif act == act_min:
            self.showMinimized()
        elif act == act_max:
            self._toggle_max()
        elif act == act_close:
            self.close()

    def switch_page(self, idx):
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate(self.nav_btns):
            b.setChecked(i == idx)
        page = self.stack.widget(idx)
        if isinstance(page, ViewerPage):
            page.preview.update()

    def _show_about(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("关于 拾光")
        dlg.setMinimumWidth(460)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.setSpacing(10)
        title = QLabel(f"拾光 {APP_VERSION}")
        title.setObjectName("DisplayTitle")
        lay.addWidget(title)
        desc = QLabel("纯本地离线的图片查看与编辑工具\n浏览 · 拼图 · 压缩 · 编辑 · 批处理")
        desc.setObjectName("SecondaryLabel")
        lay.addWidget(desc)
        info = QLabel(
            f"PySide6 {PYSIDE_VERSION} · Pillow {PIL_VERSION} · onnxruntime（本地推理）\n"
            f"日志目录：{LOG_DIR}")
        info.setObjectName("HintLabel")
        info.setWordWrap(True)
        info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(info)
        lic = QLabel(
            "本项目以 MIT 许可发布，可自由使用、修改与分发（保留版权与许可声明）。\n"
            "第三方组件与模型权重遵循各自许可，详见 README 的许可说明。")
        lic.setObjectName("HintLabel")
        lic.setWordWrap(True)
        lay.addWidget(lic)
        row = QHBoxLayout(); row.setSpacing(8)
        b_log = QPushButton("打开日志目录"); b_log.setObjectName("TopBtn")
        b_log.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(LOG_DIR)))
        b_help = QPushButton("帮助"); b_help.setObjectName("TopBtn")
        b_help.clicked.connect(self._show_help)
        row.addWidget(b_log); row.addWidget(b_help); row.addStretch()
        lay.addLayout(row)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(dlg.reject)
        box.accepted.connect(dlg.accept)
        lay.addWidget(box)
        dlg.exec()

    def _show_help(self):
        QMessageBox.information(
            self, "帮助",
            "<h3>常用操作</h3>"
            "<p>Ctrl+1 ~ Ctrl+5：切换页面 · Ctrl+O：打开 · Ctrl+S：保存</p>"
            "<p>编辑页：Ctrl+Z 撤销 · Ctrl+Y 重做 · Esc 取消 AI 任务</p>"
            "<p>浏览页：滚轮切图 · Ctrl+滚轮缩放 · 双击 1:1 / 适应 · 空格全屏</p>"
            "<p>把图片或文件夹直接拖进窗口即可导入</p>"
            f"<p>日志目录：{LOG_DIR}</p>")

    def _setup_shortcuts(self):
        def _edit(method):
            page = self.page("EditPage")
            return getattr(page, method) if page is not None else (lambda: None)
        pairs = [
            ("Ctrl+O", self._open_in_current),
            ("Ctrl+S", _edit("_save")),
            ("Ctrl+Z", _edit("_undo")),
            ("Ctrl+Y", _edit("_redo")),
            ("F1", self._show_help),
            ("Esc", self._exit_fullscreen),
        ]
        self._shortcuts = []
        for keys, fn in pairs:
            sc = QShortcut(QKeySequence(keys), self)
            sc.activated.connect(fn)
            self._shortcuts.append(sc)
        for i in range(5):
            sc = QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self)
            sc.activated.connect(lambda idx=i: self.switch_page(idx))
            self._shortcuts.append(sc)

    def _exit_fullscreen(self):
        """Esc 退出全屏；非全屏时无副作用"""
        if self.isFullScreen():
            self.showNormal()
            self._apply_round_mask()

    def _open_in_current(self):
        idx = self.stack.currentIndex()
        page = self.stack.widget(idx)
        if idx == 0:
            page.open_files()
        elif idx == 1:
            page._add_images()
        elif idx == 2:
            page._add_files()
        elif idx == 3:
            page._open()
        elif idx == 4:
            page._pick_src()

    def _restore_window_state(self):
        geo = self.settings.value("geometry")
        if not geo:
            return
        self.restoreGeometry(geo)
        r = self.frameGeometry()
        if not any(s.availableGeometry().intersects(r) for s in QApplication.screens()):
            self.resize(1280, 820)
            self.move(100, 100)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        files = [p for p in paths if os.path.isfile(p) and _is_image_file(p)]
        dirs = [p for p in paths if os.path.isdir(p)]
        idx = self.stack.currentIndex()
        if files and idx == 1:
            self.stack.widget(1).add_paths(files)
        elif files and idx == 3:
            self.stack.widget(3)._load(files[0])
        elif files:
            self.stack.widget(0)._fill_folder(os.path.dirname(files[0]), select=files[0])
            self.switch_page(0)
        elif dirs:
            self.stack.widget(0)._fill_folder(dirs[0])
            self.switch_page(0)
        else:
            self.set_status("拖入的内容里没有可用的图片", "warn")
        e.acceptProposedAction()

    def closeEvent(self, e):
        self.settings.setValue("theme", self._current_theme)
        self.settings.setValue("geometry", self.saveGeometry())
        viewer = self.stack.widget(0)
        if getattr(viewer, "current_folder", ""):
            self.settings.setValue("last_dir", viewer.current_folder)
        for name in ("CompressPage", "CollagePage", "EditPage", "BatchPage"):
            p = self.page(name)
            if p is not None and hasattr(p, "save_settings"):
                try:
                    p.save_settings()
                except Exception:
                    log.warning("保存 %s 参数失败", name, exc_info=True)
        for p in (self.stack.widget(2), self.stack.widget(3), self.stack.widget(4)):
            w = getattr(p, "_worker", None)
            if w is not None and w.isRunning():
                w.cancel()
                w.wait(300)
        super().closeEvent(e)

    def set_status(self, msg, kind="info"):
        """状态栏提示：kind 取 info / success / warn / error，用于着色与停留时长"""
        if not hasattr(self, "_status_label"):
            self.statusBar().showMessage(msg, 6000)
            return
        t = TOKENS[self._current_theme]
        color = {"info": t["text2"], "success": t["success"],
                 "warn": t["warning"], "error": t["danger"]}.get(kind, t["text2"])
        self._status_label.setStyleSheet(f"color: {color};")
        self._status_label.setText(msg)
        self._status_timer.start(6000)

    def _toggle_theme(self):
        self._current_theme = "light" if self._current_theme == "dark" else "dark"
        self._apply_theme(self._current_theme)

    def _apply_theme(self, theme):
        qss = build_qss(theme)
        app = QApplication.instance()
        app._current_theme = theme
        app.setStyleSheet(qss)

        # 更新背景
        if hasattr(self, '_bg'):
            self._bg.set_theme(theme)
            self._bg.update()

        # 更新调色板
        if theme == "dark":
            pal = QPalette()
            pal.setColor(QPalette.Window, QColor("#0a0a1a"))
            pal.setColor(QPalette.WindowText, QColor(255, 255, 255, 200))
            pal.setColor(QPalette.Base, QColor("#0f0f2a"))
            pal.setColor(QPalette.AlternateBase, QColor("#15152e"))
            pal.setColor(QPalette.Text, QColor(255, 255, 255, 210))
            pal.setColor(QPalette.Button, QColor("#1a1a3a"))
            pal.setColor(QPalette.ButtonText, QColor(255, 255, 255, 200))
            pal.setColor(QPalette.Highlight, QColor(111, 111, 255))
            pal.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
        else:
            pal = QPalette()
            pal.setColor(QPalette.Window, QColor("#f4f5fa"))
            pal.setColor(QPalette.WindowText, QColor(0, 0, 0, 180))
            pal.setColor(QPalette.Base, QColor("#ffffff"))
            pal.setColor(QPalette.AlternateBase, QColor("#f0f1f6"))
            pal.setColor(QPalette.Text, QColor(0, 0, 0, 200))
            pal.setColor(QPalette.Button, QColor("#ffffff"))
            pal.setColor(QPalette.ButtonText, QColor(0, 0, 0, 180))
            pal.setColor(QPalette.Highlight, QColor(111, 111, 255))
            pal.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
        QApplication.instance().setPalette(pal)

        # 更新图标与自绘控件
        self._refresh_icons(theme)
        for stage in self.findChildren(ImageStage):
            stage.update()

        # 更新侧边栏阴影
        if hasattr(self, '_side_shadow'):
            self._side_shadow.setColor(QColor(0, 0, 0, 60 if theme == "light" else 120))

        self.update()
        self._refresh_inline_styles(theme)
        if hasattr(self, "settings"):
            self.settings.setValue("theme", theme)
        if hasattr(self, "_status_label"):
            self.set_status("就绪")

    def page(self, name):
        """按类名取页面，避免硬编码 stack 索引"""
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            if name in type(w).__name__:
                return w
        return None

    def _refresh_icons(self, theme):
        ink = TOKENS[theme]["text2"]
        if hasattr(self, "_theme_btn"):
            self._theme_btn.setIcon(_svg_icon("sun" if theme == "light" else "moon", ink))
        for btn, name in getattr(self, "_win_icons", []):
            btn.setIcon(_svg_icon(name, ink))
        for btn, name in getattr(self, "_nav_icons", []):
            btn.setIcon(_svg_icon(name, ink))
        # 各页面登记的图标（如拼图上移/下移）随主题重着色
        for i in range(self.stack.count()):
            for btn, name in getattr(self.stack.widget(i), "_page_icons", []):
                btn.setIcon(_svg_icon(name, ink))
        viewer = self.page("ViewerPage")
        if viewer is not None:
            for i in range(viewer.file_list.count()):
                it = viewer.file_list.item(i)
                if it.data(Qt.UserRole + 1) in ("dir", "up"):
                    it.setIcon(_svg_icon("folder", ink))

    def _refresh_inline_styles(self, theme):
        edit_page = self.page("EditPage")
        if edit_page is not None and hasattr(edit_page, "color_btn"):
            edit_page.color_btn.setStyleSheet(
                f"background:{edit_page.draw_color}; border-radius:8px;"
                " border:1px solid rgba(128,128,128,0.3);")
            edit_page.twm_color_btn.setStyleSheet(
                f"background:{edit_page.twm_color}; border-radius:8px;"
                " border:1px solid rgba(128,128,128,0.3);")
            if hasattr(edit_page, "_refresh_id_chips"):
                edit_page._refresh_id_chips()
            for w in [edit_page, edit_page.scroll]:
                w.style().unpolish(w)
                w.style().polish(w)
        collage = self.page("CollagePage")
        if collage is not None and hasattr(collage, "_update_bg_btn"):
            collage._update_bg_btn()

if __name__ == "__main__":
    log.info("=" * 56)
    log.info(f"拾光 {APP_VERSION} 启动")
    log.info(f"打包运行: {getattr(sys, 'frozen', False)}   可执行: {sys.executable}")
    log.info(f"Python: {sys.version.split()[0]}   平台: {sys.platform}")
    log.info(f"日志目录: {LOG_DIR}")
    try:
        _bd = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        _biref = os.path.join(_bd, "models", "birefnet", "model.onnx")
        _rmbg = os.path.join(_bd, "models", "rmbg", "model.onnx")
        _u2 = os.path.join(_bd, "models", "u2net", "u2net.onnx")
        if os.path.exists(_biref):
            log.info(f"抠图模型(BiRefNet-Portrait): {_biref}  存在=True")
        elif os.path.exists(_rmbg):
            log.info(f"抠图模型(回退RMBG-1.4): {_rmbg}  存在=True")
        elif os.path.exists(_u2):
            log.info(f"抠图模型(回退u2net): {_u2}  存在=True")
        else:
            log.info(f"抠图模型: 未找到 BiRefNet/RMBG/u2net（{_biref} / {_rmbg} / {_u2}）")
    except Exception as _e:
        log.info(f"抠图模型检查失败: {_e}")

    app = QApplication(sys.argv)
    # 统一弹窗风格：文件/颜色对话框走 Qt 自绘，才能套用同一套 QSS
    app.setAttribute(Qt.AA_DontUseNativeDialogs, True)
    app.setStyle("Fusion")
    app._current_theme = "dark"
    font = QFont("Microsoft YaHei UI", 9)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(font)
    app.setStyleSheet(build_qss("dark"))

    dark_palette = app.palette()
    dark_palette.setColor(QPalette.Window, QColor("#0a0a1a"))
    dark_palette.setColor(QPalette.WindowText, QColor(255, 255, 255, 200))
    dark_palette.setColor(QPalette.Base, QColor("#0f0f2a"))
    dark_palette.setColor(QPalette.AlternateBase, QColor("#15152e"))
    dark_palette.setColor(QPalette.ToolTipBase, QColor(255, 255, 255))
    dark_palette.setColor(QPalette.ToolTipText, QColor(255, 255, 255))
    dark_palette.setColor(QPalette.Text, QColor(255, 255, 255, 210))
    dark_palette.setColor(QPalette.Button, QColor("#1a1a3a"))
    dark_palette.setColor(QPalette.ButtonText, QColor(255, 255, 255, 200))
    dark_palette.setColor(QPalette.BrightText, QColor(255, 255, 255))
    dark_palette.setColor(QPalette.Highlight, QColor(111, 111, 255))
    dark_palette.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    app.setPalette(dark_palette)

    win = MainWindow()
    win.show()
    sys.exit(app.exec())




