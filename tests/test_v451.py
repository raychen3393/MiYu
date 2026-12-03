"""4.5.1：C 改良版专项测试 — 神秘种子（限购/防改时间/确定性/10万次概率与保底/折算×1.3/偷菜与旧好友兼容/普通土0巨型/图鉴与展览馆）、Lv.26 扩建、四叶草 Lv.30、迷你泡泡机、经济校准目标。"""
from __future__ import annotations

import datetime as dt
import json
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fakeqt"))

from miyu import changelog, version  # noqa: E402
from miyu.farm import farm_config as CFG  # noqa: E402
from miyu.farm import farm_p2p as P2P  # noqa: E402
from miyu.farm import farm_scene3d as S3  # noqa: E402
from miyu.farm.farm_model import FarmModel  # noqa: E402
from tools.farm_sim import simulate_persona  # noqa: E402


def _ts(year: int, month: int, day: int, hour: int = 12) -> float:
    return dt.datetime(year, month, day, hour, 0).timestamp()


class _FakeNet(P2P.FarmNetworkAdapter):
    def __init__(self, my_id="host1", nick="主人"):
        self._id = my_id
        self._nick = nick
        self.sent: list[tuple[str, str, dict]] = []

    def my_id(self) -> str:
        return self._id

    def my_nick(self) -> str:
        return self._nick

    def my_pet_info(self) -> dict:
        return {"species": "cat", "name": "橘子", "level": 10}

    def online_peers(self) -> dict[str, dict]:
        return {"peer_old": {"nick": "旧好友", "online": True}, "peer_new": {"nick": "新好友", "online": True}}

    def is_peer_online(self, peer_id: str) -> bool:
        return peer_id in ("peer_old", "peer_new", "host1")

    def send_to_peer(self, peer_id: str, msg_type: str, payload: dict) -> bool:
        self.sent.append((peer_id, msg_type, dict(payload)))
        return True


class FarmV451Tests(unittest.TestCase):
    def test_daily_limit_2_and_anti_clock_backdate(self):
        t_day1 = _ts(2026, 12, 3, 10)
        m = FarmModel({"v": 2, "level": 4, "gold": 50_000, "last_ts": t_day1}, now=t_day1)
        # Lv.4 尚未解锁
        ok, msg, _ = m.buy_mystery_seed("playerA", now=t_day1)
        self.assertFalse(ok)
        self.assertIn("5", msg)

        # Lv.5 起每天限 2 颗
        m.level = 5
        ok1, _, s1 = m.buy_mystery_seed("playerA", now=t_day1)
        ok2, _, s2 = m.buy_mystery_seed("playerA", now=t_day1 + 60)
        ok3, msg3, _ = m.buy_mystery_seed("playerA", now=t_day1 + 120)
        self.assertTrue(ok1)
        self.assertTrue(ok2)
        self.assertFalse(ok3)
        self.assertIn("2", msg3)
        self.assertTrue(s1["pity"])  # 人生首颗必出神话
        self.assertEqual(s1["rarity"], "mythic")

        # 把日期往后调到 12-10 买 1 颗，再把日期调回 12-04 ～ 12-09：在真实日期追上之前都不能再买！
        t_future = _ts(2026, 12, 10, 10)
        ok_f, _, _ = m.buy_mystery_seed("playerA", now=t_future)
        self.assertTrue(ok_f)
        self.assertEqual(m.mystery_latest_day, "2026-12-10")

        for back_day in (4, 5, 8, 9):
            ok_b, msg_b, _ = m.buy_mystery_seed("playerA", now=_ts(2026, 12, back_day, 10))
            self.assertFalse(ok_b, f"should block backdated buy on 12-{back_day:02d}")
            self.assertIn("2026-12-10", msg_b)

        # 追上到 12-10（已买 1 颗，还能买第 2 颗，第 3 颗被限购），次日 12-11 恢复 2 颗
        ok_same2, _, _ = m.buy_mystery_seed("playerA", now=_ts(2026, 12, 10, 15))
        ok_same3, _, _ = m.buy_mystery_seed("playerA", now=_ts(2026, 12, 10, 16))
        self.assertTrue(ok_same2)
        self.assertFalse(ok_same3)
        ok_next, _, _ = m.buy_mystery_seed("playerA", now=_ts(2026, 12, 11, 10))
        self.assertTrue(ok_next)

    def test_deterministic_draw_same_player_day_seq(self):
        t0 = _ts(2026, 12, 5, 10)
        base = {"v": 2, "level": 8, "gold": 50_000, "ms_total": 3, "ms_pity": 2, "last_ts": t0}
        m1 = FarmModel(base, now=t0)
        m2 = FarmModel(base, now=t0)
        ok1, _, s1 = m1.buy_mystery_seed("alice_id", now=t0)
        ok2, _, s2 = m2.buy_mystery_seed("alice_id", now=t0)
        self.assertTrue(ok1 and ok2)
        self.assertEqual(s1["crop"], s2["crop"])
        self.assertEqual(s1["rarity"], s2["rarity"])
        self.assertEqual(s1["seed_price"], s2["seed_price"])
        self.assertEqual(s1["unit_price"], s2["unit_price"])
        self.assertEqual(s1["xp"], s2["xp"])

        # 重开再买第 2 颗同样确定性一致
        ok1b, _, s1b = m1.buy_mystery_seed("alice_id", now=t0 + 10)
        ok2b, _, s2b = m2.buy_mystery_seed("alice_id", now=t0 + 10)
        self.assertTrue(ok1b and ok2b)
        self.assertEqual(s1b["crop"], s2b["crop"])

    def test_100k_distribution_first_mythic_pity16_and_save_roundtrip(self):
        # 1) 10 万次非保底抽样概率分布：稀有 50% / 史诗 30% / 传说 15% / 神话 5%（允许 ±1% 统计误差）
        counts = {"rare": 0, "epic": 0, "legendary": 0, "mythic": 0}
        N = 100_000
        for i in range(N):
            _cid, rar, was_pity = CFG.draw_mystery_crop(
                f"u{i % 97}", f"2026-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}", i,
                player_level=10, total_bought=5, pity_count=0,
            )
            self.assertFalse(was_pity)
            counts[rar] += 1
        self.assertAlmostEqual(counts["rare"] / N, 0.50, delta=0.01)
        self.assertAlmostEqual(counts["epic"] / N, 0.30, delta=0.01)
        self.assertAlmostEqual(counts["legendary"] / N, 0.15, delta=0.01)
        self.assertAlmostEqual(counts["mythic"] / N, 0.05, delta=0.01)

        # 2) 人生首颗必出神话（常规神话或神秘专属神话）
        cid0, rar0, pity0 = CFG.draw_mystery_crop("newbie", "2026-12-03", 1, player_level=5, total_bought=0, pity_count=0)
        self.assertEqual(rar0, "mythic")
        self.assertTrue(pity0)
        self.assertIn(cid0, set(CFG.MYSTERY_POOLS_BY_RARITY["mythic"]) | set(CFG.MYSTERY_EXCLUSIVE_BY_RARITY["mythic"]))

        # 3) 连续 MYSTERY_SEED_PITY_LIMIT 颗未出神话，下一颗必出神话；且保底计数存档往返不丢
        pity_lim = CFG.MYSTERY_SEED_PITY_LIMIT
        t0 = _ts(2026, 12, 3, 9)
        m = FarmModel({"v": 2, "level": 6, "gold": 100_000, "ms_total": 1, "ms_pity": pity_lim - 1, "last_ts": t0}, now=t0)
        # 先找一个不会自然抽中神话的 (player_id, day, seq=1) 验证 pity 达到上限
        pid = "pity_tester"
        for k in range(50):
            cand = f"pity_tester_{k}"
            _, r_chk, _ = CFG.draw_mystery_crop(cand, "2026-12-03", 1, player_level=6, total_bought=1, pity_count=pity_lim - 1)
            if r_chk != "mythic":
                pid = cand
                break
        ok_a, _, sa = m.buy_mystery_seed(pid, now=t0)
        self.assertTrue(ok_a)
        self.assertNotEqual(sa["rarity"], "mythic")
        self.assertEqual(m.mystery_pity, pity_lim)

        # 存盘再读回，保底计数完整保留
        saved = m.to_dict(now=t0)
        m2 = FarmModel(saved, now=t0 + 60)
        self.assertEqual(m2.mystery_pity, pity_lim)
        self.assertEqual(m2.mystery_total_bought, 2)

        # 下一颗（pity == pity_lim）必出神话，且出神话后保底归零
        ok_b, _, sb = m2.buy_mystery_seed(pid, now=t0 + 60)
        self.assertTrue(ok_b)
        self.assertEqual(sb["rarity"], "mythic")
        self.assertTrue(sb["pity"])
        self.assertEqual(m2.mystery_pity, 0)

    def test_mystery_harvest_scaled_1_3x_independent_of_crop_and_no_normal_inv(self):
        # 比较同档位同时长（20m standard）的三种作物：4.5.4 普通收获进 ~ms 仓库、不直接给金币，经验仍按当前等级 ×1.3 且与原作物无关
        lv = 7
        t0 = _ts(2026, 12, 4, 10)
        xp_results = []
        for cid in ("grape", "clover_gold", "peach"):
            stats = CFG.mystery_scaled_stats(cid, lv)
            m = FarmModel({"v": 2, "level": lv, "gold": 50_000, "last_ts": t0}, now=t0, rng=random.Random(1))
            m.achievements = {a[0]: "2026-12-01" for a in CFG.FARM_ACHIEVEMENTS}
            m.rng = type("_FixedRng", (), {"random": lambda self: 0.5, "choice": lambda self, s: s[0]})()
            m.mystery_bag.append({
                "uid": f"u_{cid}", "crop": cid, "rarity": CFG.CROP_BY_ID[cid].rarity, "pity": False,
                "seed_price": stats["seed_price"], "unit_price": stats["unit_price"], "xp": stats["xp"],
                "buy_lv": lv, "day": "2026-12-04",
            })
            ok_p, msg_p, _ = m.plant_mystery_seed(0, "normal", now=t0)
            self.assertTrue(ok_p, msg_p)
            gold_before = m.gold
            xp_before = m.total_xp
            ok_h, msg_h, info = m.harvest(0, now=t0 + 7200)
            self.assertTrue(ok_h, msg_h)
            # 仓库用 ~ms 单独编号存放，不混入普通编号
            self.assertNotIn(cid, m.normal_inv)
            self.assertEqual(m.normal_inv.get(f"{cid}~ms"), CFG.NORMAL_HARVEST_QTY)
            self.assertEqual(m.mastery_counts.get(cid, 0), 0)
            self.assertEqual(m.gold, gold_before)
            self.assertEqual(info["xp"], stats["xp"])
            self.assertEqual(m.total_xp - xp_before, stats["xp"])
            xp_results.append(info["xp"])

        # 三种不同等级/稀有度的同档位同时长作物，收获经验 100% 相同（与开出的是哪种作物无关）
        self.assertEqual(xp_results[0], xp_results[1])
        self.assertEqual(xp_results[1], xp_results[2])

    def test_steal_mystery_plot_new_and_legacy_peer(self):
        t0 = _ts(2026, 12, 4, 10)
        # Lv.6 主人种下一颗神秘银河星辰果
        host = FarmModel({"v": 2, "level": 6, "gold": 50_000, "last_ts": t0}, now=t0)
        host.rng = type("_FixedRng", (), {"random": lambda self: 0.5, "choice": lambda self, s: s[0]})()
        stats = CFG.mystery_scaled_stats("galaxy_fruit", 6)
        host.mystery_bag.append({
            "uid": "u_gal", "crop": "galaxy_fruit", "rarity": "mythic", "pity": True,
            "seed_price": stats["seed_price"], "unit_price": stats["unit_price"], "xp": stats["xp"],
            "buy_lv": 6, "day": "2026-12-04",
        })
        ok_p, msg_p, _ = host.plant_mystery_seed(0, "normal", now=t0)
        self.assertTrue(ok_p, msg_p)
        t_mat = t0 + 10_000  # 远过成熟与保护期

        ad = _FakeNet("host1", "主人")
        net = P2P.FarmP2PService(host, ad)

        # 1) 旧版视角（无 maxp）：神秘地块一律 can=False
        net.on_message("peer_old", P2P.EV_SNAP_REQ, {"pv": 1}, now=t_mat, mono=100.0)
        snap_old = [p for pid, ev, p in ad.sent if pid == "peer_old" and ev == P2P.EV_SNAP_RESP][-1]
        p0_old = next(pl for pl in snap_old["plots"] if pl["i"] == 0)
        self.assertFalse(p0_old["can"])

        # 2) 新版视角（带 maxp=25）：成熟神秘地块可偷 can=True
        net.on_message("peer_new", P2P.EV_SNAP_REQ, {"pv": 1, "maxp": 25}, now=t_mat, mono=100.0)
        snap_new = [p for pid, ev, p in ad.sent if pid == "peer_new" and ev == P2P.EV_SNAP_RESP][-1]
        p0_new = next(pl for pl in snap_new["plots"] if pl["i"] == 0)
        self.assertTrue(p0_new["can"])
        self.assertTrue(p0_new.get("ms"))

        # 3) 4.5.4：成熟神秘地块被偷，偷菜者看到并得到揭晓后的作物，按原作物正常价格结算（与偷正常作物一致）
        host.rng = type("_NoCatchRng", (), {"random": lambda self: 0.99, "choice": lambda self, s: s[0]})()
        resp = host.handle_steal_request("thief1", "小偷", 0, guard_pet={"level": 1}, now=t_mat)
        self.assertTrue(resp["ok"])
        self.assertTrue(resp.get("mystery"))
        orig_price = CFG.CROP_BY_ID["galaxy_fruit"].unit_price
        self.assertEqual(resp["value"], orig_price)

        thief = FarmModel({"v": 2, "level": 5, "gold": 1_000, "last_ts": t_mat}, now=t_mat)
        thief.reserve_request("steal", "host1", 0, now=t_mat)
        out = thief.apply_steal_response("host1", "主人", resp, now=t_mat)
        self.assertTrue(out["ok"])
        self.assertEqual(out["value"], orig_price)
        self.assertEqual(thief.normal_inv.get("galaxy_fruit"), 1)

        # 4) 恶意回包夸大露珠 value → 偷菜者仍用本机原价封顶
        thief.reserve_request("steal", "host1", 1, now=t_mat)
        g1 = thief.gold
        forged = dict(resp, plot=1, kind="dew", value=999_999)
        thief.apply_steal_response("host1", "主人", forged, now=t_mat)
        self.assertEqual(thief.gold - g1, orig_price)

    def test_normal_soil_mystery_crop_zero_giant_rate(self):
        # 哪怕在甘露日（giant_bonus=+0.05）且 RNG 总是极小值 0.0001，普通土种神秘作物巨型率仍严格为 0%！
        # 找一个甘露日
        dew_ts = None
        for d_off in range(60):
            ts = _ts(2026, 12, 1, 12) + d_off * 86400
            day = dt.datetime.fromtimestamp(ts).date().isoformat()
            if CFG.daily_forecast(day)["giant_bonus"] > 0:
                dew_ts = ts
                break
        self.assertIsNotNone(dew_ts)
        m = FarmModel({"v": 2, "level": 6, "gold": 50_000, "last_ts": dew_ts}, now=dew_ts)
        m.rng = type("_TinyRng", (), {"random": lambda self: 0.0001, "choice": lambda self, s: s[0]})()
        stats = CFG.mystery_scaled_stats("galaxy_fruit", 6)
        for trial in range(10):
            m.mystery_bag.append({
                "uid": f"u_{trial}", "crop": "galaxy_fruit", "rarity": "mythic", "pity": False,
                "seed_price": stats["seed_price"], "unit_price": stats["unit_price"], "xp": stats["xp"],
                "buy_lv": 6, "day": "2026-12-01",
            })
            ok, msg, _ = m.plant_mystery_seed(0, "normal", now=dew_ts)
            self.assertTrue(ok, msg)
            self.assertEqual(m.plots[0].outcome, "normal", "normal soil must have 0% giant rate for mystery crop")
            m.plots[0].clear_crop()

    def test_codex_and_gallery_record_real_crop_and_form(self):
        t0 = _ts(2026, 12, 4, 10)
        # 在沃土种出巨型神秘银河星辰果，检查图鉴、special_inv、展览馆往返都记真实作物与形态，且售价按折算不吃行情
        m = FarmModel({"v": 2, "level": 6, "gold": 50_000, "last_ts": t0}, now=t0)
        # 第 1 次 rand=0.1 (< surv 0.85 存活), 第 2 次 rand=0.01 (< giant_rate 0.05 巨型), 第 3 次 rand=0.9 (>= 0.25 保持巨型非变异)
        seq_vals = iter([0.1, 0.01, 0.9])
        m.rng = type("_SeqRng", (), {"random": lambda self: next(seq_vals, 0.5), "choice": lambda self, s: s[0]})()
        stats = CFG.mystery_scaled_stats("galaxy_fruit", 6)
        m.mystery_bag.append({
            "uid": "u_gal", "crop": "galaxy_fruit", "rarity": "mythic", "pity": True,
            "seed_price": stats["seed_price"], "unit_price": stats["unit_price"], "xp": stats["xp"],
            "buy_lv": 6, "day": "2026-12-04",
        })
        ok_p, msg_p, _ = m.plant_mystery_seed(0, "fertile", now=t0)
        self.assertTrue(ok_p, msg_p)
        self.assertEqual(m.plots[0].outcome, "giant")

        ok_h, msg_h, info = m.harvest(0, now=t0 + 10_000)
        self.assertTrue(ok_h, msg_h)
        # 图鉴记录真实作物 ID 与 giant 形态
        self.assertIn("giant", m.codex.get("galaxy_fruit", set()))
        self.assertNotIn("galaxy_fruit", m.normal_inv)
        item = info["item"]
        self.assertTrue(item.get("mystery"))
        cr_gal = CFG.CROP_BY_ID["galaxy_fruit"]
        expected_base = int(round(cr_gal.unit_price * CFG.NORMAL_HARVEST_QTY * CFG.giant_mult("fertile")))
        self.assertEqual(item["base_value"], expected_base)

        # 放入展览馆：记录真实作物 ID 与 giant 体型
        ok_g, _ = m.add_exhibit_special(item["uid"], now=t0 + 10_010)
        self.assertTrue(ok_g)
        self.assertEqual(m.gallery[0]["crop"], "galaxy_fruit")
        self.assertEqual(m.gallery[0]["size"], "giant")
        self.assertTrue(m.gallery[0].get("mystery"))

        # 撤展回仓库后卖出，按原作物巨型正常价格 + 当日行情入账
        ok_r, _ = m.remove_exhibit(item["uid"], now=t0 + 10_020)
        self.assertTrue(ok_r)
        sold = m.sell_special(item["uid"], day="2026-12-04", now=t0 + 10_030)
        self.assertEqual(sold, int(round(expected_base * m.price_multiplier("galaxy_fruit", "2026-12-04"))))

    def test_weekly_2026_to_2028_golden_unchanged(self):
        fixture_path = os.path.join(ROOT, "tests", "fixtures", "weekly_baseline_445.json")
        with open(fixture_path, encoding="utf-8") as f:
            golden = json.load(f)
        self.assertGreaterEqual(len(golden), 150)
        for wk, exp in golden.items():
            self.assertEqual(list(CFG.weekly_crop_ids(exp["day"])), exp["weekly_crops"], wk)
            self.assertEqual(CFG.weekly_coop_order(wk)["items"], exp["coop_items"], wk)

    def test_legacy_save_defaults_and_mystery_fields_roundtrip(self):
        t0 = _ts(2026, 12, 3, 12)
        legacy = {"v": 2, "level": 18, "gold": 12_345, "last_ts": t0}
        m = FarmModel(legacy, now=t0)
        self.assertEqual(m.mystery_day, "")
        self.assertEqual(m.mystery_bought_today, 0)
        self.assertEqual(m.mystery_latest_day, "")
        self.assertEqual(m.mystery_total_bought, 0)
        self.assertEqual(m.mystery_pity, 0)
        self.assertEqual(m.mystery_bag, [])

        # 买 1 颗后存盘再读回，所有新字段完整保留
        ok, _, seed = m.buy_mystery_seed("legacy_user", now=t0)
        self.assertTrue(ok)
        raw = m.to_dict(now=t0)
        m2 = FarmModel(raw, now=t0 + 10)
        self.assertEqual(m2.mystery_day, "2026-12-03")
        self.assertEqual(m2.mystery_bought_today, 1)
        self.assertEqual(m2.mystery_latest_day, "2026-12-03")
        self.assertEqual(m2.mystery_total_bought, 1)
        self.assertEqual(m2.mystery_pity, m.mystery_pity)
        self.assertEqual(len(m2.mystery_bag), 1)
        self.assertEqual(m2.mystery_bag[0]["crop"], seed["crop"])
        self.assertEqual(m2.mystery_bag[0]["unit_price"], seed["unit_price"])

    def test_plot_unlock_monotonic_lv26_legacy_free_and_mini_bubble(self):
        # 1) 版本同步（4.5.1 之后版本仍保留 4.5.1 更新记录）
        self.assertEqual(changelog.CHANGELOG[0][0], version.VERSION)
        self.assertIn("4.5.1", [v for v, _, _ in changelog.CHANGELOG])

        # 2) 地块解锁表：免费 1-16 与开垦 17-25 各自单调递增，第 17 块 Lv.26 / 35,000
        self.assertEqual(list(CFG.FREE_PLOT_UNLOCK_LEVELS), sorted(CFG.FREE_PLOT_UNLOCK_LEVELS))
        self.assertEqual(list(CFG.RECLAIM_PLOT_UNLOCK_LEVELS), sorted(CFG.RECLAIM_PLOT_UNLOCK_LEVELS))
        self.assertEqual(CFG.PLOT_RECLAIM_SPECS[16], (26, 35_000))
        self.assertEqual(CFG.PLOT_UNLOCK_LEVELS[16], 26)
        self.assertEqual(CFG.RECLAIM_PLOT_UNLOCK_LEVELS, (26, 28, 30, 31, 33, 35, 36, 38, 40))

        # 3) 4.4.5 存档的免费地块数在所有等级 1..40 完全不变
        expected_free = (1, 1, 1, 1, 1, 1, 1, 1, 1, 4, 8, 12, 16, 22, 28, 34)
        for lv in range(1, 41):
            m = FarmModel({"v": 2, "level": lv, "gold": 100_000, "last_ts": _ts(2026, 12, 3)}, now=_ts(2026, 12, 3))
            exp_cnt = sum(1 for req in expected_free if lv >= req)
            self.assertEqual(m.unlocked_plots(), exp_cnt, f"Lv.{lv} free plots drifted")

        # 4) Lv.26 先开垦第 17 块（idx=16）→ 触发大浮岛扩建，但不提前赠送 Lv.28/34 的第 15/16 块免费地
        t0 = _ts(2026, 12, 3)
        m26 = FarmModel({"v": 2, "level": 26, "gold": 100_000, "last_ts": t0}, now=t0)
        self.assertEqual(m26.unlocked_plots(), 14)
        ok, msg, info = m26.reclaim_plot(16, now=t0)
        self.assertTrue(ok, msg)
        self.assertTrue(info["expanded"])
        self.assertEqual(m26.unlocked_plots(), 15)
        self.assertTrue(m26.is_plot_unlocked(16))
        self.assertFalse(m26.is_plot_unlocked(14))  # Lv.28 免费地仍未解锁
        self.assertFalse(m26.is_plot_unlocked(15))  # Lv.34 免费地仍未解锁
        st26 = S3.scene_state(m26, None, {"species": "cat", "name": "橘子", "level": 10},
                              now=t0, hover=-1, selected=-1, dark=False)
        self.assertEqual(st26["grid"], 5)
        self.assertTrue(st26["expanded"])
        self.assertTrue(st26["plots"][14].get("locked"))
        self.assertTrue(st26["plots"][15].get("locked"))
        self.assertFalse(st26["plots"][16].get("locked", False))

        # 5) 黄金四叶草 Lv.30（星辉土神话）
        self.assertEqual(CFG.CROP_BY_ID["clover_gold"].unlock_lv, 30)
        self.assertEqual(CFG.CROP_BY_ID["clover_gold"].min_soil, "starlight")

        # 6) 迷你泡泡机 Lv.8 解锁，40,000 金币，共 27 件装饰，零真光源且已进 bundle
        self.assertEqual(len(CFG.FARM_DECORS), 27)
        mb = CFG.FARM_DECOR_BY_ID["mini_bubble"]
        self.assertEqual(mb["price"], 40_000)
        self.assertEqual(mb["unlock_lv"], 8)
        m7 = FarmModel({"v": 2, "level": 7, "gold": 100_000, "last_ts": t0}, now=t0)
        ok_mb7, msg_mb7 = m7.buy_decor("mini_bubble", now=t0)
        self.assertFalse(ok_mb7)
        self.assertIn("8", msg_mb7)
        m7.level = 8
        ok_mb8, _ = m7.buy_decor("mini_bubble", now=t0)
        self.assertTrue(ok_mb8)
        with open(os.path.join(ROOT, "assets", "farm3d", "farm3d.bundle.js"), encoding="utf-8") as f:
            self.assertIn("mini_bubble", f.read())

    def test_economy_sim_calibration_targets(self):
        # 第 13 条：30 分钟党满级 >= 6 周（42 天），15 分钟党 >= 4.5 周（31.5 天），狂点党金币和经验效率 <= 1.30x
        r15 = simulate_persona("15m", post_cap_weeks=1)
        r30 = simulate_persona("30m", post_cap_weeks=0)
        rc = simulate_persona("clicker", post_cap_weeks=1)

        self.assertIsNotNone(r15["cap_day"])
        self.assertIsNotNone(r30["cap_day"])
        self.assertGreaterEqual(r30["cap_weeks"], 6.0, f"30m cap_weeks={r30['cap_weeks']} < 6.0")
        self.assertGreaterEqual(r15["cap_weeks"], 4.5, f"15m cap_weeks={r15['cap_weeks']} < 4.5")

        ratio_gold = rc["gold_30d"] / max(1, r15["gold_30d"])
        ratio_xp = rc["xp_30d"] / max(1, r15["xp_30d"])
        self.assertLessEqual(ratio_gold, 1.30, f"clicker/15m gold={ratio_gold:.2f}x > 1.30x")
        self.assertLessEqual(ratio_xp, 1.30, f"clicker/15m xp={ratio_xp:.2f}x > 1.30x")


if __name__ == "__main__":
    unittest.main()
