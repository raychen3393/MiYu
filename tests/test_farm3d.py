"""「🌱 萌宠小农场 · 3D 卡通画面」测试：画面状态、2D/3D 共用逻辑、网页消息白名单、原位切回 2D、资源一致性与打包配置。"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from miyu.farm import farm_config as CFG  # noqa: E402
from miyu.farm import farm_scene3d as S3  # noqa: E402
from miyu.farm.farm_model import FarmModel  # noqa: E402

T0 = 1_795_700_000.0
PET = {"species": "shiba", "name": "旺财", "level": 20}


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def _state(fm, now, **kw):
    kw.setdefault("hover", -1)
    kw.setdefault("selected", -1)
    kw.setdefault("dark", False)
    return S3.scene_state(fm, kw.pop("visit", None), PET, now=now, **kw)


class Scene3DStateTests(unittest.TestCase):
    def test_logic_module_has_no_qt(self):
        self.assertNotIn("PySide6", _read("miyu", "farm", "farm_scene3d.py"))

    def test_fresh_farm_state_shape_and_json(self):
        fm = FarmModel(now=T0)
        st = _state(fm, T0)
        unlocked = fm.unlocked_plots()
        self.assertEqual(len(st["plots"]), S3.shown_plots(unlocked))
        self.assertEqual(st["grid"], 4 if unlocked > 9 else 3)
        for p in st["plots"]:
            self.assertEqual((p["r"], p["c"]), S3.plot_rc(p["i"]))
            self.assertEqual(bool(p.get("locked")), p["i"] >= unlocked)
            if p.get("locked"):
                self.assertEqual(p["lockLv"], CFG.PLOT_UNLOCK_LEVELS[p["i"]])
        self.assertIn(st["weather"], S3.WEATHER_IDS)
        self.assertEqual(st["decor"], {"house": "", "prop": "", "fence": False, "path": False})
        self.assertEqual(st["pet"]["species"], "shiba")
        self.assertIsNone(st["quick"])
        json.loads(S3.dumps_state(st))

    def test_growing_mature_and_dead_badges(self):
        fm = FarmModel(now=T0)
        ok, _, _ = fm.plant(0, "radish", "normal", now=T0)
        self.assertTrue(ok)
        pl = fm.plots[0]
        st = _state(fm, T0 + 1.0, hover=0)
        p0 = st["plots"][0]
        self.assertEqual((p0["crop"], p0["stage"], p0["withered"]), ("radish", 0, False))
        self.assertEqual(p0["badge"]["kind"], "timer")
        self.assertTrue(p0["badge"]["text"].startswith("💧"))
        self.assertIn("脆白萝卜", st["tip"])
        # 成熟：可摘 + 一键收获（若随机结果是枯死，则验证枯死的「铲除」提示）
        t_mat = pl.matured_at() + 1.0
        st2 = _state(fm, t_mat)
        b = st2["plots"][0]["badge"]
        if pl.outcome == "dead":
            self.assertEqual(b, {"kind": "dead", "text": "🥀铲除", "giant": False})
        else:
            self.assertEqual(b["kind"], "harvest")
            self.assertEqual(st2["quick"]["act"], "harvest")
            self.assertEqual(st2["quick"]["label"], "一键收获(1)")
        # 回归：枯死作物显示「🥀铲除」而不是「💧已成熟」（4.3.0 修复）
        pl.outcome, pl.mutation = "dead", ""
        st3 = _state(fm, t_mat)
        self.assertEqual(st3["plots"][0]["badge"]["text"], "🥀铲除")
        self.assertTrue(st3["plots"][0]["withered"])

    def test_outcome_to_visual_form(self):
        self.assertEqual(S3._visual("mature", "giant", ""), (3, "giant", False, "giant", []))
        self.assertEqual(S3._visual("mature", "mutation", "glow"), (3, "glow", False, "normal", ["glow"]))
        self.assertEqual(S3._visual("mature", "mutation", "bogus"), (3, "rainbow", False, "normal", ["rainbow"]))
        # 4.4：新词条 + 第二词条 + 巨大化体型；旧字段 form 退回彩虹，老版本也能画
        self.assertEqual(S3._visual("mature", "mutation", "gold", "frost", True), (3, "rainbow", False, "giant", ["gold", "frost"]))
        self.assertEqual(S3._visual("mature", "mutation", "twin", "twin", False), (3, "twin", False, "normal", ["twin"]))
        self.assertEqual(S3._visual("dead", "dead", ""), (3, "normal", True, "normal", []))
        self.assertEqual(S3._visual("growing", "giant", ""), (2, "normal", False, "normal", []))   # 成熟前不泄露结果
        self.assertEqual(S3._visual("seed", "", ""), (0, "normal", False, "normal", []))

    def test_visit_state_badges_quick_and_sanitizing(self):
        fm = FarmModel(now=T0)
        snap = {
            "pid": "p1", "nick": '小明"</script><b>', "unlocked": 12,
            "pet": {"species": "fox", "name": "阿狐狸狸狸狸狸狸狸狸", "level": 30},
            "decor_eq": {"house": "gold_mill", "prop": "evil", "fence": "fence_wood", "path": "x"},
            "plots": [
                {"i": 0, "st": "mature", "s": "gold", "c": "starfruit", "vo": "normal", "can": True, "left": 5},
                {"i": 1, "st": "mature", "s": "black", "c": "grape", "vo": "giant", "can": True, "left": 5},
                {"i": 2, "st": "mature", "s": "normal", "c": "corn", "vo": "normal", "prot": 30.0},
                {"i": 3, "st": "growing", "s": "fertile", "c": "pumpkin", "can_w": True, "rem": 60.0, "wb_n": 1, "ft": "super"},
                {"i": 4, "st": "mature", "s": "normal", "c": "corn", "vo": "dead"},
                {"i": 5, "st": "mature", "s": "nope", "c": "not_a_crop"},
                "garbage", {"i": "x"},
            ],
        }
        st = _state(fm, T0, visit=snap, rem_daily_steal=7, hover=0)
        self.assertTrue(st["visit"])
        self.assertEqual(st["grid"], 4)
        self.assertEqual(len(st["plots"]), 16)
        by = {p["i"]: p for p in st["plots"]}
        self.assertEqual(by[0]["badge"]["kind"], "steal")
        self.assertEqual(by[1]["badge"]["kind"], "dew")
        self.assertEqual(by[1]["form"], "giant")
        self.assertEqual(by[2]["badge"]["kind"], "protect")
        self.assertEqual(by[3]["badge"]["kind"], "water")
        self.assertTrue(by[3]["watered"])
        self.assertEqual(by[3]["fert"], "super")
        self.assertEqual(by[4]["badge"]["text"], "🥀枯死")
        self.assertNotIn("crop", by[5])
        self.assertEqual(by[5]["soil"], "normal")
        self.assertTrue(by[12]["locked"])
        self.assertEqual(st["quick"]["act"], "steal_all")
        self.assertEqual(st["decor"], {"house": "gold_mill", "prop": "", "fence": True, "path": False})
        self.assertEqual(st["pet"]["species"], "fox")
        self.assertLessEqual(len(st["pet"]["name"]), 10)
        self.assertTrue(st["sign"].endswith("农庄"))
        self.assertLessEqual(len(st["sign"]), 7)
        self.assertIn("抓贼", st["guardTag"])
        self.assertIn("可偷", by[0]["badge"]["text"])
        # JSON 编码后不会提前闭合字符串（网页端只用 textContent 显示）
        js = S3.dumps_state(st)
        self.assertEqual(json.loads(js)["sign"], st["sign"])
        # 今日已偷满：按钮变灰、不可点
        st0 = _state(fm, T0, visit=snap, rem_daily_steal=0)
        self.assertTrue(st0["quick"]["disabled"])
        self.assertEqual(st0["quick"]["act"], "")
        self.assertEqual({p["i"]: p for p in st0["plots"]}[0]["badge"]["text"], "今日已偷满")


class BridgeMessageTests(unittest.TestCase):
    def m(self, obj):
        return S3.BRIDGE_PREFIX + json.dumps(obj)

    def test_accepts_whitelisted_messages(self):
        self.assertEqual(S3.parse_bridge_message(self.m({"t": "hover", "i": -1})), {"t": "hover", "i": -1})
        self.assertEqual(S3.parse_bridge_message(self.m({"t": "click", "i": 15})), {"t": "click", "i": 15})
        self.assertEqual(S3.parse_bridge_message(self.m({"t": "click", "i": 24})), {"t": "click", "i": 24})
        self.assertEqual(S3.parse_bridge_message(self.m({"t": "quick", "act": "harvest"})), {"t": "quick", "act": "harvest"})
        self.assertEqual(S3.parse_bridge_message(self.m({"t": "wheel", "d": -3.5})), {"t": "wheel", "d": -1})
        self.assertEqual(S3.parse_bridge_message(self.m({"t": "ready", "webgl": 1})), {"t": "ready", "webgl": True})
        self.assertEqual(S3.parse_bridge_message(self.m({"t": "lost"})), {"t": "lost"})
        self.assertLessEqual(len(S3.parse_bridge_message(self.m({"t": "error", "msg": "x" * 999}))["msg"]), 300)

    def test_rejects_everything_else(self):
        bad = [
            None, 123, "", "hello", "MIYU3D:", "MIYU3D:{", "MIYU3D:[1,2]", "miyu3d:" + json.dumps({"t": "lost"}),
            self.m({"t": "eval", "code": "x"}), self.m({"t": "click", "i": 25}), self.m({"t": "click", "i": -1}),
            self.m({"t": "click", "i": True}), self.m({"t": "click", "i": "3"}), self.m({"t": "hover", "i": 2.0}),
            self.m({"t": "quick", "act": "delete_all"}), self.m({"t": "quick"}), self.m({"t": "wheel", "d": "1"}),
            S3.BRIDGE_PREFIX + '{"t":"wheel","d":NaN}', self.m({"t": "error", "msg": "y" * 5000}),
        ]
        for raw in bad:
            self.assertIsNone(S3.parse_bridge_message(raw), raw)


class Stage3DFallbackAndBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        fakeqt = os.path.join(ROOT, "tests", "fakeqt")
        if fakeqt not in sys.path:
            sys.path.insert(0, fakeqt)

    def _win(self):
        class _W:
            fun = {"game_scale": 1.0, "game_opacity": 100}
        return _W()

    def test_availability_checks(self):
        from miyu.farm import farm_canvas3d as C3
        from miyu.version import VERSION
        win = self._win()
        # 4.5.0：旧存档里的 farm_3d=False 不再挡住 3D；环境变量 MIYU_FARM_2D 也不再生效
        old = os.environ.get("MIYU_FARM_2D")
        try:
            os.environ["MIYU_FARM_2D"] = "1"
            win.fun["farm_3d"] = False
            ok, why = C3.farm3d_available(win)
            self.assertNotIn("2D", why)
            self.assertNotIn("关闭", why)
        finally:
            win.fun.pop("farm_3d", None)
            if old is None:
                os.environ.pop("MIYU_FARM_2D", None)
            else:
                os.environ["MIYU_FARM_2D"] = old
        # 同版本记录了 farm_3d_failed 才会拦截
        win.fun["farm_3d_failed_ver"] = VERSION
        win.fun["farm_3d_failed"] = True
        self.assertFalse(C3.farm3d_available(win)[0])
        if not os.path.isfile(os.path.join(ROOT, "assets", "farm3d", "farm3d.bundle.js")):
            self.assertEqual(C3.farm3d_available(None), (False, "缺少 3D 画面资源"))

    def test_2d_files_removed_and_never_imported(self):
        farm_dir = os.path.join(ROOT, "miyu", "farm")
        removed = ("farm_canvas2d.py", "farm_render_scene.py", "farm_render_crops.py")
        for fn in removed:
            self.assertFalse(os.path.exists(os.path.join(farm_dir, fn)), f"{fn} 应已删除")
        banned = ("farm_canvas2d", "farm_render_scene", "farm_render_crops")
        for base in (os.path.join(ROOT, "miyu"), os.path.join(ROOT, "tests")):
            for dp, _dn, fns in os.walk(base):
                for fn in fns:
                    if not fn.endswith(".py"):
                        continue
                    fp = os.path.join(dp, fn)
                    if os.path.abspath(fp) == os.path.abspath(__file__):
                        continue
                    with open(fp, encoding="utf-8") as f:
                        src = f.read()
                    for name in banned:
                        self.assertNotRegex(src, rf"\b(?:import|from)\s+[^\n]*\b{name}\b", f"{fp} 仍在导入 {name}")

    def test_init_failure_falls_back_to_unavailable_panel_in_place(self):
        from miyu.farm import farm_canvas3d as C3
        fm = FarmModel(now=T0)
        win = self._win()
        stage = C3.FarmStage3D(fm, win)       # 替身环境没有 WebEngine → 原位切到 _FarmUnavailable 面板
        self.assertFalse(stage.is_3d)
        self.assertIn("初始化失败", stage.fallback_reason)
        self.assertTrue(win.fun["farm_3d_failed"])
        fb = stage._fallback
        self.assertIsInstance(fb, C3._FarmUnavailable)
        self.assertTrue(fb.fell_back)
        self.assertIn("初始化失败", fb.fallback_reason)
        stage._scale = 1.3
        self.assertAlmostEqual(fb._scale, 1.3)
        stage.visit_snap = {"plots": []}
        self.assertEqual(fb.visit_snap, {"plots": []})
        stage.my_pet_info = PET
        self.assertEqual(fb.my_pet_info, PET)
        got = []
        stage.plot_clicked.connect(got.append)
        fb.plot_clicked.emit(4)
        self.assertEqual(got, [4])
        # 所有安全空操作接口调用不报错
        stage.start_idle()
        stage.trigger_plot_fx(0, "+1", "#FFD43B", burst=True)
        stage.trigger_chase_fx("cat", "橘子", "小偷", 20)
        stage.update()
        stage.stop_timers()
        # 点击「重试 3D」清掉 farm_3d_failed 并发出 retry_requested
        retried = []
        stage.retry_requested.connect(lambda: retried.append(True))
        fb._on_retry()
        self.assertNotIn("farm_3d_failed", win.fun)
        self.assertEqual(retried, [True])

    def _fake_stage(self):
        from miyu.farm import farm_canvas3d as C3

        class _Sig:
            def __init__(self):
                self.fns = []

            def connect(self, fn):
                self.fns.append(fn)

        class _Page:
            def __init__(self, profile, on_msg, home, parent=None):
                self.on_msg, self.js = on_msg, []

            def runJavaScript(self, code):  # noqa: N802
                self.js.append(code)

            def setBackgroundColor(self, _c):  # noqa: N802
                pass

        class _View:
            def __init__(self, parent=None):
                self.loadFinished = _Sig()
                self._page = None
                self.deleted = False

            def setPage(self, p):  # noqa: N802
                self._page = p

            def page(self):
                return self._page

            def __getattr__(self, name):
                return lambda *a, **k: None

            def deleteLater(self):  # noqa: N802
                self.deleted = True

        class _Url:
            @staticmethod
            def fromLocalFile(p):  # noqa: N802
                return p

        orig = C3._webengine
        C3._webengine = lambda: {"QUrl": _Url, "View": _View, "Page": _Page, "profile": object()}
        try:
            fm = FarmModel(now=T0)
            win = self._win()
            stage = C3.FarmStage3D(fm, win)
        finally:
            C3._webengine = orig
        return stage, fm, win

    def test_bridge_routing_and_queue(self):
        stage, fm, win = self._fake_stage()
        self.assertTrue(stage.is_3d)
        page = stage._view.page()
        stage.trigger_plot_fx(0, "+6 萝卜", "#51CF66", burst=True)    # 未就绪前排队
        stage.start_idle()
        self.assertEqual(page.js, [])
        stage._on_loaded(True)
        self.assertTrue(page.js[-1].startswith("window.MIYU3D&&MIYU3D.apply("))
        state = json.loads(page.js[-1][len("window.MIYU3D&&MIYU3D.apply("):-1])
        self.assertEqual(state["pet"]["species"], "cat")
        page.on_msg(S3.BRIDGE_PREFIX + json.dumps({"t": "ready", "webgl": True}))
        self.assertTrue(any("MIYU3D.fx(" in c for c in page.js))
        self.assertIn("setMode('run')", page.js[-1])
        hovered, clicked, quick = [], [], []
        stage.plot_hovered.connect(hovered.append)
        stage.plot_clicked.connect(clicked.append)
        stage.quick_action_clicked.connect(quick.append)
        page.on_msg(S3.BRIDGE_PREFIX + json.dumps({"t": "hover", "i": 2}))
        page.on_msg(S3.BRIDGE_PREFIX + json.dumps({"t": "hover", "i": 15}))   # 超出显示范围 → 视为移出
        page.on_msg(S3.BRIDGE_PREFIX + json.dumps({"t": "click", "i": 1}))
        page.on_msg(S3.BRIDGE_PREFIX + json.dumps({"t": "quick", "act": "harvest"}))   # 没有成熟作物 → 忽略
        page.on_msg("not a bridge message")
        expect_hover = [2, -1] if S3.shown_plots(fm.unlocked_plots()) <= 15 else [2, 15]
        self.assertEqual(hovered, expect_hover)
        self.assertEqual(clicked, [1])
        self.assertEqual(stage.selected_plot, 1)
        self.assertEqual(quick, [])
        stage.stop_timers()
        self.assertIn("setMode('paused')", page.js[-1])
        # 运行中显卡上下文丢失 → 原位切回 2D
        view = stage._view
        page.on_msg(S3.BRIDGE_PREFIX + json.dumps({"t": "lost"}))
        self.assertFalse(stage.is_3d)
        self.assertTrue(view.deleted)
        self.assertTrue(win.fun["farm_3d_failed"])

    def test_error_before_ready_falls_back(self):
        stage, _fm, _win = self._fake_stage()
        page = stage._view.page()
        page.on_msg(S3.BRIDGE_PREFIX + json.dumps({"t": "error", "msg": "WebGL 不可用"}))
        self.assertFalse(stage.is_3d)
        self.assertIn("WebGL", stage.fallback_reason)

    def test_boot_timeout_falls_back_without_locking_2d(self):
        stage, _fm, win = self._fake_stage()
        stage._fall_back("3D 画面启动超时（下次打开会自动重试）", remember=False)
        self.assertFalse(stage.is_3d)
        self.assertNotIn("farm_3d_failed", win.fun)

    def test_farm_dialog_unavailable_panel_controls_and_retry(self):
        from miyu import fun, storage
        from miyu.farm import farm_canvas3d as C3
        from miyu.farm.farm_widget import FarmDialog, _make_canvas
        from miyu.version import VERSION
        with tempfile.TemporaryDirectory() as tmp:
            st = storage.AccountStore(tmp, os.path.join(tmp, "st"))

            class _FakeWin:
                def __init__(self) -> None:
                    self.store = st
                    self.pet_growth = fun.PetGrowth()
                    self.game_muted = False
                    self.fun = {"game_muted": False, "game_scale": 1.0, "game_opacity": 100,
                                "farm_3d_failed": True, "farm_3d_failed_ver": VERSION}

            win = _FakeWin()
            # 3D 不可用时 _make_canvas 返回 _FarmUnavailable
            c0 = _make_canvas(FarmModel(now=T0), win, None)
            self.assertIsInstance(c0, C3._FarmUnavailable)
            self.assertTrue(c0.fell_back)
            self.assertIn("失败", c0.fallback_reason)
            self.assertIn(VERSION, c0.diagnostic_text())

            dlg = FarmDialog(win)
            self.assertIsInstance(dlg.canvas, C3._FarmUnavailable)
            self.assertFalse(hasattr(dlg, "btn_3d"))
            # 一键收获 / 一键浇水 / 一键施肥可用；种植、单块施肥、铲除置灰并提示需要 3D 画面
            self.assertTrue(dlg.btn_harvest_all.isEnabled())
            self.assertTrue(dlg.btn_water_all.isEnabled())
            self.assertTrue(dlg.btn_fert_all.isEnabled())
            self.assertFalse(dlg.btn_fert_n.isEnabled())
            self.assertFalse(dlg.btn_uproot.isEnabled())
            self.assertEqual(dlg.btn_uproot.toolTip(), "需要 3D 画面")
            # 点击「重试 3D」清掉 farm_3d_failed 并原地重建画布（fakeqt 没 WebEngine，重建后仍安全落到面板）
            dlg.canvas._on_retry()
            self.assertFalse(dlg.canvas.is_3d)
            # 纯 _FarmUnavailable 重试清掉标记
            win.fun["farm_3d_failed"] = True
            c0._on_retry()
            self.assertNotIn("farm_3d_failed", win.fun)


class FertilizeAllTests(unittest.TestCase):
    """4.3.1 一键施肥：只挑成长中且本茬未施肥的地块，按剩余时间从长到短，金币不够时只施买得起的。"""

    def _farm(self, gold):
        fm = FarmModel(now=T0)
        fm.level = 10
        fm.gold = 100_000
        for i, cid in enumerate(("radish", "bokchoy", "carrot", "turnip")):
            ok, msg, _ = fm.plant(i, cid, "normal", now=T0)
            self.assertTrue(ok, msg)
        fm.gold = gold
        return fm

    def test_plan_order_cost_and_skip_rules(self):
        fm = self._farm(100_000)
        fm.fertilize_plot(1, "normal", now=T0 + 1)           # 已施过肥的跳过
        t = T0 + 40                                            # 30 秒的萝卜已成熟 → 跳过
        plan = fm.fertilize_all_plan("normal", now=t)
        plots = [x["plot"] for x in plan["all"]]
        self.assertEqual(sorted(plots), [2, 3])
        rems = [x["rem_s"] for x in plan["all"]]
        self.assertEqual(rems, sorted(rems, reverse=True))
        self.assertEqual(plan["total"], sum(CFG.fertilizer_cost(fm.plots[i].crop_id, "normal") for i in plots))
        self.assertEqual(plan["afford"], plan["all"])

    def test_partial_when_short_of_gold_and_apply(self):
        fm = self._farm(0)
        plan0 = fm.fertilize_all_plan("normal", now=T0 + 1)
        self.assertEqual(plan0["afford"], [])
        costs = {x["plot"]: x["cost"] for x in plan0["all"]}
        longest = plan0["all"][0]
        fm.gold = longest["cost"]                              # 只够施剩余时间最长的那块
        plan = fm.fertilize_all_plan("normal", now=T0 + 1)
        self.assertEqual([x["plot"] for x in plan["afford"]], [longest["plot"]])
        before_rem = fm.plots[longest["plot"]].remaining_secs(T0 + 1)
        res = fm.fertilize_all("normal", plots=[x["plot"] for x in plan["afford"]], now=T0 + 1)
        self.assertEqual([r["plot"] for r in res], [longest["plot"]])
        self.assertEqual(fm.gold, 0)
        self.assertLess(fm.plots[longest["plot"]].remaining_secs(T0 + 1), before_rem)
        self.assertEqual(fm.plots[longest["plot"]].fertilized, "normal")
        # 再施一次：同一茬不重复扣钱
        fm.gold = sum(costs.values())
        res2 = fm.fertilize_all("normal", plots=[longest["plot"]], now=T0 + 2)
        self.assertEqual(res2, [])
        self.assertEqual(fm.gold, sum(costs.values()))

    def test_dialog_confirm_cancel_and_apply(self):
        fakeqt = os.path.join(ROOT, "tests", "fakeqt")
        if fakeqt not in sys.path:
            sys.path.insert(0, fakeqt)
        from miyu import fun, storage
        from miyu.farm import farm_widget as FW
        with tempfile.TemporaryDirectory() as tmp:
            st = storage.AccountStore(tmp, os.path.join(tmp, "st"))

            class _FakeWin:
                def __init__(self) -> None:
                    self.store = st
                    self.pet_growth = fun.PetGrowth()
                    self.game_muted = False
                    self.fun = {"game_muted": False, "game_scale": 1.0, "game_opacity": 100}

            dlg = FW.FarmDialog(_FakeWin())
            m = dlg.model
            m.level, m.gold = 10, 100_000
            import time as _t
            now = _t.time()
            for i, cid in enumerate(("carrot", "turnip")):
                self.assertTrue(m.plant(i, cid, "normal", now=now)[0])
            asked = []
            orig = FW.ask
            try:
                FW.ask = lambda *a, **k: asked.append(a[2]) or False      # 取消
                gold0 = m.gold
                dlg._fertilize_all()
                self.assertEqual(m.gold, gold0)
                self.assertIn("2 块", asked[-1])
                FW.ask = lambda *a, **k: True                             # 确认
                dlg._fertilize_all()
                spent = sum(CFG.fertilizer_cost(c, "normal") for c in ("carrot", "turnip"))
                self.assertEqual(m.gold, gold0 - spent)
                self.assertEqual([m.plots[i].fertilized for i in (0, 1)], ["normal", "normal"])
                # （状态栏可能被同时达成的里程碑提示覆盖，这里只校验扣费与施肥结果）
                dlg._fertilize_all()
                self.assertIn("没有需要施肥", dlg.status_lab.text())
            finally:
                FW.ask = orig


class BadgeLayoutAssetTests(unittest.TestCase):
    def test_badge_module_rules(self):
        js = _read("web", "farm3d", "src", "badges.js")
        self.assertIn("const COLLAPSIBLE = new Set(['timer', 'protect', 'empty_steal']);", js)
        self.assertIn("layoutBadges(", _read("web", "farm3d", "src", "embed.js"))
        self.assertIn(".badge.mini{", _read("assets", "farm3d", "index.html"))


class AssetConsistencyTests(unittest.TestCase):
    """网页端模型数据必须与 farm_config / fun.SPECIES 一致，宿主页不得引用任何网络资源。"""

    def test_crop_table_matches_config(self):
        js = _read("web", "farm3d", "src", "crops.js")
        rows = re.findall(r"\['(\w+)', '([^']+)', '[^']+', '(#[0-9A-Fa-f]{6})', '(#[0-9A-Fa-f]{6})', '(\w+)', '(\w+)'\]", js)
        self.assertEqual(len(rows), len(CFG.ALL_CROPS))
        by = {r[0]: r for r in rows}
        for c in CFG.ALL_CROPS:
            self.assertIn(c.id, by)
            _id, name, body, leaf, shape, soil = by[c.id]
            self.assertEqual(name, c.name)
            self.assertEqual(body.upper(), c.body_hex.upper())
            self.assertEqual(leaf.upper(), c.leaf_hex.upper())
            self.assertEqual(shape, c.shape)
            self.assertEqual(soil, c.min_soil)

    def test_soils_and_species_match(self):
        props = _read("web", "farm3d", "src", "props.js")
        for s in CFG.SOILS:
            self.assertRegex(props, rf"{s.id}: \{{ name: '{s.name}'")
        block = re.search(r"\nSPECIES = \{(.*?)\n\}", _read("miyu", "fun.py"), re.S).group(1)
        species = re.findall(r'^\s+"(\w+)": \{"label"', block, re.M)
        self.assertGreaterEqual(len(species), 7)
        pets = _read("web", "farm3d", "src", "pets.js")
        for sid in species:
            self.assertRegex(pets, rf"\n  {sid}: \{{ label:")

    def test_host_page_is_offline_and_bridge_matches(self):
        html = _read("assets", "farm3d", "index.html")
        self.assertIn('<script src="farm3d.bundle.js"></script>', html)
        self.assertIsNone(re.search(r"(?:src|href)\s*=\s*\"(?:https?:)?//", html))
        self.assertIn("connect-src 'none'", html)
        embed = _read("web", "farm3d", "src", "embed.js")
        self.assertIn(f"const PREFIX = '{S3.BRIDGE_PREFIX}'", embed)
        for kind in set(re.findall(r"send\(\{ t: '(\w+)'", embed)):
            self.assertIn(kind, S3._MSG_TYPES)
        for f in ("kit.js", "crops.js", "props.js", "pets.js", "world.js", "badges.js"):
            self.assertNotRegex(_read("web", "farm3d", "src", f), r"https?://")

    def test_packaging_config(self):
        spec = _read("MiYu.spec")
        self.assertIn('"miyu.farm.farm_scene3d"', spec)
        self.assertIn('"miyu.farm.farm_canvas3d"', spec)
        self.assertIn("Qt6WebEngineCore.dll", spec)
        self.assertIn("PySide6-Addons", _read("requirements.txt"))
        ignore = _read(".gitignore")
        self.assertIn("assets/farm3d/farm3d.bundle.js", ignore)
        self.assertIn("web/farm3d/node_modules/", ignore)
        self.assertIn("node build.mjs", _read("build.bat"))
        self.assertIn('"three": "0.170.0"', _read("web", "farm3d", "package.json"))


if __name__ == "__main__":
    unittest.main()
