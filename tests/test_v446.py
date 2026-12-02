"""4.4.6：21 件农田可见装饰 / 按件独立摆出与收起 / 旧存档自动保留 / 旧好友快照与未知编号安全忽略 / 2D&3D 一致与零真光源。"""
from __future__ import annotations

import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fakeqt"))

from miyu import changelog, version  # noqa: E402
from miyu.farm import farm_config as CFG  # noqa: E402
from miyu.farm import farm_render_scene as R2  # noqa: E402
from miyu.farm import farm_scene3d as S3  # noqa: E402
from miyu.farm.farm_model import FarmModel  # noqa: E402

T0 = 1_780_000_000.0

NEW_13_IDS = (
    "pinwheel_bed", "bunting", "beehive", "sakura_tea", "mushroom_lamps",
    "camp_tent", "firefly_jars", "lucky_cat", "onsen_pool", "hot_balloon",
    "carousel", "sky_lanterns", "ferris_wheel",
)
OLD_8_IDS = (
    "fence_wood", "path_stone", "scarecrow", "cottage",
    "waterwheel", "fountain", "gold_mill", "star_house",
)


def _js(name: str) -> str:
    with open(os.path.join(ROOT, "web", "farm3d", "src", name), encoding="utf-8") as f:
        return f.read()


class FarmDecor446Tests(unittest.TestCase):
    def test_version_and_21_decor_catalog(self):
        self.assertEqual(version.VERSION, "4.4.6")
        self.assertEqual(changelog.CHANGELOG[0][0], "4.4.6")
        self.assertEqual(len(CFG.FARM_DECORS), 21)
        ids = [d["id"] for d in CFG.FARM_DECORS]
        self.assertEqual(len(ids), len(set(ids)))
        for did in OLD_8_IDS + NEW_13_IDS:
            self.assertIn(did, CFG.FARM_DECOR_BY_ID)
            self.assertGreater(CFG.FARM_DECOR_BY_ID[did]["price"], 0)
        # 按价位升序排列
        prices = [d["price"] for d in CFG.FARM_DECORS]
        self.assertEqual(prices, sorted(prices))

    def test_per_item_toggle_never_replaces_other_decors(self):
        m = FarmModel(now=T0)
        m.gold = 10_000_000
        # 原本同属 house 槽位的 4 件 + 原 prop 2 件 + 全部 13 件新装饰，全部买下同时摆出
        for d in CFG.FARM_DECORS:
            ok, _msg = m.buy_decor(d["id"], now=T0)
            self.assertTrue(ok, f"buy_decor failed for {d['id']}")
        self.assertEqual(len(m.decor_owned), 21)
        self.assertEqual(len(m.decor_active), 21)
        for did in ("cottage", "fountain", "gold_mill", "star_house", "scarecrow", "waterwheel", "ferris_wheel", "hot_balloon"):
            self.assertTrue(m.is_decor_active(did))

        # 单独收起一件，其余 20 件纹丝不动
        ok, msg = m.toggle_decor("ferris_wheel")
        self.assertTrue(ok)
        self.assertIn("收起", msg)
        self.assertFalse(m.is_decor_active("ferris_wheel"))
        self.assertEqual(len(m.decor_active), 20)
        self.assertTrue(m.is_decor_active("gold_mill"))
        self.assertTrue(m.is_decor_active("star_house"))

        # 再单独摆出
        ok, msg = m.toggle_decor("ferris_wheel")
        self.assertTrue(ok)
        self.assertIn("摆出", msg)
        self.assertTrue(m.is_decor_active("ferris_wheel"))
        self.assertEqual(len(m.decor_active), 21)

        # 未拥有装饰不能切换
        m2 = FarmModel(now=T0)
        ok, _ = m2.toggle_decor("ferris_wheel")
        self.assertFalse(ok)

        # 场景状态带出全部 21 件
        st = S3.scene_state(m, None, {"species": "cat", "name": "橘子", "level": 10},
                            now=T0, hover=-1, selected=-1, dark=False)
        self.assertEqual(len(st["decors"]), 21)
        self.assertEqual(set(st["decors"]), set(OLD_8_IDS + NEW_13_IDS))

    def test_old_save_preserves_owned_and_equipped_decors(self):
        # 模拟 4.4.5 旧存档：只有 decor_owned 和 decor_eq，没有 decor_active，还夹杂一个旧/损坏未知编号
        legacy_save = {
            "v": 2,
            "level": 18,
            "gold": 50_000,
            "decor_owned": ["fence_wood", "cottage", "gold_mill", "scarecrow", "unknown_old_item"],
            "decor_eq": {"fence": "fence_wood", "house": "gold_mill", "prop": "scarecrow", "weird": "ghost_decor"},
            "last_ts": T0,
        }
        m = FarmModel(legacy_save, now=T0)
        # 合法已购全部保留，未知编号安全忽略
        self.assertEqual(m.decor_owned, {"fence_wood", "cottage", "gold_mill", "scarecrow"})
        # 旧存档中已摆放的 3 件自动迁入 decor_active；已购未摆放的 cottage 保持收起不强行摆出
        self.assertEqual(m.decor_active, {"fence_wood", "gold_mill", "scarecrow"})
        self.assertFalse(m.is_decor_active("cottage"))
        # 存盘再读回保持一致
        d2 = m.to_dict(now=T0)
        self.assertEqual(set(d2["decor_active"]), {"fence_wood", "gold_mill", "scarecrow"})
        m2 = FarmModel(d2, now=T0)
        self.assertEqual(m2.decor_owned, m.decor_owned)
        self.assertEqual(m2.decor_active, m.decor_active)

    def test_old_friend_snapshot_and_unknown_decor_ids_safely_ignored(self):
        m = FarmModel(now=T0)
        # 1) 旧版好友快照：只有 decor_eq，没有 decor_active
        old_snap = {
            "nick": "老版本好友",
            "level": 24,
            "unlocked": 16,
            "decor_eq": {"house": "fountain", "prop": "waterwheel", "fence": "fence_wood", "path": "path_stone"},
            "plots": [],
        }
        st_old = S3.scene_state(m, old_snap, {"species": "cat", "name": "橘子", "level": 5},
                                now=T0, hover=-1, selected=-1, dark=False)
        self.assertEqual(set(st_old["decors"]), {"fountain", "waterwheel", "fence_wood", "path_stone"})
        self.assertEqual(st_old["decor"]["house"], "fountain")
        self.assertEqual(st_old["decor"]["prop"], "waterwheel")
        self.assertTrue(st_old["decor"]["fence"])
        self.assertTrue(st_old["decor"]["path"])

        # 2) 新版/未来好友快照夹杂认不出的装饰编号和脏类型：安全忽略，合法项照常显示
        future_snap = {
            "nick": "未来版本好友",
            "level": 40,
            "unlocked": 16,
            "decor_active": ["ferris_wheel", "onsen_pool", "future_ufo_999", 12345, None, {"bad": 1}],
            "decor_eq": {"house": "future_castle_999"},
            "plots": [],
        }
        st_fut = S3.scene_state(m, future_snap, {"species": "cat", "name": "橘子", "level": 5},
                                now=T0, hover=-1, selected=-1, dark=False)
        self.assertEqual(st_fut["decors"], ["ferris_wheel", "onsen_pool"])
        self.assertEqual(st_fut["decor"], {"house": "", "prop": "", "fence": False, "path": False})

        # 3) 自己发出的公开快照同时带 decor_active 和旧版兼容 decor_eq（decor_eq 只含旧版认识的 8 件）
        m.gold = 5_000_000
        m.buy_decor("cottage", now=T0)
        m.buy_decor("ferris_wheel", now=T0)
        pub = m.public_snapshot("friend1", "我", now=T0)
        self.assertEqual(set(pub["decor_active"]), {"cottage", "ferris_wheel"})
        self.assertEqual(pub["decor_eq"], {"house": "cottage"})

    def test_2d_render_all_21_decors_and_unknown_ids(self):
        from PySide6.QtGui import QPainter
        all_plus_junk = list(OLD_8_IDS + NEW_13_IDS) + ["unknown_future_decor"]
        for dark in (False, True):
            pm = R2.build_scenic_backdrop(
                680, 436, dark, all_plus_junk, "密语农场",
                4, 340.0, 178.0, 52.5, 26.3, 104.0, 52.0,
            )
            self.assertIsNotNone(pm)
            p = QPainter(pm)
            R2.paint_live_scenic_fx(p, 1.25, all_plus_junk, {"species": "shiba", "name": "柴柴", "level": 10}, dark, False)
            p.end()
        # 兼容直接传旧版 dict 形式的 decor_eq
        pm_old = R2.build_scenic_backdrop(
            680, 436, False, {"house": "gold_mill", "prop": "scarecrow", "bad": "mystery_x"}, "旧版",
            3, 340.0, 204.0, 52.5, 26.3, 104.0, 52.0,
        )
        self.assertIsNotNone(pm_old)

    def test_3d_no_real_lights_no_unsafe_pow_and_bundle_updated(self):
        extra = _js("decor-extra.js")
        extra_code = re.sub(r"//.*", "", extra)
        estate = _js("estate.js")
        world = _js("world.js")
        # 严格禁止给新装饰加真实光源（剔除注释后检查实际代码）
        self.assertNotIn("PointLight", extra_code)
        self.assertNotIn("SpotLight", extra_code)
        # 新装饰零自定义 pow(
        self.assertNotIn("pow(", extra_code)
        # 所有 13 件新装饰均已接入 estate.js、world.js 和打包产物 farm3d.bundle.js
        bundle_path = os.path.join(ROOT, "assets", "farm3d", "farm3d.bundle.js")
        self.assertTrue(os.path.isfile(bundle_path))
        with open(bundle_path, encoding="utf-8") as f:
            bundle = f.read()
        for did in NEW_13_IDS:
            self.assertIn(did, estate)
            self.assertIn(did, world)
            self.assertIn(did, bundle)
        # 确认没有把旧的 OrbitControls 引回来
        self.assertNotIn("OrbitControls", _js("embed.js"))
        # 确认全套 JS 着色器没有未保护的 pow(1.0 - vUv.y, ...)
        for fname in os.listdir(os.path.join(ROOT, "web", "farm3d", "src")):
            if fname.endswith(".js"):
                src = _js(fname)
                self.assertIsNone(re.search(r"pow\s*\(\s*1\.0\s*-\s*vUv\.y", src), f"unsafe pow in {fname}")


if __name__ == "__main__":
    unittest.main()
