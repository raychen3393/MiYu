"""4.5.0：5×5 大农田与双档浮岛 / 神话稀有度与 10 种新作物 / 5 件高阶特效装饰 / 2026-2028 周轮换回归 / 旧好友 P2P 兼容 / 批量串门节流队列。"""
from __future__ import annotations

import datetime as dt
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
from miyu.farm import farm_config as CFG  # noqa: E402
from miyu.farm import farm_p2p as P2P  # noqa: E402
from miyu.farm import farm_scene3d as S3  # noqa: E402
from miyu.farm.farm_model import FarmModel  # noqa: E402
from miyu.farm.farm_widget import FarmDialog  # noqa: E402

T0 = 1_780_000_000.0

NEW_5_DECORS = (
    "sakura_tree", "rainbow_arch", "bubble_machine", "observatory", "fairy_treehouse",
)
NEW_10_CROPS = (
    "potato", "pea", "pineapple", "avocado", "mango",
    "clover_gold", "crystal_cherry", "moon_lotus", "celestial_peony", "galaxy_fruit",
)


def _js(name: str) -> str:
    with open(os.path.join(ROOT, "web", "farm3d", "src", name), encoding="utf-8") as f:
        return f.read()


class _FakeAdapter(P2P.FarmNetworkAdapter):
    def __init__(self, my_id="host1", nick="主人"):
        self._id = my_id
        self._nick = nick
        self.sent: list[tuple[str, str, dict]] = []
        self.ui_events: list[tuple[str, dict]] = []
        self.online: set[str] = {"peer_old", "peer_new", "host1"}

    def my_id(self) -> str:
        return self._id

    def my_nick(self) -> str:
        return self._nick

    def my_pet_info(self) -> dict:
        return {"species": "cat", "name": "橘子", "level": 12}

    def online_peers(self) -> dict[str, dict]:
        return {pid: {"nick": pid, "online": True} for pid in self.online if pid != self._id}

    def is_peer_online(self, peer_id: str) -> bool:
        return peer_id in self.online

    def send_to_peer(self, peer_id: str, event: str, payload: dict) -> bool:
        self.sent.append((peer_id, event, dict(payload)))
        return True

    def broadcast(self, event: str, payload: dict) -> int:
        self.sent.append(("*", event, dict(payload)))
        return 1

    def notify_chat(self, cat: str, text: str) -> None:
        pass

    def on_state_changed(self) -> None:
        pass

    def on_ui_event(self, kind: str, data: dict) -> None:
        self.ui_events.append((kind, dict(data)))


class FarmV450Tests(unittest.TestCase):
    def test_version_and_catalog_counts(self):
        self.assertEqual(version.VERSION, "4.5.0")
        self.assertEqual(changelog.CHANGELOG[0][0], "4.5.0")
        self.assertEqual(len(CFG.FARM_DECORS), 26)
        self.assertEqual(len(CFG.ALL_CROPS), 39)
        self.assertEqual(CFG.MAX_PLOTS, 25)
        self.assertEqual(CFG.LEGACY_MAX_PLOTS, 16)
        self.assertEqual(CFG.P2P_PROTOCOL_VERSION, 1)

        # 神话稀有度与星辉土上限
        rar_map = {r[0]: r for r in CFG.RARITIES}
        self.assertIn("mythic", rar_map)
        self.assertEqual(rar_map["mythic"][1], "神话")
        self.assertEqual(rar_map["mythic"][3], 5)
        self.assertEqual(CFG.SOIL_BY_ID["starlight"].max_rarity_rank, 5)

        # 5 件高阶装饰价位 68 万 ~ 220 万，整体升序
        for did in NEW_5_DECORS:
            self.assertIn(did, CFG.FARM_DECOR_BY_ID)
            p = CFG.FARM_DECOR_BY_ID[did]["price"]
            self.assertTrue(680_000 <= p <= 2_200_000, f"{did} price {p} out of range")
        prices = [d["price"] for d in CFG.FARM_DECORS]
        self.assertEqual(prices, sorted(prices))

        # 10 种新作物与黄金四叶草定位（Lv.32 星辉土神话，不在周精选池）
        for cid in NEW_10_CROPS:
            self.assertIn(cid, CFG.CROP_BY_ID)
        cg = CFG.CROP_BY_ID["clover_gold"]
        self.assertEqual(cg.unlock_lv, 32)
        self.assertEqual(cg.min_soil, "starlight")
        self.assertEqual(cg.rarity, "mythic")
        self.assertEqual(cg.pool, "base")
        self.assertNotIn("clover_gold", CFG.WEEKLY_CROP_POOL_IDS)

    def test_new_crops_ev_strictly_within_plus_5_percent(self):
        old_crops = [c for c in CFG.ALL_CROPS if c.id not in NEW_10_CROPS]
        for cid in NEW_10_CROPS:
            nc = CFG.CROP_BY_ID[cid]
            nc_soil_rank = CFG.SOIL_ORDER.index(nc.min_soil)
            nc_ev = CFG.expected_profit_per_plot(nc.id, nc.min_soil)
            nc_rate = nc_ev / (nc.grow_secs / 60.0)
            peers = [
                oc for oc in old_crops
                if oc.unlock_lv <= nc.unlock_lv
                and CFG.SOIL_ORDER.index(oc.min_soil) <= nc_soil_rank
                and (oc.pool == "overnight") == (nc.pool == "overnight")
            ]
            self.assertTrue(peers, f"no comparison peers for {cid}")
            best_rate = max(
                CFG.expected_profit_per_plot(oc.id, nc.min_soil) / (oc.grow_secs / 60.0)
                for oc in peers
            )
            ratio = nc_rate / best_rate
            self.assertLessEqual(
                ratio, 1.05,
                f"crop {cid} rate {nc_rate:.2f}/m exceeds +5% cap vs best existing {best_rate:.2f}/m ({ratio:.3f}x)",
            )

    def test_weekly_2026_to_2028_golden_regression(self):
        fixture_path = os.path.join(ROOT, "tests", "fixtures", "weekly_baseline_445.json")
        self.assertTrue(os.path.isfile(fixture_path))
        with open(fixture_path, encoding="utf-8") as f:
            golden = json.load(f)
        self.assertGreaterEqual(len(golden), 150)

        for wk, exp in golden.items():
            got_crops = list(CFG.weekly_crop_ids(exp["day"]))
            got_coop = CFG.weekly_coop_order(wk)
            self.assertEqual(got_crops, exp["weekly_crops"], f"weekly_crop_ids mismatch on {wk}")
            self.assertEqual(got_coop["items"], exp["coop_items"], f"weekly_coop_order mismatch on {wk}")

    def test_plot_17_to_25_reclaim_and_island_expansion(self):
        # 旧 16 块存档升级兼容
        legacy = {"v": 2, "level": 40, "gold": 1_000_000, "last_ts": T0}
        m = FarmModel(legacy, now=T0)
        self.assertEqual(m.unlocked_plots(), 16)
        self.assertFalse(m.is_island_expanded())
        st16 = S3.scene_state(m, None, {"species": "cat", "name": "橘子", "level": 10},
                              now=T0, hover=-1, selected=-1, dark=False)
        self.assertEqual(st16["grid"], 4)
        self.assertFalse(st16["expanded"])

        # 不能跳过第 17 块直接开第 18 块
        ok, _msg, _exp = m.reclaim_plot(17, now=T0)
        self.assertFalse(ok)

        # 等级不足不能开垦
        m_low = FarmModel({"v": 2, "level": 33, "gold": 1_000_000, "last_ts": T0}, now=T0)
        ok, msg, _exp = m_low.reclaim_plot(16, now=T0)
        self.assertFalse(ok)
        self.assertIn("34", msg)

        # 金币不足不能开垦
        m_poor = FarmModel({"v": 2, "level": 34, "gold": 1_000, "last_ts": T0}, now=T0)
        ok, msg, _exp = m_poor.reclaim_plot(16, now=T0)
        self.assertFalse(ok)
        self.assertIn("金币", msg)

        # 按序开垦第 17 块（idx=16）→ 触发大浮岛扩建 & 5×5 视图
        ok, msg, expanded_now = m.reclaim_plot(16, now=T0)
        self.assertTrue(ok, msg)
        self.assertTrue(expanded_now)
        self.assertEqual(m.unlocked_plots(), 17)
        self.assertTrue(m.is_island_expanded())
        st17 = S3.scene_state(m, None, {"species": "cat", "name": "橘子", "level": 10},
                              now=T0, hover=-1, selected=-1, dark=False)
        self.assertEqual(st17["grid"], 5)
        self.assertTrue(st17["expanded"])
        self.assertEqual(len(st17["plots"]), 25)
        self.assertFalse(st17["plots"][16].get("locked", False))
        self.assertTrue(st17["plots"][17].get("locked", False))
        self.assertGreater(st17["plots"][17].get("reclaimCost", 0), 0)

        # 继续开完到第 25 块（idx=24）
        for idx in range(17, 25):
            ok, msg, _exp = m.reclaim_plot(idx, now=T0)
            self.assertTrue(ok, f"reclaim {idx} failed: {msg}")
        self.assertEqual(m.unlocked_plots(), 25)
        self.assertIsNone(m.next_reclaim_plot())

        # 存盘重载完整保留 25 块
        m2 = FarmModel(m.to_dict(now=T0), now=T0)
        self.assertEqual(m2.unlocked_plots(), 25)
        self.assertTrue(m2.is_island_expanded())

    def test_old_friend_p2p_snapshot_compat_and_water_rate_limit(self):
        m = FarmModel({"v": 2, "level": 40, "gold": 2_000_000, "last_ts": T0}, now=T0)
        for idx in range(16, 25):
            ok, _msg, _exp = m.reclaim_plot(idx, now=T0)
            self.assertTrue(ok)
        for idx in range(25):
            m.plant(idx, "potato", now=T0)

        ad = _FakeAdapter("host1", "主人")
        net = P2P.FarmP2PService(m, ad)

        # 1) 旧版好友请求快照（pv=1，无 maxp）→ 下发截断到前 16 块，绝不出现 i >= 16
        net.on_message("peer_old", P2P.EV_SNAP_REQ, {"pv": 1}, now=T0, mono=100.0)
        snap_old = [p for pid, ev, p in ad.sent if pid == "peer_old" and ev == P2P.EV_SNAP_RESP][-1]
        self.assertEqual(snap_old["unlocked"], 16)
        self.assertTrue(all(int(pl["i"]) < 16 for pl in snap_old["plots"]))
        self.assertEqual(len(snap_old["plots"]), 16)

        # 2) 新版好友请求快照（pv=1, maxp=25）→ 下发 25 块地 + 限流字段 rl
        net.on_message("peer_new", P2P.EV_SNAP_REQ, {"pv": 1, "maxp": 25}, now=T0, mono=100.0)
        snap_new = [p for pid, ev, p in ad.sent if pid == "peer_new" and ev == P2P.EV_SNAP_RESP][-1]
        self.assertEqual(snap_new["unlocked"], 25)
        self.assertEqual(len(snap_new["plots"]), 25)
        self.assertIn("rl", snap_new)
        self.assertEqual(snap_new["rl"]["steal"], CFG.RATE_LIMIT_MAX_STEAL)
        self.assertEqual(snap_new["rl"]["water"], CFG.RATE_LIMIT_MAX_WATER)

        # 3) 自己发出的 request_snapshot 仍保持 pv=1 且携带 maxp=25
        ad.sent.clear()
        self.assertTrue(net.request_snapshot("peer_new"))
        _pid, _ev, req = ad.sent[-1]
        self.assertEqual(req["pv"], 1)
        self.assertEqual(req["maxp"], 25)

        # 4) 主人端帮浇限流：超过 RATE_LIMIT_MAX_WATER 后回传一条 rate_limited（每窗口仅 1 条）
        ad.sent.clear()
        for k in range(CFG.RATE_LIMIT_MAX_WATER + 4):
            net.on_message("peer_new", P2P.EV_WATER_REQ, {"pv": 1, "plot": k % 25}, now=T0 + 0.1, mono=200.0)
        water_resps = [p for pid, ev, p in ad.sent if pid == "peer_new" and ev == P2P.EV_WATER_RESP]
        rl_resps = [p for p in water_resps if p.get("code") == "rate_limited"]
        self.assertEqual(len(rl_resps), 1)

    def test_paced_batch_queue_respects_host_rate_limit(self):
        from miyu import fun
        app = QApplication.instance() or QApplication([])
        _ = app
        m = FarmModel({"v": 2, "level": 40, "gold": 500_000, "last_ts": T0}, now=T0)
        ad = _FakeAdapter("me", "访客")
        net = P2P.FarmP2PService(m, ad)

        class _FakeWin:
            def __init__(self) -> None:
                self.store = None
                self.pet_growth = fun.PetGrowth()
                self.farm_model = m
                self.farm_p2p = net
                self.game_muted = False
                self.fun = {"game_muted": False, "game_scale": 1.0, "game_opacity": 100}

        dlg = FarmDialog(_FakeWin())
        try:
            # 模拟串门 25 块可浇水地块，主人限流每窗口 10 次
            dlg.visiting_pid = "peer_new"
            dlg.canvas.visit_snap = {
                "nick": "大农场好友",
                "level": 40,
                "unlocked": 25,
                "rl": {"steal": 14, "water": 10, "win": 10},
                "plots": [
                    {"i": i, "soil": "normal", "crop": "potato", "st": "growing", "can_w": True}
                    for i in range(25)
                ],
            }
            ad.sent.clear()
            dlg._water_all_friend()
            # 匀速队列：速率被主人限流约束到 10 - 2 = 8 次/10s，立即发第 1 块，其余 24 块排队不一次性打爆
            water_sent = [p for pid, ev, p in ad.sent if pid == "peer_new" and ev == P2P.EV_WATER_REQ]
            self.assertEqual(dlg._batch_rate, 8)
            self.assertEqual(len(water_sent), 1)
            self.assertEqual(len(dlg._batch_queue), 24)
            # 模拟下一次定时器触发继续发送第 2 块
            dlg._pump_batch_queue()
            water_sent2 = [p for pid, ev, p in ad.sent if pid == "peer_new" and ev == P2P.EV_WATER_REQ]
            self.assertEqual(len(water_sent2), 2)
            self.assertEqual(len(dlg._batch_queue), 23)
            # 离开好友农场立即清空队列
            dlg._leave_visit()
            self.assertEqual(len(dlg._batch_queue), 0)
        finally:
            dlg.close()

    def test_3d_expansion_vfx_batching_and_idle_throttle(self):
        extra = _js("decor-extra.js")
        extra_code = re.sub(r"//.*", "", extra)
        estate = _js("estate.js")
        world = _js("world.js")
        island = _js("island.js")
        embed = _js("embed.js")
        kit = _js("kit.js")

        # 5 件高阶装饰全部零真光源、零 pow(
        self.assertNotIn("PointLight", extra_code)
        self.assertNotIn("SpotLight", extra_code)
        self.assertNotIn("pow(", extra_code)

        # 双档浮岛 & 单套等比外扩 & 5×5 视角 & 静态合批
        self.assertIn("ISLAND_BIG", island)
        self.assertIn("EXPAND_SX", island)
        self.assertIn("EXPAND_SZ", island)
        self.assertIn("farm5:", embed)
        self.assertIn("bakeStatic", kit)
        self.assertIn("bakeStatic", estate)
        self.assertNotIn("OrbitControls", embed)

        # 空闲 8–10 FPS 限频（IDLE_ANIM_MS 在 100..125ms 之间）
        m_idle = re.search(r"IDLE_ANIM_MS\s*=\s*(\d+)", embed)
        self.assertIsNotNone(m_idle)
        idle_ms = int(m_idle.group(1))
        self.assertTrue(100 <= idle_ms <= 125, f"IDLE_ANIM_MS={idle_ms} outside 8-10 FPS window")

        # bundle 包含全部 5 件高阶装饰与 10 种新作物
        bundle_path = os.path.join(ROOT, "assets", "farm3d", "farm3d.bundle.js")
        self.assertTrue(os.path.isfile(bundle_path))
        with open(bundle_path, encoding="utf-8") as f:
            bundle = f.read()
        for did in NEW_5_DECORS:
            self.assertIn(did, estate)
            self.assertIn(did, world)
            self.assertIn(did, bundle)
        for cid in NEW_10_CROPS:
            self.assertIn(cid, bundle)


if __name__ == "__main__":
    unittest.main()
