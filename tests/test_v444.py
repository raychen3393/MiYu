"""4.4.4：偷菜点击反馈 / 3D 失败标记按版本重试 / 软陶默认 + 抗锯齿 / 去草丛 / 甘露日阵雨 / 远景浮岛。"""
from __future__ import annotations

import os
import random
import re
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fakeqt"))

from miyu import version  # noqa: E402
from miyu.farm import farm_config as CFG  # noqa: E402
from miyu.farm.farm_model import FarmModel  # noqa: E402
from miyu.farm.farm_p2p import FarmP2PService  # noqa: E402
from tests.test_farm import _MemBus, _MockAdapter  # noqa: E402


def _js(name: str) -> str:
    with open(os.path.join(ROOT, "web", "farm3d", "src", name), encoding="utf-8") as f:
        return f.read()


class StealThrottleFeedbackTests(unittest.TestCase):
    def test_host_replies_once_when_steal_requests_are_throttled(self):
        t0 = time.time() - 3600.0                               # 一小时前种下：现在早已成熟、过了保护期
        host = FarmModel(now=t0)
        host.level = 35
        host.gold = 50_000
        for i in range(12):
            host.plant(i, "radish", "normal", now=t0)
            host.plots[i].outcome = "normal"
        host.rng = random.Random(3)
        host.rng.random = lambda: 0.99  # type: ignore[method-assign]
        thief = FarmModel(now=t0)
        bus = _MemBus()
        ad_t, ad_h = _MockAdapter(bus, "thief", "小偷"), _MockAdapter(bus, "host", "主人")
        bus.nodes["thief"], bus.nodes["host"] = FarmP2PService(thief, ad_t), FarmP2PService(host, ad_h)
        bus.online = {"thief", "host"}
        for k in range(CFG.RATE_LIMIT_MAX_STEAL + 6):          # 狂点：超过主人那边每 10 秒的上限
            bus.nodes["thief"].request_steal("host", k % 12)
        results = [p for kind, p in ad_t.ui_events if kind == "steal_result"]
        throttled = [p for p in results if p.get("code") == "rate_limited"]
        self.assertEqual(len(throttled), 1)                    # 只回一条「点太快」，不刷屏
        self.assertIn("点太快", throttled[0]["msg"])
        self.assertEqual(sum(1 for p in results if p.get("ok")), CFG.RATE_LIMIT_MAX_STEAL)

    def test_widget_steal_feedback_wired(self):
        with open(os.path.join(ROOT, "miyu", "farm", "farm_widget.py"), encoding="utf-8") as f:
            src = f.read()
        for needle in ("def _send_steal(", "def _steal_timeout(", "正在等主人回应", "手太快啦", "没等到主人回应", "✋ 没偷到"):
            self.assertIn(needle, src)
        # 发送失败时不再用「悄悄伸手」盖掉真正的原因
        self.assertIn('if self._send_steal(idx) == "sent":', src)


class SuperFertAllTests(unittest.TestCase):
    def test_one_click_super_fertilizer(self):
        t0 = time.time()
        m = FarmModel(now=t0)
        m.level = CFG.FERT_SUPER_UNLOCK_LV
        m.gold = 100_000
        for i in range(3):
            m.plant(i, "radish", "normal", now=t0)
        ok, _msg, _info = m.fertilize_plot(0, "normal", now=t0)          # 第 0 块已施普通肥：要被跳过
        self.assertTrue(ok)
        plan = m.fertilize_all_plan("super", now=t0)
        self.assertEqual(sorted(x["plot"] for x in plan["all"]), [1, 2])
        gold0 = m.gold
        res = m.fertilize_all("super", plots=[x["plot"] for x in plan["afford"]], now=t0)
        self.assertEqual(len(res), 2)
        self.assertEqual(gold0 - m.gold, 2 * CFG.fertilizer_cost("radish", "super"))
        self.assertEqual({m.plots[i].fertilized for i in (1, 2)}, {"super"})
        m2 = FarmModel(now=t0)
        m2.level = CFG.FERT_SUPER_UNLOCK_LV - 1
        m2.gold = 100_000
        m2.plant(0, "radish", "normal", now=t0)
        self.assertEqual(m2.fertilize_all("super", now=t0), [])           # 未解锁：一块都施不了

    def test_widget_button_wired(self):
        with open(os.path.join(ROOT, "miyu", "farm", "farm_widget.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn('button("✨ 一键高级肥", "", lambda: self._fertilize_all("super"))', src)
        self.assertIn("🔒一键高级肥(Lv.", src)
        self.assertIn("self.btn_fert_all_s, self.btn_fert_n", src)       # 串门时一起禁用 / 回家一起恢复


class Farm3DRetryTests(unittest.TestCase):
    def test_failed_flag_cleared_once_per_new_version(self):
        from miyu.farm import farm_canvas3d as C3

        class W:
            fun = {"farm_3d_failed": True}                      # 旧版本（没有记版本号）记下的失败
        w = W()
        C3.farm3d_available(w)
        self.assertNotIn("farm_3d_failed", w.fun)
        self.assertEqual(w.fun["farm_3d_failed_ver"], version.VERSION)
        w.fun["farm_3d_failed"] = True                          # 同一版本里又失败了：保持记住
        ok, why = C3.farm3d_available(w)
        self.assertFalse(ok)
        self.assertIn("失败", why)


class Look444Tests(unittest.TestCase):
    def test_clay_default_msaa_guard_and_no_grass(self):
        self.assertIn("style: 'clay', maxDpr: 1.5", _js("embed.js"))
        look = _js("look-painterly.js")
        self.assertIn("EXT_color_buffer_float", look)
        self.assertIn("samples: high ? 4 : 2", look)
        self.assertIn("new SMAAPass(", look)
        self.assertIn("grass: withGrass = false", _js("ambient.js"))
        self.assertNotRegex(_js("look-painterly.js") + _js("ambient.js") + _js("sky.js"), r"https?://")

    def test_fixed_camera(self):
        embed, cam = _js("embed.js"), _js("fixedcam.js")
        self.assertNotIn("OrbitControls", embed)                     # 不能再拖动旋转
        self.assertIn("createFixedCam(camera, canvas", embed)
        self.assertIn("elev: 52", embed)                              # 种菜视角：52° 斜俯视
        self.assertIn("fcam.dragged > 6", embed)                      # 平移拖动不会误点地块
        self.assertIn("if (!enabled || ev.ctrlKey) return;", cam)     # Ctrl+滚轮仍交给软件缩放窗口
        self.assertRegex(embed, r"far: 1\.\d+, farTarget:")            # 比默认还能再拉远，整座浮岛与房子进画面
        self.assertIn("function centerAt(dist)", cam)
        self.assertIn("function panFactor(dist)", cam)                # 4.5.5：从最远视角起即可平滑放开平移
        self.assertIn("panBox: { cx: 0, cz: 0.3, rx: 6.2, rzBack: 5.0, rzFront: 5.8, p: 5 }", embed)
        self.assertIn("panBox: { cx: 0, cz: 0.3, rx: 7.8, rzBack: 6.4, rzFront: 7.0, p: 5 }", embed)
        self.assertNotIn("OrbitControls", _js("preview.js"))

    def test_no_glsl_pow_on_negative_base(self):
        # 4.4.3 的光柱 pow(1.0 - vUv.y, 1.75) 在顶边会变成 pow(负数) = NaN，经泛光扩散整屏发黑
        crops, sky = _js("crops.js"), _js("sky.js")
        self.assertIn("pow(clamp(1.0 - vUv.y, 0.0, 1.0), 1.75)", crops)
        self.assertNotIn("pow(1.0 - vUv.y", crops)
        self.assertNotRegex(sky, r"pow\(dot\(")

    def test_dew_rain_schedule(self):
        sky = _js("sky.js")
        rows = re.findall(r"\[(\d+\.\d+), (\d+\.\d+), (\d\.\d+)\]", re.search(r"DEW_SHOWERS = \[(.*?)\];", sky).group(1))
        spans = [(float(a), float(b)) for a, b, _ in rows]
        self.assertEqual(len(spans), 3)
        self.assertTrue(5.0 <= spans[0][0] < spans[0][1] <= 8.0)          # 清晨一场小雨
        rain_hours = sum(b - a for a, b in spans)
        self.assertLess(rain_hours, 4.0)                                    # 一天里大部分时间不下雨
        self.assertIn("dewRainLevel(", _js("world.js"))

    def test_far_islets_not_high_behind_island(self):
        isl = _js("island.js")
        block = re.search(r"const spots = \[(.*?)\];", isl, re.S).group(1)
        for x, z, y, _s in re.findall(r"\[(-?[\d.]+), (-?[\d.]+), (-?[\d.]+), ([\d.]+)\]", block):
            self.assertLess(float(y), 0.0, f"浮岛 ({x},{z}) 太高，会在画面上方露出深色倒三角")


if __name__ == "__main__":
    unittest.main()
