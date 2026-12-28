# -*- coding: utf-8 -*-
"""打包链路一致性测试：模型清单、版本号单源、许可声明"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class TestPackaging(unittest.TestCase):
    def test_spec_version_from_app_version(self):
        spec = _read("拾光.spec")
        self.assertIn('APP_VERSION\\s*=\\s*"([^"]+)"', spec)
        self.assertNotIn('APP_NAME = "拾光5.2"', spec)

    def test_spec_models_only_birefnet_u2net(self):
        spec = _read("拾光.spec")
        self.assertIn('MODEL_KEYS = ("birefnet", "u2net")', spec)

    def test_version_template_not_hardcoded(self):
        tpl = _read("version_info.txt")
        self.assertIn("@APP_VERSION_QUAD@", tpl)
        self.assertNotIn("5.2.0.0", tpl)

    def test_build_script_derives_version(self):
        ps = _read("build.ps1")
        self.assertIn("APP_VERSION", ps)
        self.assertIn("拾光.spec", ps)
        self.assertIn('$name = "拾光"', ps)

    def test_installer_script_derives_version(self):
        ps = _read("installer", "build-installer.ps1")
        self.assertIn("APP_VERSION", ps)
        self.assertIn("拾光.spec", ps)

    def test_installer_excludes_rmbg(self):
        iss = _read("installer", "shiguang.iss")
        self.assertIn('Excludes: "rmbg\\*,rmbg"', iss)
        models_iss = _read("installer", "shiguang-models.iss")
        self.assertIn('Excludes: "rmbg\\*,rmbg"', models_iss)

    def test_notices_present_and_rmbg_not_distributed(self):
        text = _read("THIRD-PARTY-NOTICES.md")
        self.assertIn("RMBG-1.4", text)
        self.assertIn("不随包分发", text)
        self.assertIn("BiRefNet", text)
        self.assertIn("U²-Net", text)


if __name__ == "__main__":
    unittest.main()
