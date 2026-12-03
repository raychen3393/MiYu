"""4.5.2：3D 农场防黑屏保护（SanitizeShader NaN/Inf 清洗）+ 抗锯齿设置（fun['farm_aa']）+ 诊断信息。"""
from __future__ import annotations

import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fakeqt"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from miyu import changelog, version  # noqa: E402
from miyu.farm import farm_canvas3d as C3  # noqa: E402
from miyu.farm import farm_dialogs as FD  # noqa: E402
from miyu.farm import farm_scene3d as S3  # noqa: E402


def _js(name: str) -> str:
    with open(os.path.join(ROOT, "web", "farm3d", "src", name), encoding="utf-8") as f:
        return f.read()


class SanitizeShaderStaticTests(unittest.TestCase):
    def test_composer_pass_order_and_glsl3_isnan_isinf(self):
        look = _js("look-painterly.js")

        # 1) SanitizeShader 定义检查：使用 GLSL ES 3.0 isnan() / isinf()，禁用易被优化掉的 x != x
        m = re.search(r"const SanitizeShader\s*=\s*\{([\s\S]*?)\n\};", look)
        self.assertIsNotNone(m, "SanitizeShader 必须存在")
        body = m.group(1)
        self.assertIn("isnan(", body)
        self.assertIn("isinf(", body)
        self.assertIn("vec4(0.0)", body)
        self.assertIn("clamp(c.rgb, 0.0, 32.0)", body)
        self.assertIn("clamp(c.a, 0.0, 1.0)", body)
        self.assertNotRegex(body, r"\b(\w+)\s*!=\s*\1\b", "不得用 x != x 检测 NaN")

        # 2) ensureComposer 的 pass 顺序严格为 RenderPass → Sanitize → Bloom → Grade → TiltShift → OutputPass → SMAA
        cm = re.search(r"function ensureComposer\(scene,\s*camera\)\s*\{([\s\S]*?)\n  \}", look)
        self.assertIsNotNone(cm, "ensureComposer 必须存在")
        cbody = cm.group(1)
        i_render = cbody.index("composer.addPass(renderPass)")
        i_sanitize = cbody.index("composer.addPass(sanitizePass)")
        i_bloom = cbody.index("composer.addPass(bloom)")
        i_grade = cbody.index("composer.addPass(grade)")
        i_out = cbody.index("composer.addPass(new OutputPass())")
        i_smaa = cbody.index("composer.addPass(smaa)")
        self.assertLess(i_render, i_sanitize)
        self.assertLess(i_sanitize, i_bloom)
        self.assertLess(i_bloom, i_grade)
        self.assertLess(i_grade, i_out)
        self.assertLess(i_out, i_smaa)
        self.assertIn("sanitizePass = new ShaderPass(SanitizeShader)", cbody)

        # 3) 预览页 #nan=1 调试开关存在，且用 sqrt(uNeg) 制造 NaN 测试方块
        preview = _js("preview.js")
        self.assertIn("HP.get('nan') === '1'", preview)
        self.assertIn("sqrt(uNeg)", preview)

        # 4) 所有 GLSL 着色器中的 pow() 底数仍保持非负保护
        for fname in ("crops.js", "sky.js", "gallery.js", "look-painterly.js"):
            src = _js(fname)
            if fname == "crops.js":
                self.assertIn("pow(clamp(1.0 - vUv.y, 0.0, 1.0)", src)
            elif fname == "sky.js":
                self.assertIn("max(dot(dir, normalize(uSunDir)), 0.0)", src)
                self.assertIn("exp(-bd * bd)", src)
            elif fname == "gallery.js":
                self.assertIn("pow(abs(dot(", src)

        # 5) 打包产物已同步更新并包含 NaN 清洗与显卡查询
        bundle_path = os.path.join(ROOT, "assets", "farm3d", "farm3d.bundle.js")
        with open(bundle_path, encoding="utf-8") as f:
            bundle = f.read()
        self.assertIn("isnan(", bundle)
        self.assertIn("isinf(", bundle)
        self.assertIn("UNMASKED_RENDERER_WEBGL", bundle)


class FarmAntiAliasingTests(unittest.TestCase):
    def test_farm_aa_defaults_validation_and_gui_roundtrip(self):
        # 旧存档缺少 farm_aa 或非法值时默认 'auto'
        class LegacyWin:
            fun = {"pet": "cat"}

        self.assertEqual(C3.get_farm_aa(None), "auto")
        self.assertEqual(C3.get_farm_aa(LegacyWin()), "auto")
        self.assertEqual(S3.clean_farm_aa(None), "auto")
        self.assertEqual(S3.clean_farm_aa("msaa"), "auto")
        self.assertEqual(S3.clean_farm_aa(True), "auto")

        # 三种合法值均能通过 farm_home_url 透传，且保持本地路径一致
        class FakeQUrl:
            def __init__(self, path: str) -> None:
                self._path = path
                self._query = ""

            @classmethod
            def fromLocalFile(cls, path: str):  # noqa: N802
                return cls(path)

            def setQuery(self, q: str) -> None:  # noqa: N802
                self._query = q

            def toLocalFile(self) -> str:  # noqa: N802
                return self._path

            def query(self) -> str:
                return self._query

        for mode in ("auto", "smaa", "off"):
            w = LegacyWin()
            w.fun = {"farm_aa": mode}
            self.assertEqual(C3.get_farm_aa(w), mode)
            u = C3.farm_home_url(r"D:\fake\index.html", C3.get_farm_aa(w), FakeQUrl)
            self.assertEqual(u.toLocalFile(), r"D:\fake\index.html")
            self.assertEqual(u.query(), f"aa={mode}")

        # gui.py 初始默认与读档恢复白名单均支持 farm_aa 往返
        with open(os.path.join(ROOT, "miyu", "gui.py"), encoding="utf-8") as f:
            gui_src = f.read()
        self.assertIn('"farm_aa": "auto"', gui_src)
        self.assertIn('elif k == "farm_aa":', gui_src)
        self.assertIn('("auto", "smaa", "off")', gui_src)

        # embed.js 读取 ?aa=... 并传入 createPainterlyLook 的 aa 参数
        embed = _js("embed.js")
        self.assertIn("Q.get('aa')", embed)
        self.assertIn("aaParam === 'smaa' || aaParam === 'off'", embed)
        self.assertIn("style: 'clay', maxDpr: 1.5, aa", embed)

        # look-painterly.js 自动模式逻辑不变：支持则 MSAA，否则 SMAA；smaa/off 按参数生效
        look = _js("look-painterly.js")
        self.assertIn("aaMode = aa === 'off' ? 'off' : aa === 'smaa' ? 'smaa' : aa === 'msaa' ? 'msaa' : (canMsaa ? 'msaa' : 'smaa')", look)


class FarmDiagnosticsAndSettingsDialogTests(unittest.TestCase):
    def test_bridge_ready_parses_gpu_aa_samples(self):
        raw = S3.BRIDGE_PREFIX + json.dumps({
            "t": "ready",
            "webgl": True,
            "gpu": "ANGLE (NVIDIA GeForce RTX 3060)",
            "aa": "msaa",
            "samples": 4,
        })
        parsed = S3.parse_bridge_message(raw)
        self.assertEqual(parsed, {
            "t": "ready",
            "webgl": True,
            "gpu": "ANGLE (NVIDIA GeForce RTX 3060)",
            "aa": "msaa",
            "samples": 4,
        })

        # 非法字段安全忽略 / 截断
        raw_bad = S3.BRIDGE_PREFIX + json.dumps({
            "t": "ready",
            "webgl": True,
            "gpu": "G" * 300,
            "aa": "bogus",
            "samples": True,
        })
        parsed_bad = S3.parse_bridge_message(raw_bad)
        self.assertEqual(len(parsed_bad["gpu"]), 180)
        self.assertNotIn("aa", parsed_bad)
        self.assertNotIn("samples", parsed_bad)

    def test_diag_formatters_and_settings_dialog(self):
        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)

        # 缺失显卡信息时显示「未知」
        line_unknown = C3.format_farm_diag_line({})
        self.assertIn("显卡：未知", line_unknown)
        self.assertIn("MSAA 采样：0x", line_unknown)

        diag = {"gpu": "NVIDIA GeForce RTX 3060", "aa": "msaa", "samples": 4}
        line = C3.format_farm_diag_line(diag)
        self.assertIn("NVIDIA GeForce RTX 3060", line)
        self.assertIn("msaa", line)
        self.assertIn("4x", line)

        copied = C3.format_farm_diag_copy(diag, aa_setting="smaa", scale=1.25)
        self.assertIn(version.VERSION, copied)
        self.assertIn("系统：", copied)
        self.assertIn("NVIDIA GeForce RTX 3060", copied)
        self.assertIn("msaa", copied)
        self.assertIn("125%", copied)

        # FarmSettingsDialog 读写 farm_aa 往返并支持复制诊断信息
        class FakeWin:
            def __init__(self) -> None:
                self.fun = {"game_scale": 1.15}
                self.saved = 0

            def set_fun(self, k: str, v) -> None:
                self.fun[k] = v

            def save_account(self) -> bool:
                self.saved += 1
                return True

        class FakeCanvas:
            def __init__(self) -> None:
                self.render_diag = dict(diag)
                self._scale = 1.15

        win = FakeWin()
        canvas = FakeCanvas()
        dlg = FD.FarmSettingsDialog(None, win, canvas)
        self.assertEqual(dlg.aa_combo.currentData(), "auto")
        self.assertIn("重新打开农场生效", dlg.aa_hint.text())
        self.assertIn("NVIDIA GeForce RTX 3060", dlg.diag_lab.text())

        # 切换到 SMAA、再切到关闭，fun["farm_aa"] 均准确保存并往返一致
        dlg._on_aa_changed(1)  # smaa
        self.assertEqual(win.fun["farm_aa"], "smaa")
        self.assertGreaterEqual(win.saved, 1)
        dlg2 = FD.FarmSettingsDialog(None, win, canvas)
        self.assertEqual(dlg2.aa_combo.currentData(), "smaa")

        dlg2._on_aa_changed(2)  # off
        self.assertEqual(win.fun["farm_aa"], "off")
        dlg3 = FD.FarmSettingsDialog(None, win, canvas)
        self.assertEqual(dlg3.aa_combo.currentData(), "off")

        txt = dlg3.diagnostic_text()
        self.assertIn(version.VERSION, txt)
        self.assertIn("NVIDIA GeForce RTX 3060", txt)
        self.assertIn("115%", txt)
        dlg3._copy_diag()
        self.assertIn("已复制", dlg3.copy_hint.text())

    def test_version_and_changelog_452(self):
        self.assertEqual(changelog.CHANGELOG[0][0], version.VERSION)
        entry = next((items for ver, _date, items in changelog.CHANGELOG if ver == "4.5.2"), None)
        self.assertIsNotNone(entry)
        self.assertIn(
            "3D 农场加入防黑屏保护；设置里可切换抗锯齿（个别电脑闪烁时可改成 SMAA 或关闭）；可复制诊断信息",
            entry,
        )


if __name__ == "__main__":
    unittest.main()
