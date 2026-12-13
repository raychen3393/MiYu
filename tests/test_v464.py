"""4.6.4 萌宠小农场 3D 画面底子（A 阶段）专项测试：
  · 软陶调色去灰：lift 线性空间极小值（夜里 0）、幂次反差支点、sat 回到正常
  · 夜里暖金亮部 + 深蓝暗部、冷青蓝 rim 轮廓光压低到画面左后方、全部关键帧带调色与泛光半径
  · 软陶 sheen 降低、轻量 IBL（哑光低强度 / 亮面单独挂环境贴图）、泛光阈值不低于 0.85
  · 非对称轻移轴：只虚化屏幕顶部远景，底部完全不虚化；低画质或设置关闭时不加移轴 pass
  · 旧固定小件补贴地柔影
  · 画质档位（高 / 中 / 低）与移轴开关：Python 清洗、URL 透传（默认设置 URL 与 4.6.3 一致）、设置往返
  · 3D 硬约束仍然成立（零 OrbitControls、IDLE_ANIM_MS、零外链、pow 底数非负）
"""
from __future__ import annotations

import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fakeqt"))

from PySide6.QtWidgets import QApplication  # noqa: E402,F401

from miyu import changelog, version  # noqa: E402
from miyu.farm import farm_canvas3d as C3  # noqa: E402
from miyu.farm import farm_dialogs as FD  # noqa: E402
from miyu.farm import farm_scene3d as S3  # noqa: E402


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def _js(name: str) -> str:
    return _read("web", "farm3d", "src", name)


def _code(src: str) -> str:
    """去掉 // 行注释，只检查实际代码。"""
    return "\n".join(line.split("//", 1)[0] for line in src.splitlines())


def _func_body(src: str, name: str) -> str:
    m = re.search(r"function " + re.escape(name) + r"\([^)]*\)\s*\{([\s\S]*?)\n\}", src)
    if not m:
        raise AssertionError(f"找不到函数 {name}")
    return m.group(1)


def _num(block: str, key: str) -> float:
    m = re.search(r"\b" + re.escape(key) + r":\s*(-?\d+(?:\.\d+)?)", block)
    if not m:
        raise AssertionError(f"找不到 {key}")
    return float(m.group(1))


def _vec(block: str, key: str) -> list[float]:
    m = re.search(r"\b" + re.escape(key) + r":\s*\[([^\]]+)\]", block)
    if not m:
        raise AssertionError(f"找不到 {key}")
    return [float(x) for x in m.group(1).split(",")]


class V464VersionTests(unittest.TestCase):
    def test_version_and_changelog(self):
        # 4.6.5 起当前版本号由 5 处版本断言负责，这里只确认 4.6.4 这一条更新内容还在
        self.assertTrue(version.VERSION)
        entry = next(e for e in changelog.CHANGELOG if e[0] == "4.6.4")
        items = entry[2]
        self.assertTrue(any("画质" in s for s in items))
        self.assertTrue(any("移轴" in s for s in items))

    def test_new_test_module_in_test_bat(self):
        self.assertIn("tests.test_v464", _read("test.bat"))


class V464GradeTests(unittest.TestCase):
    def test_clay_grade_defaults_not_washed_out(self):
        look = _js("look-painterly.js")
        clay = re.search(r"\n  clay: \{([^}]*)\}", look).group(1)
        self.assertLessEqual(_num(clay, "lift"), 0.01)          # 线性空间 0.05 ≈ 26% 灰，现在极小
        self.assertGreaterEqual(_num(clay, "sat"), 1.0)
        self.assertGreater(_num(clay, "pivot"), 0.0)
        self.assertLessEqual(_num(clay, "tilt"), 0.5)            # 轻移轴

    def test_grade_shader_pivot_contrast_is_nan_safe(self):
        look = _js("look-painterly.js")
        grade = re.search(r"const GradeShader\s*=\s*\{([\s\S]*?)\n\};", look).group(1)
        self.assertIn("uPivot", grade)
        self.assertIn("pow(max(c.rgb / uPivot, vec3(0.0)), vec3(uContrast))", grade)
        # 所有 pow( 的第一个参数都必须先 max / clamp / abs 到非负
        for m in re.finditer(r"pow\(([^,]+)", grade):
            self.assertRegex(m.group(1).strip(), r"^(max|clamp|abs)\(")
        # 反差上下限保护（避免极端值）
        self.assertIn("Math.max(0.8, Math.min(1.25, contrast))", look)
        self.assertIn("Math.max(0, lift)", look)

    def test_sheen_ibl_and_bloom_guard(self):
        look = _js("look-painterly.js")
        self.assertRegex(look, r"export const CLAY_SHEEN = 0\.(1|2)\d*;")
        self.assertIn("sheen: CLAY_SHEEN", look)
        self.assertNotIn("sheen: 0.55", look)
        ibl = re.search(r"export const CLAY_IBL = \{([^}]*)\}", look).group(1)
        self.assertLessEqual(_num(ibl, "matte"), 0.3)
        self.assertGreaterEqual(_num(ibl, "glossy"), 1.2)
        self.assertLessEqual(_num(ibl, "glossy"), 1.5)
        self.assertIn("const envs = (stylized || (clay && high)) ? createEnvironmentSet(renderer) : null;", look)
        self.assertIn("m.userData.iblGlossy = true", look)
        self.assertIn("scene.environmentIntensity = clay ? intensity * CLAY_IBL.matte : intensity;", look)
        # 泛光阈值不低于 0.85（奇观夜间 emissive 1.8~3.2，阈值再低会过曝成白球）
        m = re.search(r"new UnrealBloomPass\(new THREE\.Vector2\([^)]*\),\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)\)", look)
        self.assertIsNotNone(m)
        self.assertGreaterEqual(float(m.group(3)), 0.85)

    def test_pass_order_unchanged(self):
        look = _js("look-painterly.js")
        body = re.search(r"function ensureComposer\(scene,\s*camera\)\s*\{([\s\S]*?)\n  \}", look).group(1)
        order = [body.index(s) for s in (
            "composer.addPass(renderPass)", "composer.addPass(sanitizePass)", "composer.addPass(bloom)",
            "composer.addPass(grade)", "composer.addPass(tiltH)", "composer.addPass(new OutputPass())",
            "composer.addPass(smaa)",
        )]
        self.assertEqual(order, sorted(order))


class V464SkyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sky = _js("sky.js")

    def test_every_keyframe_carries_grade_and_bloom_radius(self):
        kf = re.search(r"const K = \[([\s\S]*?)\n\];", self.sky).group(1)
        rows = [r for r in kf.splitlines() if r.strip().startswith("{ h:")]
        self.assertEqual(len(rows), 10)
        night = re.search(r"const NIGHT = \{([\s\S]*?)\n\};", self.sky).group(1)
        day = re.search(r"const DAY_GRADE = \{([^}]*)\}", self.sky).group(1)
        glow = re.search(r"const GLOW_GRADE = \{([^}]*)\}", self.sky).group(1)
        for row in rows:
            if "...NIGHT" in row:
                continue
            self.assertIn("brad:", row)
            self.assertTrue(
                ("...DAY_GRADE" in row) or ("...GLOW_GRADE" in row) or all(k in row for k in ("lift:", "sat:", "con:", "warm:", "cool:")),
                row,
            )
        # 夜里：零 lift、暖金亮部、深蓝暗部、冷色 rim 明显强于 4.6.3 的 0.3
        self.assertEqual(_num(night, "lift"), 0.0)
        warm, cool = _vec(night, "warm"), _vec(night, "cool")
        self.assertGreater(warm[0], 1.0)
        self.assertLess(warm[2], 1.0)
        self.assertGreater(cool[2], 1.05)
        self.assertLess(cool[0], 0.95)
        rim = re.search(r"rim: \['(#[0-9a-f]{6})', ([\d.]+)\]", night)
        self.assertGreaterEqual(float(rim.group(2)), 0.6)
        r, g, b = (int(rim.group(1)[i:i + 2], 16) for i in (1, 3, 5))
        self.assertGreater(b, r)                                 # 冷色
        # 白天只轻修：lift 很小、饱和略升
        self.assertLessEqual(_num(day, "lift"), 0.01)
        self.assertLessEqual(_num(glow, "lift"), 0.01)
        self.assertGreaterEqual(_num(day, "sat"), 1.0)
        for block in (night, day, glow):
            self.assertLessEqual(_num(block, "con"), 1.12)

    def test_update_feeds_grade_and_moves_rim_at_night(self):
        self.assertIn("NIGHT_RIM_POS", self.sky)
        pos = re.search(r"const NIGHT_RIM_POS = \[([^\]]+)\]", self.sky).group(1).split(",")
        x, y, _z = (float(v) for v in pos)
        self.assertLess(x, 0)                                    # 画面左侧
        self.assertLess(y, 8.5)                                  # 比白天的 8.5 更低的仰角
        self.assertIn("bloomRadius: S.brad", self.sky)
        self.assertIn("if (look.clay) Object.assign(g, { lift: S.lift, sat: S.sat, contrast: S.con });", self.sky)
        self.assertNotIn("[0.98, 1.0, 1.04]", self.sky)           # 4.6.3 夜里偏冷的 warm 已去掉

    def test_fog_and_shadow_resolution(self):
        self.assertIn("scene.fog = new THREE.Fog(0xc0dbf0, 32, 122);", self.sky)
        self.assertIn("const shRes = shadowRes > 0 ? shadowRes : (high ? 2048 : 1024);", self.sky)
        # 原有的 NaN 护栏仍在
        self.assertIn("max(dot(dir, normalize(uSunDir)), 0.0)", self.sky)
        self.assertNotRegex(self.sky, r"pow\(dot\(")


class V464TiltAndShadowTests(unittest.TestCase):
    def test_tilt_is_top_only(self):
        look = _js("look-painterly.js")
        tilt = re.search(r"const TiltShiftShader\s*=\s*\{([\s\S]*?)\n\};", look).group(1)
        self.assertIn("smoothstep(uTop, uTop + uRamp, vUv.y)", tilt)
        self.assertNotIn("abs(vUv.y - uFocus)", tilt)            # 4.6.3 上下对称虚化已移除
        top = float(re.search(r"uTop: \{ value: ([\d.]+) \}", tilt).group(1))
        self.assertGreaterEqual(top, 0.85)                        # 只虚化顶部约 12%~15%
        self.assertLessEqual(top, 0.88)
        # 低画质或设置关闭时不加移轴 pass
        self.assertIn("const tiltBase = high && tilt !== false ? (SG.tilt || 0) : 0;", look)
        self.assertIn("if (tiltBase > 0) {", look)
        self.assertIn("setTilt(v = tiltBase) { tiltAmount = tiltBase > 0 ? v : 0; }", look)

    def test_old_fixed_props_get_contact_shadows(self):
        estate = _js("estate.js")
        for fn in ("bench", "well", "arch", "statue", "mailbox"):
            self.assertIn("K.contactShadow(", _func_body(estate, fn), fn)
        self.assertIn("bench(K, { shadow: false })", _func_body(estate, "gazebo"))   # 凉亭自带阴影，不叠两层
        self.assertIn("K.contactShadow(", _func_body(_js("props.js"), "buildLantern"))


class V464QualitySettingTests(unittest.TestCase):
    def test_clean_values_and_defaults(self):
        self.assertEqual(S3.FARM_QUALITY_MODES, ("high", "medium", "low"))
        for raw, want in ((None, "high"), ("ultra", "high"), (True, "high"), ("medium", "medium"), ("low", "low")):
            self.assertEqual(S3.clean_farm_quality(raw), want)
        self.assertTrue(S3.clean_farm_tilt(None))
        self.assertTrue(S3.clean_farm_tilt("0"))
        self.assertTrue(S3.clean_farm_tilt(True))
        self.assertFalse(S3.clean_farm_tilt(False))

        class LegacyWin:
            fun = {"pet": "cat"}

        self.assertEqual(C3.get_farm_quality(None), "high")
        self.assertEqual(C3.get_farm_quality(LegacyWin()), "high")
        self.assertTrue(C3.get_farm_tilt(None))
        self.assertTrue(C3.get_farm_tilt(LegacyWin()))

    def test_url_query_backward_compatible(self):
        # 默认设置下查询串与 4.6.3 完全一致，只有非默认值才追加
        self.assertEqual(C3.farm_query("auto", "high", True), "aa=auto")
        self.assertEqual(C3.farm_query("smaa", "medium", True), "aa=smaa&q=medium")
        self.assertEqual(C3.farm_query("off", "low", False), "aa=off&q=low&tilt=0")
        self.assertEqual(C3.farm_query("bogus", "bogus", "x"), "aa=auto")

        class FakeQUrl:
            def __init__(self, path: str) -> None:
                self._path, self._query = path, ""

            @classmethod
            def fromLocalFile(cls, path: str):  # noqa: N802
                return cls(path)

            def setQuery(self, q: str) -> None:  # noqa: N802
                self._query = q

            def query(self) -> str:
                return self._query

        self.assertEqual(C3.farm_home_url(r"D:\f\index.html", "auto", FakeQUrl).query(), "aa=auto")
        u = C3.farm_home_url(r"D:\f\index.html", "auto", FakeQUrl, quality="low", tilt=False)
        self.assertEqual(u.query(), "aa=auto&q=low&tilt=0")
        canvas = _read("miyu", "farm", "farm_canvas3d.py")
        self.assertIn("quality=get_farm_quality(self.win), tilt=get_farm_tilt(self.win)", canvas)

    def test_embed_reads_quality_and_tilt(self):
        embed = _js("embed.js")
        self.assertIn("Q.get('q')", embed)
        self.assertIn("Q.get('tilt') !== '0'", embed)
        self.assertIn("{ quality, style: 'clay', maxDpr: 1.5, aa, tilt: tiltOn }", embed)
        self.assertIn("shadowRes: quality === 'high' ? 2048 : 1024", embed)
        self.assertIn("shadowRes: opts.shadowRes || 0", _js("world.js"))
        look = _js("look-painterly.js")
        self.assertIn("export const QUALITY_LEVELS = ['high', 'medium', 'low'];", look)
        self.assertIn("const dprCap = !high ? 1.0 : medium ? Math.min(1.25, maxDpr > 0 ? maxDpr : 1.25) : (maxDpr > 0 ? maxDpr : 2);", look)

    def test_gui_defaults_restore_and_settings_page(self):
        gui = _read("miyu", "gui.py")
        self.assertIn('"farm_quality": "high", "farm_tilt": True', gui)
        self.assertIn('elif k == "farm_quality":', gui)
        self.assertIn('("high", "medium", "low")', gui)
        settings = _read("miyu", "window", "settings.py")
        self.assertIn('"3D 农场画质"', settings)
        self.assertIn('"3D 农场远景移轴虚化"', settings)

    def test_farm_settings_dialog_roundtrip(self):
        class FakeWin:
            def __init__(self) -> None:
                self.fun: dict = {}
                self.saved = 0

            def set_fun(self, k: str, v) -> None:
                self.fun[k] = v

            def save_account(self) -> bool:
                self.saved += 1
                return True

        win = FakeWin()
        dlg = FD.FarmSettingsDialog(None, win, None)
        self.assertEqual(dlg.quality_combo.currentData(), "high")
        self.assertIs(dlg.tilt_combo.currentData(), True)
        dlg._on_quality_changed(2)
        self.assertEqual(win.fun["farm_quality"], "low")
        dlg._on_tilt_changed(1)
        self.assertIs(win.fun["farm_tilt"], False)
        self.assertGreaterEqual(win.saved, 2)
        self.assertIn("重新打开农场后生效", dlg.q_hint.text())
        dlg2 = FD.FarmSettingsDialog(None, win, None)
        self.assertEqual(dlg2.quality_combo.currentData(), "low")
        self.assertIs(dlg2.tilt_combo.currentData(), False)


class V464GuardTests(unittest.TestCase):
    def test_hard_constraints_still_hold(self):
        embed = _js("embed.js")
        self.assertNotIn("OrbitControls", embed)
        ms = int(re.search(r"const IDLE_ANIM_MS = (\d+);", embed).group(1))
        self.assertTrue(100 <= ms <= 125)
        for f in ("look-painterly.js", "sky.js", "estate.js", "props.js", "world.js", "embed.js"):
            self.assertNotRegex(_js(f), r"https?://", f)
        extra = _code(_js("decor-extra.js"))
        for bad in ("PointLight", "SpotLight", "pow("):
            self.assertNotIn(bad, extra)


if __name__ == "__main__":
    unittest.main()
