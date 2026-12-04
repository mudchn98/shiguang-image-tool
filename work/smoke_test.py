# -*- coding: utf-8 -*-
"""拾光 5.3 冒烟测试（离屏运行，不弹窗、不写源码目录）

覆盖：
  1. 语法编译、五个页面构造
  2. 12 种拼图布局的画布尺寸与每一格落图
  3. 拼图张数不足时拒绝出图
  4. 旋转保留已有编辑、重载/重置归零角度滑块
  5. 另存为 .jpeg
  6. 水印拖动坐标 + 撤销
  7. 压缩页删除原图后的体积刷新、压缩并删除原图
  8. 批处理“覆盖已存在文件”选项、转换并删除原图
  9. （--ai）抠图模型推理、证件照批处理换底

用法：
  python smoke_test.py            # 常规冒烟
  python smoke_test.py --ai       # 追加真实模型推理（约 10~30 秒）
"""
import argparse
import os
import sys
import tempfile
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP_DIR)

TMP = tempfile.mkdtemp(prefix="shiguang_smoke_")
# 日志与版本标记都落到临时目录，避免污染源码目录
os.environ["USERPROFILE"] = TMP
os.environ["HOME"] = TMP

import main_qt  # noqa: E402

main_qt._data_dir = lambda: TMP

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

# ── 拦截所有弹窗，避免离屏测试被模态框卡住 ──
_dialogs = []


class _MsgStub:
    @staticmethod
    def _pack(args):
        return "|".join(str(x) for x in args[1:3])

    @staticmethod
    def information(*a, **k):
        _dialogs.append(("info", _MsgStub._pack(a)))
        return 0

    @staticmethod
    def warning(*a, **k):
        _dialogs.append(("warn", _MsgStub._pack(a)))
        return 0

    @staticmethod
    def critical(*a, **k):
        _dialogs.append(("critical", _MsgStub._pack(a)))
        return 0


main_qt.QMessageBox = _MsgStub

_save_path = [""]


class _FileDialogStub:
    @staticmethod
    def getSaveFileName(*a, **k):
        return (_save_path[0], "")

    @staticmethod
    def getOpenFileName(*a, **k):
        return ("", "")

    @staticmethod
    def getOpenFileNames(*a, **k):
        return ([], "")

    @staticmethod
    def getExistingDirectory(*a, **k):
        return ""


main_qt.QFileDialog = _FileDialogStub

RESULTS = []


def check(name, fn):
    try:
        fn()
        RESULTS.append((name, True, ""))
        print(f"[PASS] {name}")
    except Exception as e:
        RESULTS.append((name, False, f"{type(e).__name__}: {e}"))
        print(f"[FAIL] {name} -> {type(e).__name__}: {e}")
        traceback.print_exc(limit=2)


def require(cond, msg):
    if not cond:
        raise AssertionError(msg)


def make_image(path, size, color):
    Image.new("RGB", size, color).save(path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ai", action="store_true", help="追加模型推理测试")
    ap.add_argument("--models", default="", help="模型源码目录（默认取 main_qt 所在目录）")
    args = ap.parse_args()

    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app._current_theme = "dark"
    app.setStyleSheet(main_qt.build_qss("dark"))

    print(f"Python {sys.version.split()[0]} | Qt {app.applicationVersion() or '?'} | 临时目录 {TMP}")

    win = main_qt.MainWindow()
    win.resize(1280, 820)
    win.show()
    app.processEvents()

    # ── 1. 页面构造 ──
    def test_pages():
        require(win.stack.count() == 5, f"页面数 {win.stack.count()} != 5")
        names = [type(win.stack.widget(i)).__name__ for i in range(5)]
        require(names == ["ViewerPage", "CollagePage", "CompressPage", "EditPage", "BatchPage"], f"页面顺序异常: {names}")
        for i in range(5):
            win.switch_page(i)
            app.processEvents()

    check("五个页面构造与切换", test_pages)

    collage = win.stack.widget(1)
    editor = win.stack.widget(3)
    compress = win.stack.widget(2)
    batch = win.stack.widget(4)

    # ── 2. 全部布局的画布尺寸与每格落图 ──
    COLORS = [
        (220, 30, 30), (30, 160, 60), (40, 80, 220), (230, 160, 20),
        (160, 40, 180), (20, 170, 170), (120, 80, 40), (240, 90, 140), (90, 90, 90),
    ]
    SIZES = [
        (400, 300), (300, 420), (500, 500), (360, 360), (420, 280),
        (300, 500), (480, 320), (320, 480), (400, 400),
    ]
    collage.images = [Image.new("RGB", s, c) for s, c in zip(SIZES, COLORS)]
    collage.paths = [f"mem_{i}.png" for i in range(len(COLORS))]
    collage.offsets = [[0, 0] for _ in COLORS]
    collage.bg_color = "#FFFFFF"
    collage.spacing_slider.setValue(8)
    collage.radius_slider.setValue(0)

    def expected_cells(cfg):
        cells = cfg.get("cells")
        if not cells:
            cells = [(c, r, 1, 1) for r in range(cfg["rows"]) for c in range(cfg["cols"])]
        return cells

    def test_each_layout():
        spacing = 8
        for name, cfg in main_qt.COLLAGE_LAYOUTS.items():
            cells = expected_cells(cfg)
            need = len(cells)
            imgs = collage.images[:need]
            cell_w = max(i.width for i in imgs)
            cell_h = max(i.height for i in imgs)
            want_w = cfg["cols"] * cell_w + spacing * (cfg["cols"] - 1)
            want_h = cfg["rows"] * cell_h + spacing * (cfg["rows"] - 1)
            collage.layout_var = name
            collage._on_layout_change(name)
            collage._generate()
            res = collage.result_img
            require(res is not None, f"{name}: 未生成结果")
            require(res.size == (want_w, want_h), f"{name}: 画布 {res.size} != 预期 {(want_w, want_h)}")
            for idx, (c, r, cs, rs) in enumerate(cells):
                x = c * (cell_w + spacing)
                y = r * (cell_h + spacing)
                w = cs * cell_w + (cs - 1) * spacing
                h = rs * cell_h + (rs - 1) * spacing
                require(x + w <= want_w and y + h <= want_h, f"{name}: 第 {idx} 格越界")
                px = res.getpixel((x + w // 2, y + h // 2))
                require(px == COLORS[idx], f"{name}: 第 {idx} 格中心 {px} != {COLORS[idx]}")

    check("12 种拼图布局逐格落图", test_each_layout)

    # ── 3. 张数不足拒绝出图 ──
    def test_not_enough_images():
        saved = collage.images
        collage.images = saved[:2]
        collage.layout_var = "9张·3×3"
        collage._on_layout_change("9张·3×3")
        collage.result_img = None
        _dialogs.clear()
        collage._generate()
        require(collage.result_img is None, "张数不足仍然出了图")
        require(any("需要" in str(t) for _, t in _dialogs), f"没有提示张数不足: {_dialogs}")
        collage.images = saved

    check("拼图张数不足时拦截", test_not_enough_images)

    # ── 4. 旋转保留已有编辑 ──
    rot_src = os.path.join(TMP, "rot.png")
    im = Image.new("RGBA", (120, 80), (255, 0, 0, 255))
    im.paste((0, 0, 255, 255), (60, 0, 120, 80))
    im.save(rot_src)

    def test_rotate_keeps_edits():
        editor._load(rot_src)
        d = ImageDraw.Draw(editor.base)
        d.rectangle([5, 5, 35, 25], fill=(0, 255, 0, 255))
        editor.angle_slider.setValue(20)
        editor._on_slider_release()
        rgb = editor.base.convert("RGB")
        green = sum(1 for p in rgb.getdata() if p[1] > 200 and p[0] < 60 and p[2] < 60)
        red = sum(1 for p in rgb.getdata() if p[0] > 200 and p[1] < 60 and p[2] < 60)
        require(editor.base.width > 120 or editor.base.height > 80, "旋转后画布没有扩展")
        require(green > 200, f"旋转后标注丢失（绿色像素 {green}）")
        require(red > 500, f"旋转后底图异常（红色像素 {red}）")

    check("旋转保留已有编辑", test_rotate_keeps_edits)

    # ── 4b. 重新载入 / 重置后角度滑块归零 ──
    def test_angle_slider_reset():
        editor.angle_slider.setValue(45)
        editor._load(rot_src)
        require(editor.angle_slider.value() == 0,
                f"重新载入后角度滑块未归零: {editor.angle_slider.value()}")
        editor.angle_slider.setValue(-30)
        editor._reset()
        require(editor.angle_slider.value() == 0,
                f"重置后角度滑块未归零: {editor.angle_slider.value()}")

    check("重新载入与重置归零角度滑块", test_angle_slider_reset)

    # ── 5. 另存为 .jpeg ──
    def test_save_jpeg():
        editor._load(rot_src)
        out = os.path.join(TMP, "saved.jpeg")
        _save_path[0] = out
        editor._save()
        require(os.path.exists(out), "没有生成 .jpeg 文件")
        with Image.open(out) as chk:
            chk.verify()

    check("另存为 .jpeg", test_save_jpeg)

    # ── 6. 水印拖动坐标 + 撤销 ──
    def test_wm_drag_and_undo():
        wm_src = os.path.join(TMP, "wm.png")
        Image.new("RGBA", (240, 160), (180, 180, 180, 255)).save(wm_src)
        editor._load(wm_src)
        wm = Image.new("RGBA", (40, 20), (0, 0, 0, 255))
        item = {"img": wm, "x": 90, "y": 70, "type": "text", "txt": "T"}
        editor.wm_items = [item]
        editor._sel_wm = item
        editor._push_undo()
        editor._disp_scale = 0.5
        editor._disp_off = (0, 0)
        canvas = editor.canvas
        press = QMouseEvent(QEvent.MouseButtonPress, QPointF(50, 40), QPointF(50, 40),
                            Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        canvas.mousePressEvent(press)
        require(editor._wm_drag is not None, "没有命中水印")
        move = QMouseEvent(QEvent.MouseMove, QPointF(60, 50), QPointF(60, 50),
                           Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        canvas.mouseMoveEvent(move)
        require(item["x"] == 110 and item["y"] == 90,
                f"拖动坐标错误: ({item['x']}, {item['y']})，应为 (110, 90)")
        release = QMouseEvent(QEvent.MouseButtonRelease, QPointF(60, 50), QPointF(60, 50),
                              Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        canvas.mouseReleaseEvent(release)
        editor._undo()
        require(editor.wm_items and editor.wm_items[0]["x"] == 90,
                f"撤销后水印位置未恢复: {editor.wm_items[0]['x'] if editor.wm_items else 'None'}")

    check("水印拖动与撤销", test_wm_drag_and_undo)

    # ── 7. 压缩页删除原图后的体积刷新 ──
    def test_compress_update_size():
        f1 = make_image(os.path.join(TMP, "c1.png"), (60, 40), (10, 20, 30))
        f2 = make_image(os.path.join(TMP, "c2.png"), (60, 40), (30, 20, 10))
        compress.files = [f1, f2]
        compress._update_size()
        os.remove(f1)
        compress._update_size()
        require("1 个文件" in compress.size_label.text(), f"体积标签未刷新: {compress.size_label.text()}")

    check("压缩列表删除原图后刷新", test_compress_update_size)

    # ── 7b. 压缩并删除原图（验证文件句柄已释放） ──
    def test_compress_delete_original():
        src = make_image(os.path.join(TMP, "del_src.jpg"), (120, 90), (40, 90, 160))
        compress.files = [src]
        compress._sync_file_list()
        compress.same_dir_rb.setChecked(True)
        compress.suffix_edit.setText("_min")
        compress.del_cb.setChecked(True)
        compress.resize_cb.setChecked(False)
        compress.quality_slider.setValue(60)
        compress._compress()
        out = os.path.join(TMP, "del_src_min.jpg")
        require(os.path.exists(out), "压缩输出不存在")
        require(not os.path.exists(src), "开启删除原图后原文件仍在（文件句柄未关闭？）")
        compress.del_cb.setChecked(False)

    check("压缩并删除原图", test_compress_delete_original)

    # ── 8. 批处理“覆盖已存在文件” ──
    def test_batch_overwrite():
        src = os.path.join(TMP, "batch_src")
        out = os.path.join(TMP, "batch_out")
        os.makedirs(src, exist_ok=True)
        os.makedirs(out, exist_ok=True)
        make_image(os.path.join(src, "a.png"), (80, 60), (200, 10, 10))
        make_image(os.path.join(src, "b.png"), (80, 60), (10, 200, 10))
        batch.src_edit.setText(src)
        batch.out_edit.setText(out)
        batch.subdir_chk.setChecked(False)
        batch.task_group.button(0).setChecked(True)
        batch.overwrite_chk.setChecked(False)
        batch._run_batch()
        require(os.path.exists(os.path.join(out, "a.jpg")), "首次批处理没有输出")
        batch._run_batch()
        log_text = batch.log_text.toPlainText()
        require("跳过" in log_text, f"未勾选覆盖时没有跳过已存在文件，日志:\n{log_text}")

    check("批处理覆盖选项", test_batch_overwrite)

    # ── 8b. 格式转换并删除原图 ──
    def test_batch_convert_delete():
        src = os.path.join(TMP, "conv_src")
        out = os.path.join(TMP, "conv_out")
        os.makedirs(src, exist_ok=True)
        os.makedirs(out, exist_ok=True)
        f = make_image(os.path.join(src, "conv.jpg"), (64, 48), (200, 120, 40))
        batch.src_edit.setText(src)
        batch.out_edit.setText(out)
        batch.subdir_chk.setChecked(False)
        batch.task_group.button(2).setChecked(True)
        batch._on_task_change()
        batch.overwrite_chk.setChecked(True)
        batch.fmt_combo.setCurrentText("PNG (.png)")
        batch.del_orig.setChecked(True)
        batch._run_batch()
        require(os.path.exists(os.path.join(out, "conv.png")), "转换输出不存在")
        require(not os.path.exists(f), "转换后原文件仍在（文件句柄未关闭？）")
        batch.del_orig.setChecked(False)

    check("批处理转换并删除原图", test_batch_convert_delete)

    # ── 9. AI 推理（可选） ──
    if args.ai:
        def test_ai_mask():
            models_src = args.models or "D:\\Apps\\OneDrive\\Obsidian仓库\\20 Topics\\22 Coding\\22-1 拾光-图像软件\\源码-5.3"
            if not os.path.isdir(os.path.join(APP_DIR, "models")):
                main_qt.__file__ = os.path.join(models_src, "main_qt.py")
            img = Image.new("RGB", (512, 512), (235, 235, 235))
            d = ImageDraw.Draw(img)
            d.ellipse([150, 80, 370, 460], fill=(70, 90, 140))
            d.ellipse([210, 110, 310, 210], fill=(225, 190, 160))
            mask = main_qt.infer_subject_mask(img)
            require(mask.size == (512, 512) and mask.mode == "L", f"蒙版异常: {mask.size} {mask.mode}")
            require(mask.getbbox() is not None, "蒙版全空")

        check("AI 抠图推理", test_ai_mask)

        def test_ai_idphoto_batch():
            src = os.path.join(TMP, "id_src")
            out = os.path.join(TMP, "id_out")
            os.makedirs(src, exist_ok=True)
            os.makedirs(out, exist_ok=True)
            img = Image.new("RGB", (400, 520), (240, 240, 240))
            d = ImageDraw.Draw(img)
            d.ellipse([90, 40, 310, 470], fill=(70, 90, 140))
            d.ellipse([160, 80, 240, 170], fill=(225, 190, 160))
            img.save(os.path.join(src, "p.png"))
            batch.src_edit.setText(src)
            batch.out_edit.setText(out)
            batch.subdir_chk.setChecked(False)
            batch.task_group.button(3).setChecked(True)
            batch._on_task_change()
            batch.overwrite_chk.setChecked(True)
            batch.bg_combo.setCurrentText("蓝色")
            batch.auto_crop.setChecked(True)
            batch._run_batch()
            outp = os.path.join(out, "p_证件照.jpg")
            require(os.path.exists(outp), f"证件照未生成，日志:\n{batch.log_text.toPlainText()}")
            want = main_qt.PHOTO_SIZES[batch.size_combo.currentText()]
            with Image.open(outp) as chk:
                require(chk.size == want, f"证件照尺寸 {chk.size} != {want}")
                px = chk.convert("RGB").getpixel((2, 2))
            require(abs(px[0] - 0) < 40 and abs(px[1] - 128) < 60 and px[2] > 200,
                    f"证件照角落不是蓝色底: {px}")
            require("AI 换底" in batch.log_text.toPlainText(), "log 中没有 AI 换底标记")

        check("AI 证件照批处理换底", test_ai_idphoto_batch)

    failed = [r for r in RESULTS if not r[1]]
    print("\n" + "=" * 56)
    print(f"通过 {len(RESULTS) - len(failed)}/{len(RESULTS)}，失败 {len(failed)}")
    for name, ok, err in failed:
        print(f"  FAIL {name}: {err}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
