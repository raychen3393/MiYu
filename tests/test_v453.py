"""4.5.3：一键帮浇恢复一下浇完 + 帮浇经验改版（无每日上限、按作物经验×10%）+ 好地降租金不亏与分土地巨型倍数。"""
from __future__ import annotations

import json
import os
import random
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fakeqt"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from miyu import changelog, fun, version  # noqa: E402
from miyu.farm import farm_config as CFG  # noqa: E402
from miyu.farm import farm_p2p as P2P  # noqa: E402
from miyu.farm.farm_model import FarmModel  # noqa: E402
from miyu.farm.farm_widget import FarmDialog  # noqa: E402
from tests.test_farm import _MemBus, _MockAdapter  # noqa: E402
from tools import farm_sim as SIM  # noqa: E402

T0 = 1_796_280_000.0  # 2026-12-03


class _SeqRng:
    def __init__(self, vals):
        self._it = iter(vals)

    def random(self) -> float:
        return next(self._it, 0.9)

    def choice(self, seq):
        return seq[0]


class FastBatchWaterAndCompatTests(unittest.TestCase):
    def test_new_host_25_plots_water_all_at_once_no_drop(self):
        self.assertEqual(CFG.RATE_LIMIT_MAX_WATER, 30)
        self.assertEqual(CFG.RATE_LIMIT_MAX_STEAL, 14)

        t0 = time.time()
        bus = _MemBus()
        host_m = FarmModel({"v": 2, "level": 40, "gold": 100_000_000, "last_ts": t0}, now=t0)
        for idx in sorted(CFG.PLOT_RECLAIM_SPECS):
            ok, msg, _ = host_m.reclaim_plot(idx, now=t0)
            self.assertTrue(ok, msg)
        self.assertEqual(host_m.unlocked_plots(), 25)
        for i in range(25):
            ok, msg, _ = host_m.plant(i, "strawberry", "fertile", now=t0)
            self.assertTrue(ok, msg)

        vis_m = FarmModel({"v": 2, "level": 20, "gold": 50_000, "last_ts": t0}, now=t0)
        ad_h = _MockAdapter(bus, "host", "小明")
        ad_v = _MockAdapter(bus, "visitor", "访客")
        svc_h = P2P.FarmP2PService(host_m, ad_h)
        svc_v = P2P.FarmP2PService(vis_m, ad_v)
        bus.nodes["host"] = svc_h
        bus.nodes["visitor"] = svc_v
        bus.online = {"host", "visitor"}

        # 主人快照携带 rl_water: 30
        snap = host_m.public_snapshot("visitor", "小明", now=t0)
        self.assertEqual(snap.get("rl_water"), 30)
        self.assertEqual(snap["rl"]["water"], 30)
        self.assertEqual(snap["rl"]["steal"], 14)

        app = QApplication.instance() or QApplication([])
        _ = app

        class _FakeWin:
            def __init__(self) -> None:
                self.store = None
                self.pet_growth = fun.PetGrowth()
                self.farm_model = vis_m
                self.farm_p2p = svc_v
                self.game_muted = False
                self.fun = {"game_muted": False, "game_scale": 1.0, "game_opacity": 100}

        dlg = FarmDialog(_FakeWin())
        try:
            dlg.visiting_pid = "host"
            dlg.canvas.visit_snap = snap
            # 订阅 UI 回调，验证进度和完成状态文案
            seen_statuses: list[str] = []
            orig_on_ui = ad_v.on_ui_event

            def _hook_ui(kind, payload):
                orig_on_ui(kind, payload)
                dlg.on_p2p_event(kind, payload)
                if kind == "water_result":
                    seen_statuses.append(dlg.status_lab.text())

            ad_v.on_ui_event = _hook_ui
            dlg._water_all_friend()

            # 新版主人：25 块一次性全部成功，无排队、无被限流丢弃
            self.assertEqual(len(dlg._batch_queue), 0)
            self.assertEqual(vis_m.stats["water_help_ok"], 25)
            for i in range(25):
                self.assertIn("visitor", host_m.plots[i].watered_by)
            water_res = [p for k, p in ad_v.ui_events if k == "water_result"]
            self.assertEqual(len(water_res), 25)
            self.assertTrue(all(p.get("ok") for p in water_res))
            self.assertTrue(any("💧 正在帮浇 7/25…" in s for s in seen_statuses))
            self.assertEqual(dlg.status_lab.text(), "💧 帮 小明 浇完 25 块地")
        finally:
            dlg.close()

    def test_legacy_host_without_rl_water_paces_at_most_12_per_10s(self):
        app = QApplication.instance() or QApplication([])
        _ = app
        vis_m = FarmModel({"v": 2, "level": 20, "gold": 50_000, "last_ts": T0}, now=T0)
        bus = _MemBus()
        ad_v = _MockAdapter(bus, "visitor", "访客")
        svc_v = P2P.FarmP2PService(vis_m, ad_v)
        bus.nodes["visitor"] = svc_v
        bus.online = {"legacy_host", "visitor"}
        ad_v.is_peer_online = lambda pid: pid in bus.online

        sent_water: list[int] = []
        orig_send = ad_v.send_to_peer

        def _rec_send(pid, ev, payload):
            if ev == P2P.EV_WATER_REQ:
                sent_water.append(int(payload.get("plot", -1)))
                return True
            return orig_send(pid, ev, payload)

        ad_v.send_to_peer = _rec_send

        class _FakeWin:
            def __init__(self) -> None:
                self.store = None
                self.pet_growth = fun.PetGrowth()
                self.farm_model = vis_m
                self.farm_p2p = svc_v
                self.game_muted = False
                self.fun = {"game_muted": False, "game_scale": 1.0, "game_opacity": 100}

        dlg = FarmDialog(_FakeWin())
        try:
            dlg.visiting_pid = "legacy_host"
            # 旧版主人快照：不含 rl_water
            dlg.canvas.visit_snap = {
                "nick": "旧版好友",
                "level": 30,
                "unlocked": 16,
                "plots": [{"i": i, "soil": "normal", "crop": "radish", "st": "growing", "can_w": True} for i in range(16)],
            }
            dlg._water_all_friend()
            # 排队模式：速率 <= 12 次/10秒，不会一次全发完，也不丢请求
            self.assertLessEqual(dlg._batch_rate, 12)
            self.assertEqual(len(sent_water), 1)
            self.assertEqual(len(dlg._batch_queue), 15)
            # 模拟 10 秒窗口内按间隔触发定时器，10 秒内发出总数 <= 12
            interval_s = max(0.25, dlg._batch_win_s / max(1, dlg._batch_rate) + 0.03)
            elapsed = 0.0
            while elapsed + interval_s <= 10.0 and dlg._batch_queue:
                elapsed += interval_s
                dlg._pump_batch_queue()
            self.assertLessEqual(len(sent_water), 12)
            # 继续把队列全部发完，16 块全部发出、零丢失
            while dlg._batch_queue:
                dlg._pump_batch_queue()
            self.assertEqual(sorted(sent_water), list(range(16)))
        finally:
            dlg.close()


class WaterXpReworkTests(unittest.TestCase):
    def test_water_xp_formula_no_daily_cap_and_guards(self):
        # 1) 删除了每日上限常量
        self.assertFalse(hasattr(CFG, "FRIEND_WATER_XP_DAILY_CAP"))

        # 2) 公式：max(1, round(crop.xp * 10%))，未知作物按 1
        self.assertEqual(CFG.friend_water_xp("radish"), 1)
        cr_high = CFG.CROP_BY_ID["galaxy_fruit"]
        self.assertEqual(CFG.friend_water_xp("galaxy_fruit"), max(1, int(round(cr_high.xp * 0.10))))
        self.assertEqual(CFG.friend_water_xp("unknown_future_crop_xyz"), 1)
        self.assertEqual(CFG.friend_water_xp(""), 1)

        # 3) 无每日上限：连续帮浇获得总经验远超旧版 120 XP 上限仍照常到账
        helper = FarmModel({"v": 2, "level": 10, "gold": 50_000, "last_ts": T0}, now=T0)
        exp_one = CFG.friend_water_xp("galaxy_fruit")
        self.assertGreater(exp_one, 10)
        xp_before = helper.total_xp
        for k in range(25):
            ok_r, _ = helper.reserve_request("water", f"h{k}", 0, now=T0)
            self.assertTrue(ok_r)
            out = helper.apply_water_response(f"h{k}", "好友", {"ok": True, "plot": 0, "crop": "galaxy_fruit"}, now=T0)
            self.assertTrue(out["ok"])
            self.assertEqual(out["xp"], exp_one)
            self.assertNotIn("已满", out["msg"])
        self.assertEqual(helper.total_xp - xp_before, 25 * exp_one)
        self.assertGreater(helper.total_xp - xp_before, 120)

        # 4) 不认识的作物回执按 1 经验
        helper.reserve_request("water", "h_future", 0, now=T0)
        out_u = helper.apply_water_response("h_future", "未来好友", {"ok": True, "plot": 0, "crop": "alien_fruit"}, now=T0)
        self.assertTrue(out_u["ok"])
        self.assertEqual(out_u["xp"], 1)

        # 5) 同一块地每茬最多 MAX_FRIEND_WATER_PER_PLOT 次；成熟和枯死不能浇、不给经验
        host = FarmModel({"v": 2, "level": 35, "gold": 500_000, "last_ts": T0}, now=T0)
        host.plant(0, "pumpkin", "fertile", now=T0)
        host.plots[0].outcome = "normal"        # 收成是随机抽的，固定成普通，避免偶尔抽到枯死
        r1 = host.handle_water_request("u1", "甲", 0, now=T0)
        r2 = host.handle_water_request("u2", "乙", 0, now=T0)
        r3 = host.handle_water_request("u3", "丙", 0, now=T0)
        self.assertTrue(r1["ok"] and r2["ok"])
        self.assertFalse(r3["ok"])
        self.assertEqual(r3["code"], "water_limit")

        # 已成熟不能浇
        t_mat = host.plots[0].matured_at() + 5.0
        rm = host.handle_water_request("u4", "丁", 0, now=t_mat)
        self.assertFalse(rm["ok"])
        self.assertEqual(rm["code"], "mature")

        # 枯死不能浇（成熟后枯死）
        host.plant(1, "radish", "normal", now=T0)
        host.plots[1].outcome = "dead"
        rd = host.handle_water_request("u4", "丁", 1, now=host.plots[1].matured_at() + 5.0)
        self.assertFalse(rd["ok"])
        self.assertEqual(rd["code"], "dead")

    def test_alt_account_water_exploit_below_10_percent(self):
        res = SIM.simulate_alt_water_exploit(main_level=25, alt_level=1, hours=4, visit_interval_s=120.0)
        self.assertLess(
            res["ratio"], 0.10,
            f"小号刷经验占比过高：{res['water_xp_per_hr']} vs {res['farm_xp_per_hr']} ({res['ratio']*100:.2f}%)",
        )


class SoilRentAndGiantMultTests(unittest.TestCase):
    def test_good_soil_normal_harvest_no_loss_and_starlight_cap(self):
        self.assertEqual(CFG.SOIL_BY_ID["normal"].rent_mult, 0.0)
        self.assertEqual(CFG.SOIL_BY_ID["fertile"].rent_mult, 0.5)
        self.assertEqual(CFG.SOIL_BY_ID["black"].rent_mult, 1.0)
        self.assertEqual(CFG.SOIL_BY_ID["gold"].rent_mult, 1.0)
        self.assertEqual(CFG.SOIL_BY_ID["starlight"].rent_mult, 1.5)

        for crop in CFG.CROP_BY_ID.values():
            normal_sell = crop.unit_price * CFG.NORMAL_HARVEST_QTY  # 行情 1.0 普通收成卖出价
            for sid in ("normal", "fertile", "black", "gold"):
                cost = crop.seed_price + int(round(crop.seed_price * CFG.SOIL_BY_ID[sid].rent_mult))
                self.assertGreaterEqual(normal_sell, cost, f"{crop.id} on {sid}: sell={normal_sell} < cost={cost}")
            star_cost = crop.seed_price + int(round(crop.seed_price * CFG.SOIL_BY_ID["starlight"].rent_mult))
            star_loss = star_cost - normal_sell
            self.assertLessEqual(
                star_loss, int(round(crop.seed_price * 0.5)) + 1,
                f"{crop.id} on starlight loss={star_loss} > 0.5 * seed={crop.seed_price * 0.5}",
            )

    def test_gold_soil_giant_and_mutation_not_using_normal_soil_regression(self):
        # 回归测试：harvest() 在 pl.clear_crop() 之前保存了 soil_at_harvest，金壤绝不能按普通土 10 倍算
        m = FarmModel({"v": 2, "level": 35, "gold": 500_000, "last_ts": T0}, now=T0)
        m.rng = _SeqRng([0.01, 0.01, 0.9])  # 存活 -> 巨型 -> 不升级变异
        ok_p, msg_p, _ = m.plant(0, "starfruit", "gold", now=T0)
        self.assertTrue(ok_p, msg_p)
        self.assertEqual(m.plots[0].soil, "gold")
        self.assertEqual(m.plots[0].outcome, "giant")

        t_m = m.plots[0].matured_at() + 10.0
        ok_h, _, info = m.harvest(0, now=t_m)
        self.assertTrue(ok_h)
        cr = CFG.CROP_BY_ID["starfruit"]
        normal_total = cr.unit_price * CFG.NORMAL_HARVEST_QTY
        expected_gold = int(round(normal_total * CFG.giant_mult("gold")))
        wrong_normal = int(round(normal_total * CFG.giant_mult("normal")))
        self.assertNotEqual(expected_gold, wrong_normal)
        self.assertEqual(info["item"]["base_value"], expected_gold)

        # 变异同样按收获时土地的 giant_mult 计算
        m2 = FarmModel({"v": 2, "level": 35, "gold": 500_000, "last_ts": T0}, now=T0)
        m2.rng = _SeqRng([0.01, 0.01, 0.01, 0.9, 0.9])  # 存活 -> 巨型 -> 单词条非巨大化变异
        ok_p2, _, _ = m2.plant(0, "starfruit", "gold", now=T0)
        self.assertTrue(ok_p2)
        self.assertEqual(m2.plots[0].outcome, "mutation")
        ok_h2, _, info2 = m2.harvest(0, now=m2.plots[0].matured_at() + 10.0)
        self.assertTrue(ok_h2)
        mult = CFG.special_value_mult(info2["item"]["size"] == "giant", info2["item"]["traits"])
        expected_mut = int(round(normal_total * CFG.giant_mult("gold") * mult))
        self.assertEqual(info2["item"]["base_value"], expected_mut)

    def test_legacy_special_inv_base_value_unchanged(self):
        legacy_save = {
            "v": 2, "level": 25, "gold": 1000, "last_ts": T0,
            "special_inv": [
                {"uid": "old_g1", "crop": "starfruit", "form": "giant", "size": "giant", "traits": [],
                 "base_value": 123456, "ts": T0},
                {"uid": "old_m1", "crop": "starfruit", "form": "rainbow", "size": "normal", "traits": ["rainbow"],
                 "base_value": 370368, "ts": T0},
            ],
        }
        m = FarmModel(legacy_save, now=T0)
        by_uid = {it["uid"]: it["base_value"] for it in m.special_inv}
        self.assertEqual(by_uid["old_g1"], 123456)
        self.assertEqual(by_uid["old_m1"], 370368)
        # 卖出时以保存的 base_value 为基准，不受新 giant_mult 影响
        sold = m.sell_special("old_g1", day="2026-12-03", now=T0)
        self.assertEqual(sold, int(round(123456 * m.price_multiplier("starfruit", "2026-12-03"))))

    def test_golden_weekly_and_version_453(self):
        self.assertEqual(changelog.CHANGELOG[0][0], version.VERSION)
        entry = next((items for ver, _date, items in changelog.CHANGELOG if ver == "4.5.3"), None)
        self.assertIsNotNone(entry)
        self.assertIn(
            "一键帮浇恢复一下浇完；帮浇经验改为按作物经验计算、不再有每日上限；好地降租金，普通收成不再亏本（巨型倍数相应下调）",
            entry,
        )
        # 土地说明同步了新租金与巨型倍数
        self.assertIn("1.0×", CFG.SOIL_BY_ID["gold"].desc)
        self.assertIn("6.55", CFG.SOIL_BY_ID["gold"].desc)
        self.assertIn("1.0×", CFG.SOIL_BY_ID["black"].desc)
        self.assertIn("1.5×", CFG.SOIL_BY_ID["starlight"].desc)

        # 2026–2028 每周精选与合作订单黄金基线不变
        fixture_path = os.path.join(ROOT, "tests", "fixtures", "weekly_baseline_445.json")
        with open(fixture_path, encoding="utf-8") as f:
            golden = json.load(f)
        for wk, exp in golden.items():
            self.assertEqual(list(CFG.weekly_crop_ids(exp["day"])), exp["weekly_crops"], wk)
            self.assertEqual(CFG.weekly_coop_order(wk)["items"], exp["coop_items"], wk)


if __name__ == "__main__":
    unittest.main()
