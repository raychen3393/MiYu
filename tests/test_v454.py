"""4.5.4 专项测试：神秘种子进仓库/原价卖/进馆/成熟揭晓/9连保底 + 农场展台(3个) + 最远视角 + 8种神秘专属植物与神秘图鉴。"""
from __future__ import annotations

import datetime as dt
import json
import os
import random
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fakeqt"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from miyu import changelog, version  # noqa: E402
from miyu.farm import farm_config as CFG  # noqa: E402
from miyu.farm import farm_dialogs as FD  # noqa: E402
from miyu.farm import farm_scene3d as S3  # noqa: E402
from miyu.farm.farm_model import FarmModel  # noqa: E402


def _ts(year: int, month: int, day: int, hour: int = 12) -> float:
    return dt.datetime(year, month, day, hour, 0).timestamp()


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class _SeqRng:
    def __init__(self, vals):
        self._it = iter(vals)

    def random(self) -> float:
        return next(self._it, 0.5)

    def choice(self, seq):
        return seq[0]


def _find_market_day(crop_id: str, want_up: bool = True) -> tuple[str, float]:
    base = dt.date(2026, 12, 1)
    for off in range(180):
        day = (base + dt.timedelta(days=off)).isoformat()
        mkt = CFG.daily_forecast(day)["market"].get(crop_id, 1.0)
        if want_up and mkt > 1.0:
            return day, mkt
        if (not want_up) and mkt < 1.0:
            return day, mkt
    return "2026-12-04", 1.0


class MysteryWarehouseAndGalleryTests(unittest.TestCase):
    def test_mystery_normal_harvest_to_ms_inv_original_price_and_scaled_xp(self):
        # 找一个 galaxy_fruit 涨价的日期，确认神秘普通收获进 ~ms 仓库、卖价 = 原作物正常价 × 行情、经验 = 当前等级 ×1.3
        day, mkt = _find_market_day("galaxy_fruit", want_up=True)
        self.assertGreater(mkt, 1.0)
        d_obj = dt.date.fromisoformat(day)
        t0 = _ts(d_obj.year, d_obj.month, d_obj.day, 10)

        lv = 6
        stats = CFG.mystery_scaled_stats("galaxy_fruit", lv)
        cr = CFG.CROP_BY_ID["galaxy_fruit"]
        self.assertNotEqual(stats["xp"], cr.xp)

        m = FarmModel({"v": 2, "level": lv, "gold": 50_000, "last_ts": t0}, now=t0)
        m.achievements = {a[0]: "2026-12-01" for a in CFG.FARM_ACHIEVEMENTS}
        m.rng = _SeqRng([0.5])  # 存活且普通收获
        m.mystery_bag.append({
            "uid": "u_ms1", "crop": "galaxy_fruit", "rarity": "mythic", "pity": True,
            "seed_price": stats["seed_price"], "unit_price": stats["unit_price"], "xp": stats["xp"],
            "buy_lv": lv, "day": day,
        })
        ok_p, msg_p, _ = m.plant_mystery_seed(0, "normal", now=t0)
        self.assertTrue(ok_p, msg_p)

        gold0, xp0 = m.gold, m.total_xp
        ok_h, _msg_h, info = m.harvest(0, now=t0 + 10_000)
        self.assertTrue(ok_h)
        # 1) 不直接给金币，放进单独编号 galaxy_fruit~ms
        self.assertEqual(m.gold, gold0)
        self.assertEqual(info["gold"], 0)
        self.assertNotIn("galaxy_fruit", m.normal_inv)
        self.assertEqual(m.normal_inv.get("galaxy_fruit~ms"), CFG.NORMAL_HARVEST_QTY)
        self.assertEqual(m.warehouse_count(), CFG.NORMAL_HARVEST_QTY)
        # 2) 经验按当前等级公式 ×1.3，不是原作物经验
        self.assertEqual(info["xp"], stats["xp"])
        self.assertEqual(m.total_xp - xp0, stats["xp"])
        # 3) 存档往返保留 ~ms 物品
        m2 = FarmModel(m.to_dict(now=t0 + 10_000), now=t0 + 10_010)
        self.assertEqual(m2.normal_inv.get("galaxy_fruit~ms"), CFG.NORMAL_HARVEST_QTY)
        # 4) 卖价 = 原作物正常价格 × 当日行情
        expected_sell = int(round(cr.unit_price * CFG.NORMAL_HARVEST_QTY * mkt))
        sold = m2.sell_normal("galaxy_fruit~ms", day=day, now=t0 + 10_020)
        self.assertEqual(sold, expected_sell)
        self.assertNotIn("galaxy_fruit~ms", m2.normal_inv)

        # 5) 一键卖出包含 ~ms 物品
        m.normal_inv["radish"] = 2
        res_all = m.sell_all(day=day, include_special=False)
        self.assertEqual(res_all["normal_cnt"], CFG.NORMAL_HARVEST_QTY + 2)
        self.assertEqual(m.normal_inv, {})

    def test_mystery_giant_and_mutation_original_price_formula(self):
        day, mkt = _find_market_day("galaxy_fruit", want_up=True)
        d_obj = dt.date.fromisoformat(day)
        t0 = _ts(d_obj.year, d_obj.month, d_obj.day, 10)
        cr = CFG.CROP_BY_ID["galaxy_fruit"]
        stats = CFG.mystery_scaled_stats("galaxy_fruit", 6)

        # 1) 巨型神秘作物（金壤）
        m = FarmModel({"v": 2, "level": 20, "gold": 100_000, "last_ts": t0}, now=t0)
        m.rng = _SeqRng([0.05, 0.01, 0.9])  # 存活 -> 巨型 -> 不变异
        m.mystery_bag.append({
            "uid": "u_g", "crop": "galaxy_fruit", "rarity": "mythic", "pity": False,
            "seed_price": stats["seed_price"], "unit_price": stats["unit_price"], "xp": stats["xp"],
            "buy_lv": 6, "day": day,
        })
        ok_p, msg_p, _ = m.plant_mystery_seed(0, "gold", now=t0)
        self.assertTrue(ok_p, msg_p)
        ok_h, _, info = m.harvest(0, now=t0 + 10_000)
        self.assertTrue(ok_h)
        exp_giant_base = int(round(cr.unit_price * CFG.NORMAL_HARVEST_QTY * CFG.giant_mult("gold")))
        self.assertEqual(info["item"]["base_value"], exp_giant_base)
        self.assertTrue(info["item"].get("mystery"))
        self.assertEqual(info["xp"], int(round(stats["xp"] * 2.0)))
        sold_g = m.sell_special(info["item"]["uid"], day=day, now=t0 + 10_010)
        self.assertEqual(sold_g, int(round(exp_giant_base * m.price_multiplier("galaxy_fruit", day))))

        # 2) 变异神秘作物（沃土）
        m2 = FarmModel({"v": 2, "level": 20, "gold": 100_000, "last_ts": t0}, now=t0)
        m2.rng = _SeqRng([0.05, 0.01, 0.01, 0.9, 0.9])  # 存活 -> 巨型 -> 单词条非巨大化变异
        m2.mystery_bag.append({
            "uid": "u_m", "crop": "galaxy_fruit", "rarity": "mythic", "pity": False,
            "seed_price": stats["seed_price"], "unit_price": stats["unit_price"], "xp": stats["xp"],
            "buy_lv": 6, "day": day,
        })
        m2.plant_mystery_seed(0, "fertile", now=t0)
        ok_h2, _, info2 = m2.harvest(0, now=t0 + 10_000)
        self.assertTrue(ok_h2)
        mult = CFG.special_value_mult(info2["item"]["size"] == "giant", info2["item"]["traits"])
        exp_mut_base = int(round(cr.unit_price * CFG.NORMAL_HARVEST_QTY * CFG.giant_mult("fertile") * mult))
        self.assertEqual(info2["item"]["base_value"], exp_mut_base)
        self.assertTrue(info2["item"].get("mystery"))

    def test_mystery_normal_and_special_gallery_roundtrip_and_full_cap(self):
        t0 = _ts(2026, 12, 4, 10)
        m = FarmModel({"v": 2, "level": 10, "gold": 50_000, "last_ts": t0}, now=t0)
        m.normal_inv["moon_rabbit~ms"] = 2

        # 1) 普通收成的神秘物品可放进展览馆，仓库减少 1 份，且带 mystery=True
        ok, _ = m.add_exhibit_normal("moon_rabbit~ms", now=t0)
        self.assertTrue(ok)
        self.assertEqual(m.normal_inv.get("moon_rabbit~ms"), 1)
        self.assertEqual(len(m.gallery), 1)
        ex = m.gallery[0]
        self.assertEqual(ex["crop"], "moon_rabbit")
        self.assertTrue(ex.get("mystery"))
        # 好友快照与 3D 展览馆状态均携带神秘标记
        snap = m.public_snapshot("friend1", "主人", now=t0)
        self.assertTrue(snap["gal"][0].get("ms"))
        g_st = S3.gallery_state(m, snap)
        self.assertTrue(g_st[0].get("mystery"))
        # 存档往返保留普通神秘展品的 mystery 标记
        m_re = FarmModel(m.to_dict(now=t0), now=t0 + 5)
        self.assertTrue(m_re.gallery[0].get("mystery"))

        # 2) 从展览馆取下后回到仓库 moon_rabbit~ms，按原作物正常价格卖
        ok_r, _ = m_re.remove_exhibit(ex["uid"], now=t0 + 10)
        self.assertTrue(ok_r)
        self.assertEqual(m_re.normal_inv.get("moon_rabbit~ms"), 2)
        cr = CFG.CROP_BY_ID["moon_rabbit"]
        sold = m_re.sell_normal("moon_rabbit~ms", 1, day="2026-12-04", now=t0 + 20)
        self.assertEqual(sold, int(round(cr.unit_price * m_re.price_multiplier("moon_rabbit", "2026-12-04"))))

        # 3) 摆满 24 个展位后不能再放
        m.normal_inv["radish"] = 30
        while not m.gallery_full():
            self.assertTrue(m.add_exhibit_normal("radish", now=t0)[0])
        self.assertEqual(len(m.gallery), CFG.GALLERY_SLOTS)
        ok_full, msg_full = m.add_exhibit_normal("moon_rabbit~ms", now=t0)
        self.assertFalse(ok_full)
        self.assertIn("24", msg_full)


class MysteryHideRevealAndPityTests(unittest.TestCase):
    def test_hidden_before_maturity_save_roundtrip_and_reveal_on_maturity(self):
        t0 = _ts(2026, 12, 4, 10)
        m = FarmModel({"v": 2, "level": 6, "gold": 50_000, "last_ts": t0}, now=t0)
        m.rng = _SeqRng([0.5])  # 存活普通
        ok_b, msg_b, seed = m.buy_mystery_seed("hide_user", now=t0)
        self.assertTrue(ok_b)
        real_cid = seed["crop"]
        real_crop = CFG.CROP_BY_ID[real_cid]
        # 购买文案绝不泄露真实作物名字和稀有度
        self.assertNotIn(real_crop.name, msg_b)
        self.assertNotIn(real_cid, msg_b)

        ok_p, msg_p, _ = m.plant_mystery_seed(0, "normal", now=t0)
        self.assertTrue(ok_p)
        self.assertNotIn(real_crop.name, msg_p)
        self.assertNotIn(real_cid, msg_p)

        t_mid = t0 + 60.0
        self.assertTrue(m.plots[0].is_mystery_hidden(t_mid))

        # 1) 自己的 3D 状态与悬停提示不含真实作物编号和名字
        st_own = S3.scene_state(m, None, {"species": "cat", "name": "橘子", "level": 5},
                                now=t_mid, hover=0, selected=0, dark=False)
        self.assertEqual(st_own["plots"][0]["crop"], "mystery")
        self.assertNotIn(real_crop.name, st_own["tip"])
        self.assertIn("神秘植株", st_own["tip"])
        self.assertNotIn(real_cid, json.dumps(st_own, ensure_ascii=False))

        # 2) 给好友的快照与好友悬停提示不含真实作物编号和名字，用占位编号 "mystery"
        snap = m.public_snapshot("friendA", "主人", now=t_mid)
        p0_snap = next(p for p in snap["plots"] if p["i"] == 0)
        self.assertEqual(p0_snap["c"], "mystery")
        self.assertNotIn(real_cid, json.dumps(snap, ensure_ascii=False))
        st_vis = S3.scene_state(m, snap, {"species": "cat", "name": "橘子", "level": 5},
                                now=t_mid, hover=0, selected=-1, dark=False)
        self.assertEqual(st_vis["plots"][0]["crop"], "mystery")
        self.assertIn("神秘植株", st_vis["tip"])
        self.assertNotIn(real_crop.name, st_vis["tip"])

        # 3) 好友帮浇回执同样不泄露真实作物
        w_resp = m.handle_water_request("friendA", "好友A", 0, now=t_mid)
        self.assertTrue(w_resp["ok"])
        self.assertEqual(w_resp["crop"], "mystery")
        self.assertNotIn(real_crop.name, w_resp["msg"])

        # 4) 存档读回后未成熟神秘地块仍隐藏，开出的结果不变
        m2 = FarmModel(m.to_dict(now=t_mid), now=t_mid + 5)
        self.assertTrue(m2.plots[0].is_mystery_hidden(t_mid + 5))
        self.assertEqual(m2.plots[0].crop_id, real_cid)
        self.assertFalse(m2.plots[0].mystery_revealed)

        # 5) 成熟那一刻揭晓：画面与快照显示真实作物，collect_unrevealed_mystery_plots 仅触发一次揭晓
        t_mat = m2.plots[0].matured_at() + 2.0
        self.assertFalse(m2.plots[0].is_mystery_hidden(t_mat))
        st_mat = S3.scene_state(m2, None, {"species": "cat", "name": "橘子", "level": 5},
                                now=t_mat, hover=0, selected=0, dark=False)
        self.assertEqual(st_mat["plots"][0]["crop"], real_cid)
        self.assertIn(real_crop.name, st_mat["tip"])

        snap_mat = m2.public_snapshot("friendA", "主人", now=t_mat)
        self.assertEqual(next(p for p in snap_mat["plots"] if p["i"] == 0)["c"], real_cid)

        revs1 = m2.collect_unrevealed_mystery_plots(now=t_mat)
        self.assertEqual(len(revs1), 1)
        self.assertEqual(revs1[0]["crop"], real_cid)
        self.assertEqual(revs1[0]["rarity"], real_crop.rarity)
        self.assertTrue(m2.plots[0].mystery_revealed)
        # 第二次不再重复揭晓（存档往返也不再重复）
        self.assertEqual(m2.collect_unrevealed_mystery_plots(now=t_mat + 5), [])
        m3 = FarmModel(m2.to_dict(now=t_mat + 5), now=t_mat + 10)
        self.assertEqual(m3.collect_unrevealed_mystery_plots(now=t_mat + 10), [])

    def test_pity_9_non_mythic_10th_guaranteed_natural_reset_and_save_roundtrip(self):
        self.assertEqual(CFG.MYSTERY_SEED_DAILY_LIMIT, 2)
        self.assertEqual(CFG.MYSTERY_SEED_PITY_LIMIT, 9)

        # 1) 连续 9 颗非神话后第 10 颗必出神话
        t0 = _ts(2026, 12, 3, 9)
        m = FarmModel({"v": 2, "level": 8, "gold": 500_000, "ms_total": 1, "ms_pity": 0, "last_ts": t0}, now=t0)
        day_off = 0
        non_mythic_streak = 0
        while non_mythic_streak < 9:
            cur_ts = t0 + day_off * 86400
            day_str = dt.date.fromtimestamp(cur_ts).isoformat()
            # 找不会自然中神话的 player_id 推进连续 9 颗非神话
            pid = "nm_0"
            for k in range(100):
                cand = f"nm_{day_off}_{k}"
                _, r_chk, _ = CFG.draw_mystery_crop(cand, day_str, 1, player_level=8, total_bought=m.mystery_total_bought, pity_count=m.mystery_pity)
                if r_chk != "mythic":
                    pid = cand
                    break
            ok, _, s = m.buy_mystery_seed(pid, now=cur_ts)
            self.assertTrue(ok)
            self.assertNotEqual(s["rarity"], "mythic")
            non_mythic_streak += 1
            self.assertEqual(m.mystery_pity, non_mythic_streak)
            day_off += 1

        # 存盘读回后保底计数仍为 9
        m_re = FarmModel(m.to_dict(now=t0 + day_off * 86400), now=t0 + day_off * 86400 + 10)
        self.assertEqual(m_re.mystery_pity, 9)

        # 第 10 颗必出神话并清零计数
        ok10, _, s10 = m_re.buy_mystery_seed("any_player", now=t0 + day_off * 86400 + 20)
        self.assertTrue(ok10)
        self.assertEqual(s10["rarity"], "mythic")
        self.assertTrue(s10["pity"])
        self.assertEqual(m_re.mystery_pity, 0)

        # 2) 中途自然出神话后计数清零
        t_nat = t0 + (day_off + 2) * 86400
        day_nat = dt.date.fromtimestamp(t_nat).isoformat()
        m_re.mystery_pity = 4
        nat_pid = None
        for k in range(500):
            cand = f"nat_{k}"
            _, r_chk, p_chk = CFG.draw_mystery_crop(cand, day_nat, 1, player_level=8, total_bought=20, pity_count=4)
            if r_chk == "mythic" and not p_chk:
                nat_pid = cand
                break
        self.assertIsNotNone(nat_pid)
        ok_n, _, sn = m_re.buy_mystery_seed(nat_pid, now=t_nat)
        self.assertTrue(ok_n)
        self.assertEqual(sn["rarity"], "mythic")
        self.assertFalse(sn["pity"])
        self.assertEqual(m_re.mystery_pity, 0)


class FarmShowcaseTests(unittest.TestCase):
    def test_showcase_max_3_auto_remove_snapshot_and_legacy_save(self):
        t0 = _ts(2026, 12, 4, 12)
        # 1) 旧存档没有 showcase 字段时为空
        legacy = {"v": 2, "level": 10, "gold": 10_000, "last_ts": t0}
        m = FarmModel(legacy, now=t0)
        self.assertEqual(m.farm_showcase, [])
        self.assertEqual(m.showcase_exhibits(), [])

        # 放 4 件展品进展览馆
        m.normal_inv["radish"] = 2
        m.normal_inv["moon_rabbit~ms"] = 2
        for k in ("radish", "radish", "moon_rabbit~ms", "moon_rabbit~ms"):
            self.assertTrue(m.add_exhibit_normal(k, now=t0)[0])
        uids = [e["uid"] for e in m.gallery]
        self.assertEqual(len(uids), 4)

        # 2) 最多摆 3 个，第 4 个被拒绝
        self.assertTrue(m.add_to_showcase(uids[0])[0])
        self.assertTrue(m.add_to_showcase(uids[1])[0])
        self.assertTrue(m.add_to_showcase(uids[2])[0])
        ok4, msg4 = m.add_to_showcase(uids[3])
        self.assertFalse(ok4)
        self.assertIn("3", msg4)
        self.assertEqual(len(m.farm_showcase), 3)

        # 3) 存档往返一致
        m2 = FarmModel(m.to_dict(now=t0), now=t0 + 10)
        self.assertEqual(m2.farm_showcase, uids[:3])
        self.assertEqual(len(m2.showcase_exhibits()), 3)

        # 4) 快照里 showcase 最多 3 项，包含作物编号、形态、是否神秘
        snap = m2.public_snapshot("vis1", "主人", now=t0 + 10)
        self.assertIn("showcase", snap)
        self.assertEqual(len(snap["showcase"]), 3)
        self.assertEqual(snap["showcase"][2]["c"], "moon_rabbit")
        self.assertTrue(snap["showcase"][2].get("ms"))

        # 5) 展品从展览馆取下后，农场展台自动撤下
        ok_rm, _ = m2.remove_exhibit(uids[1], now=t0 + 20)
        self.assertTrue(ok_rm)
        self.assertNotIn(uids[1], m2.farm_showcase)
        self.assertEqual(len(m2.farm_showcase), 2)
        # 撤下后空出 1 位，可以摆第 4 件
        self.assertTrue(m2.add_to_showcase(uids[3])[0])
        self.assertEqual(len(m2.farm_showcase), 3)

        # 6) 桥接白名单接受 showcase_click 0..2，拒绝越界
        self.assertEqual(S3.parse_bridge_message(S3.BRIDGE_PREFIX + '{"t":"showcase_click","i":0}'), {"t": "showcase_click", "i": 0})
        self.assertEqual(S3.parse_bridge_message(S3.BRIDGE_PREFIX + '{"t":"showcase_click","i":2}'), {"t": "showcase_click", "i": 2})
        self.assertIsNone(S3.parse_bridge_message(S3.BRIDGE_PREFIX + '{"t":"showcase_click","i":3}'))
        self.assertIsNone(S3.parse_bridge_message(S3.BRIDGE_PREFIX + '{"t":"showcase_click","i":-1}'))


class MysteryExclusivePlantsAndVisualAssetsTests(unittest.TestCase):
    def test_exclusive_plants_isolated_from_shop_base_weekly_coop_and_golden(self):
        self.assertEqual(len(CFG.MYSTERY_CROPS), 8)
        base_ids = {c.id for c in CFG.BASE_CROPS}
        perm_ids = {c.id for c in CFG.PERMANENT_CROPS}
        avail_ids = set(CFG.available_crop_ids("2026-12-25"))
        coop_pool = set(CFG.COOP_ORDER_T1_IDS) | set(CFG.COOP_ORDER_T2_IDS) | set(CFG.COOP_ORDER_T3_IDS)

        m = FarmModel({"v": 2, "level": 40, "gold": 1_000_000, "last_ts": _ts(2026, 12, 4)}, now=_ts(2026, 12, 4))
        for cr in CFG.MYSTERY_CROPS:
            self.assertIn(cr.id, CFG.CROP_BY_ID)
            self.assertNotIn(cr.id, base_ids)
            self.assertNotIn(cr.id, perm_ids)
            self.assertNotIn(cr.id, CFG.WEEKLY_CROP_POOL_IDS)
            self.assertNotIn(cr.id, coop_pool)
            self.assertNotIn(cr.id, avail_ids)
            self.assertEqual(cr.pool, "mystery")
            self.assertEqual(cr.tier, "standard")
            ok_p, _, _, _ = m.can_plant(0, cr.id, "starlight", day="2026-12-04")
            self.assertFalse(ok_p, f"exclusive plant {cr.id} must not be plantable from shop")

        # 2026-2028 黄金基线严格不变
        with open(os.path.join(ROOT, "tests", "fixtures", "weekly_baseline_445.json"), encoding="utf-8") as f:
            golden = json.load(f)
        for wk, exp in golden.items():
            self.assertEqual(list(CFG.weekly_crop_ids(exp["day"])), exp["weekly_crops"], wk)
            self.assertEqual(CFG.weekly_coop_order(wk)["items"], exp["coop_items"], wk)

    def test_100k_exclusive_30_percent_per_tier_and_unowned_priority(self):
        N = 100_000
        tier_tot = {"rare": 0, "epic": 0, "legendary": 0, "mythic": 0}
        tier_excl = {"rare": 0, "epic": 0, "legendary": 0, "mythic": 0}
        for i in range(N):
            cid, rar, _ = CFG.draw_mystery_crop(
                f"p{i % 131}", f"2026-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}", i,
                player_level=15, total_bought=5, pity_count=0,
            )
            tier_tot[rar] += 1
            if cid in CFG.MYSTERY_CROP_IDS:
                tier_excl[rar] += 1
        for rar in ("rare", "epic", "legendary", "mythic"):
            ratio = tier_excl[rar] / max(1, tier_tot[rar])
            self.assertAlmostEqual(ratio, 0.30, delta=0.02, msg=f"{rar} exclusive ratio={ratio:.4f}")

        # 未开出过的专属植物优先：拥有其中 1 种神话专属时，抽中专属必然给出未拥有的另 1 种
        owned = {"firework_cactus"}
        seen_excl = set()
        for k in range(200):
            cid, rar, _ = CFG.draw_mystery_crop(
                f"prio_{k}", "2026-12-04", 1, player_level=10, total_bought=0, pity_count=0,
                owned_mystery_crops=owned,
            )
            self.assertEqual(rar, "mythic")
            if cid in CFG.MYSTERY_CROP_IDS:
                seen_excl.add(cid)
        self.assertEqual(seen_excl, {"moon_rabbit"})

    def test_mystery_codex_completion_reward_once_and_no_large_gold(self):
        t0 = _ts(2026, 12, 4, 12)
        m = FarmModel({"v": 2, "level": 10, "gold": 5_000, "last_ts": t0}, now=t0)
        gold0 = m.gold
        # 逐个收集前 7 种，不应提前发放集齐奖励
        for cr in CFG.MYSTERY_CROPS[:7]:
            r = m._record_codex(cr.id, "normal", now=t0)
            self.assertFalse(r["mystery_codex_completed"])
            self.assertFalse(m.mystery_codex_rewarded)
            self.assertFalse(m.has_golden_showcase())
        # 收集第 8 种，发放一次专属称号 + 金色玻璃罩，且不给大额金币
        r8 = m._record_codex(CFG.MYSTERY_CROPS[7].id, "normal", now=t0)
        self.assertTrue(r8["mystery_codex_completed"])
        self.assertTrue(m.mystery_codex_rewarded)
        self.assertTrue(m.has_golden_showcase())
        self.assertEqual(m.mystery_title(), CFG.MYSTERY_CODEX_TITLE)
        self.assertEqual(m.active_season_title(t0), CFG.MYSTERY_CODEX_TITLE)
        self.assertEqual(m.gold, gold0)
        # 再次记录或存盘读回，绝不重复发放
        r_again = m._record_codex(CFG.MYSTERY_CROPS[7].id, "giant", now=t0 + 10)
        self.assertFalse(r_again["mystery_codex_completed"])
        m2 = FarmModel(m.to_dict(now=t0 + 10), now=t0 + 20)
        self.assertTrue(m2.mystery_codex_rewarded)
        self.assertTrue(m2.has_golden_showcase())
        self.assertFalse(m2._record_codex(CFG.MYSTERY_CROPS[0].id, "normal", now=t0 + 20)["mystery_codex_completed"])

    def test_camera_default_unchanged_far_updated_assets_and_shaders(self):
        embed = _read("web", "farm3d", "src", "embed.js")
        # 1) 默认 52° 视角参数严格不变
        self.assertIn("target: new THREE.Vector3(0, 0.35, 0.6), elev: 52, az: CAM_AZIMUTH * 0.8, r: 3.7", embed)
        self.assertIn("target: new THREE.Vector3(0, 0.35, 0.52), elev: 52, az: CAM_AZIMUTH * 0.8, r: 4.45", embed)
        # 2) 最远视角参数已按实机验收调优
        self.assertIn("far: 1.72, farTarget: new THREE.Vector3(0, 0.35, -0.25)", embed)
        self.assertIn("far: 1.88, farTarget: new THREE.Vector3(0, 0.35, -0.18)", embed)

        # 3) 8 种专属植物在 mystery-crops.js 中均有构建器、3 阶段逻辑与巨型形态，且无真光源
        ms_js = _read("web", "farm3d", "src", "mystery-crops.js")
        rv_js = _read("web", "farm3d", "src", "reveal-fx.js")
        w_js = _read("web", "farm3d", "src", "world.js")
        for cr in CFG.MYSTERY_CROPS:
            self.assertIn(f"id: '{cr.id}'", ms_js)
        self.assertIn("stage === 1", ms_js)
        self.assertIn("stage === 2", ms_js)
        self.assertIn("stage >= 3", ms_js)
        self.assertIn("ctx.giant", ms_js)
        for src in (ms_js, rv_js):
            self.assertNotIn("PointLight", src)
            self.assertNotIn("SpotLight", src)
        # 所有 GLSL shader pow() 底数安全 clamp >= 0
        self.assertIn("pow(clamp(1.0 - vUv.y, 0.0, 1.0)", rv_js)
        self.assertIn("pow(clamp(1.0 - ndv, 0.0, 1.0)", ms_js)
        self.assertIn("pow(clamp(dot(", ms_js)
        # 农场展台零真光源
        self.assertNotIn("PointLight", w_js)
        self.assertNotIn("SpotLight", w_js)

        # 4) 9 张 3D 渲染缩略图（8 种专属 + 神秘植株）与已打包的 farm3d.bundle.js 存在且同步
        for tid in [c.id for c in CFG.MYSTERY_CROPS] + ["mystery"]:
            tp = os.path.join(ROOT, "assets", "farm3d", "thumbs", f"{tid}.png")
            self.assertTrue(os.path.isfile(tp) and os.path.getsize(tp) > 500, f"missing 3D thumb: {tp}")
        bundle = _read("assets", "farm3d", "farm3d.bundle.js")
        for key in ("marshmallow_shroom", "moon_rabbit", "firework_cactus", "showcase_click", "revealToast"):
            self.assertIn(key, bundle)

    def test_ui_dialogs_smoke_and_version_454(self):
        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        t0 = _ts(2026, 12, 4, 12)
        m = FarmModel({"v": 2, "level": 12, "gold": 50_000, "last_ts": t0}, now=t0)
        m.normal_inv["galaxy_fruit~ms"] = 5
        m.normal_inv["moon_rabbit~ms"] = 2
        m._record_codex("moon_rabbit", "normal", now=t0)
        m.add_exhibit_normal("moon_rabbit~ms", now=t0)
        m.add_to_showcase(m.gallery[0]["uid"])

        wh = FD.WarehouseDialog(None, m, lambda _g: None)
        self.assertIsNotNone(wh)
        gal = FD.GalleryDialog(None, m)
        self.assertIsNotNone(gal)
        cx = FD.CodexDialog(None, m)
        cx._switch("mystery")
        self.assertIn("1/8", cx.title_lab.text())
        det = FD.ExhibitDetailDialog(None, m.gallery[0], owner="我", is_own=True, model=m)
        self.assertIsNotNone(det)
        mr = FD.MythicRevealDialog(None, "moon_rabbit", "月兔果", "🌙")
        self.assertIsNotNone(mr)

        # 三处版本号与更新日志核对（支持后续小版本顺延）
        self.assertGreaterEqual(tuple(int(x) for x in version.VERSION.split(".")), (4, 5, 4))
        self.assertEqual(changelog.CHANGELOG[0][0], version.VERSION)
        entry_454 = next((items for ver, _date, items in changelog.CHANGELOG if ver == "4.5.4"), None)
        self.assertIsNotNone(entry_454)
        self.assertIn(
            "修复神秘种子收获后仓库里看不到的问题；神秘作物按原价出售，可以放进展览馆；神秘种子改为成熟时才揭晓；"
            "神话保底缩短到约 5 天一次；新增 8 种精心设计的神秘专属植物和神秘图鉴；农场上新增 3 个展台；拉到最远时能看到整个浮岛",
            entry_454,
        )
        self.assertEqual(CFG.P2P_PROTOCOL_VERSION, 1)


if __name__ == "__main__":
    unittest.main()
