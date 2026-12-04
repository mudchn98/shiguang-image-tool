# -*- coding: utf-8 -*-
"""生成三套 UI 视觉方案的对照截图（离屏渲染）。

输出：d:\\VibeCoding\\shiguang\\ui-preview\\
  1-paper/ light-viewer.png light-edit.png dark-viewer.png dark-edit.png
  2-mist/  ...
  3-studio/ ...
  index.html  三套方案并排对照

只用于挑方向：应用主代码（main_qt.py）未改动，功能逻辑不变。
"""
import os
import sys
import tempfile

# 用真实 windows 平台渲染（字体回退完整、中文可读），窗口设 WA_DontShowOnScreen 不出现在桌面上
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
os.environ["QT_SCALE_FACTOR"] = "1"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP_DIR)

TMP = tempfile.mkdtemp(prefix="shiguang_ui_")
os.environ["USERPROFILE"] = TMP
os.environ["HOME"] = TMP

import main_qt  # noqa: E402

main_qt._data_dir = lambda: TMP


class _MsgStub:
    @staticmethod
    def information(*a, **k):
        return 0

    @staticmethod
    def warning(*a, **k):
        return 0

    @staticmethod
    def critical(*a, **k):
        return 0

    @staticmethod
    def about(*a, **k):
        return 0


main_qt.QMessageBox = _MsgStub

from PIL import Image  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import ui_skins  # noqa: E402

OUT_ROOT = r"d:\VibeCoding\shiguang\ui-preview"

WALLPAPER_DIR = r"C:\Windows\Web"
SAMPLES = [
    ("晨湖日出.jpg", os.path.join(WALLPAPER_DIR, r"Screen\img102.jpg")),
    ("雪山湖畔.jpg", os.path.join(WALLPAPER_DIR, r"Wallpaper\ThemeC\img29.jpg")),
    ("高原湖面.jpg", os.path.join(WALLPAPER_DIR, r"Wallpaper\ThemeC\img31.jpg")),
    ("黎明静水.jpg", os.path.join(WALLPAPER_DIR, r"Wallpaper\ThemeC\img28.jpg")),
    ("暮色湖岸.jpg", os.path.join(WALLPAPER_DIR, r"Wallpaper\ThemeC\img30.jpg")),
    ("夜色光晕.jpg", os.path.join(WALLPAPER_DIR, r"Wallpaper\ThemeA\img23.jpg")),
]

# 离屏平台的字体库为空；这里额外注册系统中文字体做兜底
FONT_FILES = ("msyh.ttc", "msyhbd.ttc", "simhei.ttf", "consola.ttf",
              "segoeui.ttf", "seguisym.ttf", "seguiemj.ttf")


def load_fonts():
    from PySide6.QtGui import QFontDatabase
    for fn in FONT_FILES:
        p = os.path.join(r"C:\Windows\Fonts", fn)
        if os.path.exists(p):
            QFontDatabase.addApplicationFont(p)


def prepare_samples():
    d = os.path.join(TMP, "样片")
    os.makedirs(d, exist_ok=True)
    paths = []
    for name, src in SAMPLES:
        dst = os.path.join(d, name)
        try:
            with Image.open(src) as im:
                im = im.convert("RGB")
                im.thumbnail((1920, 1920), Image.LANCZOS)
                im.save(dst, "JPEG", quality=92)
        except Exception:
            # 系统壁纸缺失时用渐变占位，保证脚本可跑
            img = Image.new("RGB", (1600, 1067), (120, 140, 160))
            img.save(dst, "JPEG", quality=90)
        paths.append(dst)
    return d, paths


def compose(pixmap, out_path, pad=36, bg="#E7EAF0"):
    """把带透明边距的窗口截图放到中性底色上，便于查看阴影与圆角。"""
    tmp = os.path.join(TMP, "_raw.png")
    pixmap.save(tmp, "PNG")
    with Image.open(tmp) as shot:
        shot = shot.convert("RGBA")
        w, h = shot.size
        canvas = Image.new("RGB", (w + pad * 2, h + pad * 2), bg)
        canvas.paste(shot, (pad, pad), shot)
        canvas.save(out_path, "PNG", optimize=True)


def render(skin, theme, folder, app, samples_dir, sample_paths, results):
    win = main_qt.MainWindow()
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    win.resize(1280, 820)
    ui_skins.apply_skin(app, win, skin, theme)
    win.show()
    app.processEvents()

    # ── 浏览页 ──
    viewer = win.stack.widget(0)
    viewer._fill_folder(samples_dir, select=sample_paths[0])
    app.processEvents()
    viewer.show_image(viewer.file_list.currentItem(), None)
    app.processEvents()
    shot = win.grab()
    viewer_path = os.path.join(OUT_ROOT, folder, f"{theme}-viewer.png")
    os.makedirs(os.path.dirname(viewer_path), exist_ok=True)
    compose(shot, viewer_path)

    # ── 编辑页 ──
    win.switch_page(3)
    editor = win.stack.widget(3)
    editor._load(sample_paths[1])
    # 截图里不想出现横向滚动条：内容宽度与视口只差几个像素
    editor.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    app.processEvents()
    shot = win.grab()
    edit_path = os.path.join(OUT_ROOT, folder, f"{theme}-edit.png")
    compose(shot, edit_path)

    win.close()
    results.append((skin, theme, viewer_path, edit_path))
    print(f"[OK] {skin} / {theme}")


def write_index(results):
    rows = []
    for skin in ui_skins.SKIN_ORDER:
        s = ui_skins.SKINS[skin]
        items = [r for r in results if r[0] == skin]
        rel = os.path.relpath(os.path.dirname(items[0][2]), OUT_ROOT).replace("\\", "/")
        cards = ""
        for _, theme, viewer_path, edit_path in items:
            zh = "浅色" if theme == "light" else "深色"
            v = "/".join([rel, os.path.basename(viewer_path)])
            e = "/".join([rel, os.path.basename(edit_path)])
            cards += f"""
      <div class="pair">
        <div class="shot"><img src="{v}" alt="{zh} 浏览页"><span>{zh} · 浏览</span></div>
        <div class="shot"><img src="{e}" alt="{zh} 编辑页"><span>{zh} · 编辑</span></div>
      </div>"""
        rows.append(f"""
  <section>
    <h2>{s['label']}</h2>
    <p>{s['desc']}</p>
    <div class="grid">{cards}
    </div>
  </section>""")

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>拾光 UI 方向对照</title>
<style>
  body {{ background: #F3F5F8; color: #1B2432; font-family: "Microsoft YaHei UI", sans-serif; margin: 0; padding: 40px 48px 72px; }}
  h1 {{ font-size: 26px; margin: 0 0 6px; letter-spacing: 1px; }}
  .sub {{ color: #6B7688; font-size: 14px; margin: 0 0 36px; }}
  section {{ margin-bottom: 56px; }}
  h2 {{ font-size: 20px; margin: 0 0 4px; }}
  section p {{ color: #5B6A7E; font-size: 14px; margin: 0 0 18px; }}
  .grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }}
  .pair {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; grid-column: 1 / -1; }}
  .shot {{ background: #fff; border: 1px solid #E1E6EE; border-radius: 12px; padding: 10px; box-shadow: 0 6px 18px rgba(27,36,50,0.06); }}
  .shot img {{ width: 100%; display: block; border-radius: 6px; }}
  .shot span {{ display: block; color: #6B7688; font-size: 12px; margin-top: 8px; text-align: center; }}
</style>
</head>
<body>
  <h1>拾光 · 界面方向对照</h1>
  <p class="sub">每套方向都给出深 / 浅两套主题的浏览页与编辑页。选定方向后，再全量铺到五个页面与关于 / 更新弹窗。</p>
{''.join(rows)}
</body>
</html>"""
    with open(os.path.join(OUT_ROOT, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)


def main():
    os.makedirs(OUT_ROOT, exist_ok=True)
    samples_dir, sample_paths = prepare_samples()

    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    load_fonts()

    results = []
    for idx, skin in enumerate(ui_skins.SKIN_ORDER):
        folder = f"{idx + 1}-{skin}"
        for theme in ("light", "dark"):
            render(skin, theme, folder, app, samples_dir, sample_paths, results)

    write_index(results)
    print(f"\n共 {len(results) * 2} 张截图 -> {OUT_ROOT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
