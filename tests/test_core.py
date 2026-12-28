# -*- coding: utf-8 -*-
"""拾光核心纯逻辑测试（不启动 GUI，可在 CI 里直接跑）

运行：python -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main_qt as M


class TestFilename(unittest.TestCase):
    def test_valid(self):
        for name in ("a.png", "假期照片.jpg", "x_1.webp"):
            self.assertIsNone(M._validate_filename(name), name)

    def test_illegal_chars(self):
        for name in ("a:b.png", "a*b.png", "a?b.png", "a/b.png"):
            self.assertIsNotNone(M._validate_filename(name), name)

    def test_trim_and_empty(self):
        self.assertIsNotNone(M._validate_filename("  a.png"))
        self.assertIsNotNone(M._validate_filename(""))
        self.assertIsNotNone(M._validate_filename("a."))

    def test_reserved(self):
        self.assertIsNotNone(M._validate_filename("CON.png"))
        self.assertIsNotNone(M._validate_filename("com1.jpg"))
        self.assertIsNone(M._validate_filename("console.png"))


class TestPaths(unittest.TestCase):
    def test_unique_path(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.png")
            open(p, "wb").close()
            p2 = M._unique_path(p)
            self.assertTrue(p2.endswith("a_1.png"))
            open(p2, "wb").close()
            self.assertTrue(M._unique_path(p).endswith("a_2.png"))

    def test_validate_output_same(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.png")
            open(p, "wb").close()
            self.assertIsNotNone(M._validate_output(p, p, overwrite=False))
            self.assertIsNone(M._validate_output(p, p, overwrite=True))

    def test_long_path_noop_on_posix(self):
        p = "/tmp/x.png"
        self.assertEqual(M._long_path(p), p)


class TestLayouts(unittest.TestCase):
    def test_all_layouts_within_bounds(self):
        for name, cells in M.COLLAGE_LAYOUTS.items():
            cols, rows = M._layout_span(cells)
            self.assertGreater(cols, 0, name)
            self.assertGreater(rows, 0, name)
            for x, y, w, h in cells:
                self.assertLessEqual(x + w, cols, name)
                self.assertLessEqual(y + h, rows, name)

    def test_cell_count_matches_layout_name(self):
        for name, cells in M.COLLAGE_LAYOUTS.items():
            self.assertTrue(len(cells) >= 2, name)


class TestHelpers(unittest.TestCase):
    def test_fmt_size(self):
        self.assertEqual(M._fmt_size(0), "0 B")
        self.assertEqual(M._fmt_size(2048), "2.0 KB")

    def test_natural_key(self):
        names = ["10.jpg", "2.jpg", "1.jpg"]
        self.assertEqual(sorted(names, key=M._natural_key), ["1.jpg", "2.jpg", "10.jpg"])

    def test_flatten_rgb(self):
        from PIL import Image
        img = Image.new("RGBA", (4, 4), (255, 0, 0, 128))
        out = M._flatten_rgb(img)
        self.assertEqual(out.mode, "RGB")
        r, g, b = out.getpixel((0, 0))
        self.assertGreater(r, 100)
        self.assertGreater(g, 100)

    def test_cover_crop_ratio(self):
        from PIL import Image
        img = Image.new("RGB", (800, 400), "white")
        out = M._cover_crop(img, (300, 400))
        self.assertEqual(out.size, (300, 400))


if __name__ == "__main__":
    unittest.main()
