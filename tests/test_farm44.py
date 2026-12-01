"""4.4 萌宠小农场：多重变异 / 化肥降价 / 偷菜放开 / 个人展览馆 / 游戏内昼夜 / 庄园档位 / 网页端资源一致性。"""
from __future__ import annotations

import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fakeqt"))

from miyu.farm import farm_config as CFG  # noqa: E402
from miyu.farm import farm_scene3d as S3  # noqa: E402
from miyu.farm.farm_model import FarmModel, FarmPlot  # noqa: E402

T0 = 1_795_700_000.0


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class _SeqRng:
    """按顺序吐出给定随机数；choice 取序列里指定下标。"""

    def __init__(self, vals, picks):
        self.vals = list(vals)
        self.picks = list(picks)

    def random(self):
        return self.vals.pop(0) if self.vals else 0.99

    def choice(self, seq):
        i = self.picks.pop(0) if self.picks else 0
        return seq[i % len(seq)]


class MutationModelTests(unittest.TestCase):
    def test_value_multiplier_table(self):
        self.assertEqual(CFG.special_value_mult(True, []), 1)                    # 巨型
        self.assertEqual(CFG.special_value_mult(False, ["rainbow"]), 3)          # 单词条（与旧版变异同价）
        self.assertEqual(CFG.special_value_mult(True, ["gold"]), 4)              # 巨型 + 词条
        self.assertEqual(CFG.special_value_mult(False, ["gold", "frost"]), 5)    # 两个词条
        self.assertEqual(CFG.special_value_mult(True, ["gold", "frost"]), 5)     # 封顶 5 倍巨型
        self.assertEqual(CFG.special_value_mult(True, ["gold", "gold", "x", "frost", "lava"]), 5)
        self.assertEqual(CFG.variant_name(True, ["rainbow"]), "巨型 + 彩虹")
        self.assertEqual(CFG.variant_name(False, []), "普通")
        self.assertEqual(len(CFG.MUTATION_FORMS), 7)
        for f in CFG.MUTATION_FORMS:
            self.assertIn(f, CFG.FORM_NAMES)
            self.assertIn(f, CFG.TRAIT_SHORT)
            self.assertIn(f, CFG.TRAIT_ICONS)

    def _plant_mutation(self, second: bool, giant_body: bool):
        fm = FarmModel(now=T0)
        fm.level = 30
        fm.gold = 99_999
        # 存活 / 巨型 / 变异 / [第二词条] / 巨大化
        vals = [0.0, 0.0, 0.0, 0.0 if second else 0.5, 0.0 if giant_body else 0.9]
        fm.rng = _SeqRng(vals, [5, 3])                      # 第 1 词条 gold，第 2 词条从剩下的 6 个里取下标 3 = frost
        ok, _, _ = fm.plant(0, "pumpkin", "fertile", now=T0)
        self.assertTrue(ok)
        return fm

    def test_plant_roll_second_trait_and_giant_body_then_harvest(self):
        fm = self._plant_mutation(True, True)
        pl = fm.plots[0]
        self.assertEqual(pl.outcome, "mutation")
        self.assertEqual(pl.traits(), ["gold", "frost"])
        self.assertTrue(pl.giant_body)
        # 存档往返
        back = FarmPlot.from_dict(0, pl.to_dict())
        self.assertEqual(back.traits(), ["gold", "frost"])
        self.assertTrue(back.giant_body)
        # 成熟前快照不泄露；成熟后带 vm / vm2 / vg
        snap = fm.public_snapshot("viewer", "主人", now=T0 + 1)
        self.assertNotIn("vm", snap["plots"][0])
        t_m = pl.matured_at() + 200.0
        snap = fm.public_snapshot("viewer", "主人", now=t_m)
        row = snap["plots"][0]
        self.assertEqual((row["vo"], row["vm"], row["vm2"], row["vg"]), ("mutation", "gold", "frost", True))
        state = S3.scene_state(fm, snap, {}, now=t_m, hover=-1, selected=-1, dark=False)
        self.assertEqual(state["plots"][0]["traits"], ["gold", "frost"])
        self.assertEqual(state["plots"][0]["size"], "giant")
        # 收获：5 倍巨型封顶，物品带体型与词条，图鉴同时记下巨型 + 两个词条
        ok, msg, info = fm.harvest(0, now=t_m)
        self.assertTrue(ok)
        cr = CFG.CROP_BY_ID["pumpkin"]
        self.assertEqual(info["item"]["base_value"], cr.unit_price * 10 * CFG.GIANT_VALUE_MULT * 5)
        self.assertEqual(info["item"]["size"], "giant")
        self.assertEqual(info["item"]["traits"], ["gold", "frost"])
        self.assertIn("巨型 + 黄金 + 冰晶", msg)
        self.assertTrue({"giant", "gold", "frost"} <= fm.codex["pumpkin"])

    def test_single_trait_keeps_old_value(self):
        fm = self._plant_mutation(False, False)
        t_m = fm.plots[0].matured_at() + 200.0
        ok, _, info = fm.harvest(0, now=t_m)
        cr = CFG.CROP_BY_ID["pumpkin"]
        self.assertEqual(info["item"]["base_value"], cr.unit_price * 10 * CFG.GIANT_VALUE_MULT * CFG.MUTATION_VALUE_MULT)
        self.assertEqual((info["item"]["size"], info["item"]["traits"]), ("normal", ["gold"]))

    def test_old_saves_load_unchanged(self):
        old = {"v": 2, "level": 10, "gold": 100, "last_ts": T0,
               "special_inv": [{"uid": "a1", "crop": "radish", "form": "rainbow", "base_value": 3000, "ts": T0},
                               {"uid": "a2", "crop": "radish", "form": "giant", "base_value": 1000, "ts": T0},
                               {"uid": "a3", "crop": "radish", "form": "bogus", "base_value": 9, "ts": T0}],
               "plots": [{"i": 0, "c": "radish", "s": "normal", "t": T0, "o": "mutation", "m": "glow"}],
               "codex": {"radish": ["normal", "giant", "rainbow", "twin", "glow"]}, "codex_done": ["radish"]}
        fm = FarmModel(old, now=T0)
        self.assertEqual(len(fm.special_inv), 2)
        a1, a2 = fm.special_inv
        self.assertEqual((a1["size"], a1["traits"], a1["base_value"]), ("normal", ["rainbow"], 3000))
        self.assertEqual((a2["size"], a2["traits"]), ("giant", []))
        self.assertEqual(fm.plots[0].traits(), ["glow"])
        self.assertFalse(fm.plots[0].giant_body)
        self.assertIn("radish", fm.codex_completed)
        self.assertEqual(fm.gallery, [])

    def test_codex_completion_still_uses_original_five(self):
        fm = FarmModel(now=T0)
        for f in ("normal", "giant", "frost", "lava", "gold", "star"):
            fm._record_codex("radish", f)
        self.assertNotIn("radish", fm.codex_completed)
        fm._record_codex("radish", "rainbow")
        fm._record_codex("radish", "twin")
        r = fm._record_codex("radish", "glow")
        self.assertTrue(r["codex_completed"])

    def test_js_trait_table_matches_config(self):
        js = _read("web", "farm3d", "src", "crops.js")
        block = re.search(r"export const TRAITS = \{(.*?)\n\};", js, re.S).group(1)
        keys = re.findall(r"(\w+): \{ name: '([^']+)'", block)
        self.assertEqual([k for k, _ in keys], list(CFG.MUTATION_FORMS))
        for k, name in keys:
            self.assertEqual(CFG.TRAIT_SHORT[k], name)


class FertilizerAndStealRuleTests(unittest.TestCase):
    def test_fertilizer_prices_cheaper(self):
        self.assertEqual(CFG.FERT_NORMAL_MULT, 0.15)
        self.assertEqual(CFG.FERT_SUPER_MULT, 0.40)
        for cr in CFG.ALL_CROPS:
            self.assertEqual(CFG.fertilizer_cost(cr.id, "normal"), max(2, int(round(cr.seed_price * 0.15))))
            self.assertEqual(CFG.fertilizer_cost(cr.id, "super"), max(4, int(round(cr.seed_price * 0.40))))
            self.assertLessEqual(CFG.fertilizer_cost(cr.id, "normal"), max(5, int(round(cr.seed_price * 0.30))))

    def test_steal_rules_kept_floor_protection_rate_limit(self):
        self.assertEqual(CFG.MAX_STOLEN_PER_PLOT, 5)                 # 主人保底 50%
        self.assertEqual((CFG.PROTECT_MIN_SECS, CFG.PROTECT_MAX_SECS), (15.0, 120.0))
        self.assertEqual((CFG.RATE_LIMIT_MAX_STEAL, CFG.RATE_LIMIT_WINDOW_S), (14, 10.0))
        self.assertEqual(CFG.MAX_STEAL_DAILY_TOTAL, 0)
        self.assertEqual(CFG.MAX_STEAL_PER_HOST_DAILY, 0)
        fm = FarmModel(now=T0)
        self.assertEqual(fm.remaining_daily_steal_total(now=T0), CFG.STEAL_UNLIMITED_REMAINING)
        tip = S3.hover_tip(fm, {"plots": [{"i": 0, "st": "mature", "c": "radish", "can": True, "sq": 1, "max_sq": 5}]},
                           0, T0, CFG.STEAL_UNLIMITED_REMAINING, CFG.daily_forecast())
        self.assertIn("主人保底 50%", tip)
        self.assertNotIn("今日剩", tip)


class GalleryTests(unittest.TestCase):
    def test_add_remove_cap_and_roundtrip(self):
        fm = FarmModel(now=T0)
        fm.normal_inv = {"radish": 30, "pumpkin": 1}
        fm.special_inv = [{"uid": "s1", "crop": "pumpkin", "form": "gold", "size": "giant", "traits": ["gold", "star"],
                           "base_value": 5000, "ts": T0}]
        ok, msg = fm.add_exhibit_special("s1", now=T0)
        self.assertTrue(ok and "巨型 + 黄金 + 星月" in msg)
        self.assertEqual(fm.special_inv, [])
        self.assertTrue(fm.add_exhibit_normal("pumpkin", now=T0)[0])
        self.assertNotIn("pumpkin", fm.normal_inv)
        self.assertFalse(fm.add_exhibit_normal("pumpkin", now=T0)[0])        # 仓库没有了
        for _ in range(CFG.GALLERY_SLOTS - 2):
            self.assertTrue(fm.add_exhibit_normal("radish", now=T0)[0])
        self.assertTrue(fm.gallery_full())
        ok, msg = fm.add_exhibit_normal("radish", now=T0)
        self.assertFalse(ok)
        self.assertIn("24", msg)
        self.assertEqual(fm.normal_inv["radish"], 30 - (CFG.GALLERY_SLOTS - 2))
        # 存档往返 + 快照（访客能看到）
        fm2 = FarmModel(fm.to_dict(now=T0), now=T0)
        self.assertEqual(len(fm2.gallery), CFG.GALLERY_SLOTS)
        snap = fm2.public_snapshot("v", "主人", now=T0)
        self.assertEqual(snap["gal"][0], {"c": "pumpkin", "z": "g", "t": ["gold", "star"]})
        # 撤展：原样放回仓库（价值不变）
        ok, _ = fm2.remove_exhibit(fm2.gallery[0]["uid"], now=T0)
        self.assertTrue(ok)
        self.assertEqual(fm2.special_inv[0]["base_value"], 5000)
        self.assertEqual(fm2.special_inv[0]["traits"], ["gold", "star"])
        ok, _ = fm2.remove_exhibit(fm2.gallery[-1]["uid"], now=T0)
        self.assertEqual(fm2.normal_inv["radish"], 30 - (CFG.GALLERY_SLOTS - 2) + 1)
        self.assertFalse(fm2.remove_exhibit("nope", now=T0)[0])

    def test_visit_gallery_state_sanitized(self):
        fm = FarmModel(now=T0)
        snap = {"plots": [], "unlocked": 9, "level": 22, "nick": "小明</b>",
                "gal": [{"c": "pumpkin", "z": "g", "t": ["gold", "evil", "gold", "lava", "star"]}, {"c": "nope"}, "x"] + [{"c": "radish"}] * 40}
        st = S3.scene_state(fm, snap, {}, now=T0, hover=-1, selected=-1, dark=False)
        self.assertEqual(len(st["gallery"]), CFG.GALLERY_SLOTS - 2)
        self.assertEqual(st["gallery"][0], {"crop": "pumpkin", "size": "giant", "traits": ["gold", "lava"]})
        self.assertEqual(st["level"], 22)
        self.assertLessEqual(len(st["galOwner"]), 8)


class DayCycleAndEstateTests(unittest.TestCase):
    def test_game_hour_matches_sky_js(self):
        js = _read("web", "farm3d", "src", "sky.js")
        self.assertIn("export const GAME_SPEED = 60;", js)
        self.assertIn("return (((unixMs / 1000) * GAME_SPEED) / 3600) % 24;", js)
        self.assertEqual(CFG.GAME_DAY_REAL_SECS, 24 * 60)
        for ts in (0.0, 59.0, 1440.0, T0, T0 + 777.7):
            self.assertAlmostEqual(CFG.game_hour(ts), (((ts * 1000 / 1000) * 60) / 3600) % 24, places=6)
        base = T0 - (T0 % CFG.GAME_DAY_REAL_SECS)
        self.assertEqual(CFG.game_phase(base + 6 * 60), "清晨")
        self.assertEqual(CFG.game_phase(base + 12 * 60), "白天")
        self.assertEqual(CFG.game_phase(base + 18 * 60), "黄昏")
        self.assertTrue(CFG.is_game_night(base + 23 * 60))
        self.assertFalse(CFG.is_game_night(base + 12 * 60))

    def test_estate_tiers_match_js(self):
        js = _read("web", "farm3d", "src", "estate.js")
        rows = re.findall(r"\{ lv: (\d+), name: '([^']+)' \}", js)
        self.assertEqual([(int(a), b) for a, b in rows], list(CFG.ESTATE_TIERS))
        self.assertEqual(CFG.estate_tier(1), 0)
        self.assertEqual(CFG.estate_tier(24), 3)
        self.assertEqual(CFG.estate_tier_name(40), "梦幻庄园")


class WebAssetTests(unittest.TestCase):
    def test_new_modules_offline_and_wired(self):
        for f in ("look-painterly.js", "sky.js", "estate.js", "island.js", "ambient.js", "gallery.js", "world.js", "embed.js"):
            self.assertNotRegex(_read("web", "farm3d", "src", f), r"https?://", f)
        embed = _read("web", "farm3d", "src", "embed.js")
        self.assertIn("style: 'stylized'", embed)
        self.assertIn("maxDpr: 1.5", embed)
        world = _read("web", "farm3d", "src", "world.js")
        for needle in ("buildIsland(", "buildEstate(", "createSky(", "createAmbient(", "gameHour(Date.now())"):
            self.assertIn(needle, world)
        html = _read("assets", "farm3d", "index.html")
        self.assertIn('id="galBtn"', html)
        self.assertIn('id="labels"', html)


if __name__ == "__main__":
    unittest.main()
