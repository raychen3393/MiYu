"""4.6.3 农场装饰品全面升级专项测试：
  · 全 5 档庄园 × 4×4 / 5×5 岛型 × 27 件全开零穿插（含固定物件、展台、菜田、小路、围栏、小溪、岛边）
  · 商店豪华喷泉 / 稻草人自动替换免费素款
  · decor_pos 存档校验、整数角度 0~359 归一化、拒绝非法/碰撞布局
  · 升级换档、扩建 5×5 岛屿、摆出新装饰时的自动挪位避让与一次性提示
  · 3D Bridge 白名单消息校验、scene_state 单源布局与串门可选 decor_pos（pv=1 兼容）
  · 3D 前端硬约束护栏（零真光源、零 pow(、零 OrbitControls、零外链、IDLE_ANIM_MS 8–10 FPS）
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAKEQT = os.path.join(ROOT, "tests", "fakeqt")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if FAKEQT not in sys.path:
    sys.path.insert(0, FAKEQT)

from miyu import changelog, version
from miyu.farm import farm_config as CFG
from miyu.farm import farm_model as FM
from miyu.farm import farm_p2p as FP2P
from miyu.farm import farm_scene3d as FS3D
from miyu.farm import farm_social as FSOC
from miyu.farm import farm_canvas3d as FC3D


def _strip_js_comments(src: str) -> str:
    return "\n".join(line.split("//", 1)[0] for line in src.splitlines())


class V463FarmDecorUpgradeTests(unittest.TestCase):
    def test_version_and_changelog(self):
        self.assertGreaterEqual(tuple(int(x) for x in version.VERSION.split(".")), (4, 7, 4))
        self.assertIn("4.7.4", [e[0] for e in changelog.CHANGELOG])

    # ---------------------------------------------------------------- 1. 默认布局全矩阵 0 穿插
    def test_default_layout_zero_overlaps_all_tiers_and_islands(self):
        all_ids = {d["id"] for d in CFG.FARM_DECORS}
        self.assertEqual(len(all_ids), 27)
        self.assertEqual(len(CFG.MOVABLE_DECOR_IDS), 19)
        self.assertEqual(len(CFG.WONDER_DECOR_IDS), 5)

        # 同时测试两套状态：① 27 件全开（商店版替换免费素款）；② 仅开非替换件（保留免费素款）
        active_variants = [
            all_ids,
            all_ids - {"fountain", "scarecrow"},
        ]
        for active_set in active_variants:
            for tier in range(5):
                for expanded, dim in ((False, 4), (True, 5)):
                    sx = CFG.EXPAND_SX if expanded else 1.0
                    sz = CFG.EXPAND_SZ if expanded else 1.0
                    fobjs = CFG.estate_fixed_objects(tier, expanded, active_decors=active_set)
                    showcases = CFG.showcase_obstacles(expanded)

                    # 验证免费素款自动隐藏/显示规则
                    fids = {o["id"] for o in fobjs}
                    if tier == 0:
                        self.assertEqual("free_scarecrow" in fids, "scarecrow" not in active_set)
                    if tier >= 3:
                        self.assertEqual("free_fountain" in fids, "fountain" not in active_set)

                    # 全部贴地物件圆集合（固定件 + 展台 + 自适应锚点 + 19 件可拖地面装饰）
                    circles: list[tuple[str, float, float, float, bool, bool]] = []
                    for o in fobjs:
                        circles.append((o["id"], o["x"], o["z"], o["r"], bool(o.get("ignore_path")), bool(o.get("ignore_fence"))))
                    for sc in showcases:
                        circles.append((sc["id"], sc["x"], sc["z"], sc["r"], False, False))
                    for adid in ("bunting", "rainbow_arch", "firefly_jars"):
                        if adid in active_set:
                            for anc in CFG.adaptive_decor_params(adid, expanded, dim)["anchors"]:
                                circles.append((anc["id"], anc["x"], anc["z"], anc["r"], bool(anc.get("ignore_path")), False))
                    for did in sorted(active_set & CFG.MOVABLE_DECOR_IDS):
                        sp = CFG.DECOR_LAYOUT_SPECS[did]
                        circles.append((did, sp["x"] * sx, sp["z"] * sz, float(sp["r"]), False, False))

                    # 逐对零穿插检查
                    for i in range(len(circles)):
                        id1, x1, z1, r1, _, _ = circles[i]
                        # 检查不压菜田与不出浮岛（外围装饰树允许紧贴围墙外侧）
                        self.assertTrue(
                            CFG.inside_island_world(x1, z1, r1 + 0.15, expanded),
                            f"Out of island: {id1} at tier={tier} exp={expanded} ({x1:.2f},{z1:.2f})",
                        )
                        if not id1.startswith("ff_") and not id1.startswith("bunting_"):
                            self.assertGreaterEqual(
                                CFG.field_rect_dist(x1, z1, dim), r1 - 0.02,
                                f"Field overlap: {id1} at tier={tier} exp={expanded}",
                            )
                        for j in range(i + 1, len(circles)):
                            id2, x2, z2, r2, _, _ = circles[j]
                            d = math.hypot(x1 - x2, z1 - z2)
                            self.assertGreaterEqual(
                                d, r1 + r2 + 0.01,
                                f"Overlap {id1} x {id2}: dist={d:.3f} < {r1 + r2:.3f} (tier={tier}, exp={expanded})",
                            )

                    # 额外用 validate_decor_layout 验证每件可拖装饰的默认位都完全合法
                    default_map = {
                        did: [CFG.DECOR_LAYOUT_SPECS[did]["x"], CFG.DECOR_LAYOUT_SPECS[did]["z"], CFG.DECOR_LAYOUT_SPECS[did]["rot"]]
                        for did in sorted(active_set & CFG.MOVABLE_DECOR_IDS)
                    }
                    ok, reason, _ = CFG.validate_decor_layout(
                        default_map, owned=active_set, active=active_set, tier=tier, expanded=expanded, dim=dim,
                    )
                    self.assertTrue(ok, f"validate_decor_layout failed tier={tier} exp={expanded}: {reason}")

    # ---------------------------------------------------------------- 2. 存档、角度归一化与布局校验
    def test_decor_pos_save_load_and_validation(self):
        m = FM.FarmModel()
        m.level = 35
        m.gold = 99_999_999
        for did in ("fountain", "lucky_cat", "rainbow_arch", "hot_balloon"):
            ok, _ = m.buy_decor(did)
            self.assertTrue(ok)

        # 合法移动 + 旋转角度归一化（整数 0..359）
        ok, msg = m.set_decor_layout({
            "fountain": [-0.52, 5.12, 375],
            "lucky_cat": [0.55, 4.25, -15],
        })
        self.assertTrue(ok, msg)
        self.assertEqual(m.decor_pos["fountain"], [-0.52, 5.12, 15])
        self.assertEqual(m.decor_pos["lucky_cat"], [0.55, 4.25, 345])

        # 存档往返保留合法项，丢弃注入的非法项
        saved = m.to_dict()
        saved["decor_pos"]["rainbow_arch"] = [0.0, -2.5, 0]       # 不可拖动
        saved["decor_pos"]["observatory"] = [-4.0, 5.0, 0]        # 未拥有
        saved["decor_pos"]["bad_nan"] = [float("nan"), 0.0, 0]    # 非法 id / NaN
        saved["decor_pos"]["cottage"] = [True, 0.0, 0]            # bool 拦截
        m2 = FM.FarmModel(data=saved)
        self.assertEqual(set(m2.decor_pos.keys()), {"fountain", "lucky_cat"})
        self.assertEqual(m2.decor_pos["fountain"], [-0.52, 5.12, 15])

        # 非法摆放拒绝（压菜田 / 压展台 / 出岛 / 重叠），不污染旧布局
        for bad_name, bad_map in (
            ("on_field", {"fountain": [0.0, 0.3, 0]}),
            ("on_showcase", {"fountain": [-1.05, -2.56, 0]}),
            ("out_of_island", {"fountain": [6.7, 0.0, 0]}),
            ("overlap_pair", {"fountain": [0.55, 4.25, 0], "lucky_cat": [0.60, 4.25, 0]}),
            ("unmovable", {"rainbow_arch": [0.0, -2.8, 0]}),
            ("unowned", {"observatory": [-4.25, 5.25, 0]}),
        ):
            ok_b, _ = m2.set_decor_layout(bad_map)
            self.assertFalse(ok_b, f"Should reject {bad_name}")
        self.assertEqual(m2.decor_pos["fountain"], [-0.52, 5.12, 15])

        # 恢复默认布局（空表）
        ok_r, msg_r = m2.set_decor_layout({})
        self.assertTrue(ok_r)
        self.assertIn("恢复默认", msg_r)
        self.assertEqual(m2.decor_pos, {})

    # ---------------------------------------------------------------- 3. 升级换档 & 扩建 5×5 自动避让与一次性提示
    def test_auto_relocate_on_tier_upgrade_and_expand(self):
        m = FM.FarmModel()
        m.level = 1
        m.gold = 99_999_999
        ok, _ = m.buy_decor("lucky_cat")
        self.assertTrue(ok)
        # 在 Lv.1 时把招财猫摆到 Lv.31 凉亭将会占据的位置 (3.45, -3.55)
        ok, msg = m.set_decor_layout({"lucky_cat": [3.45, -3.55, 90]})
        self.assertTrue(ok, msg)

        # 升级到 Lv.31 触发新档位凉亭出现，自动将招财猫挪到附近安全空位并产生一次性提示
        m.level = 31
        moved = m.reconcile_decor_layout("庄园升级")
        self.assertIn("lucky_cat", moved)
        notice1 = m.pop_layout_adjust_notice()
        notice2 = m.pop_layout_adjust_notice()
        self.assertIn("招财猫摆件", notice1)
        self.assertIn("庄园升级", notice1)
        self.assertEqual(notice2, "")

        # 挪位后的布局在 Lv.31 下必须完全合法
        ok2, reason2, _ = CFG.validate_decor_layout(
            m.decor_pos, owned=m.decor_owned, active=m.decor_active,
            tier=CFG.estate_tier_of(m.level), expanded=m.is_island_expanded(), dim=4,
        )
        self.assertTrue(ok2, reason2)

        # 测试 4×4 → 5×5 扩建时的自动避让：在 4×4 时把招财猫摆在 (2.6, 0.3)（5×5 菜田会扩张覆盖此处）
        m.level = 35
        ok_p, msg_p = m.set_decor_layout({"lucky_cat": [2.62, 0.3, 45]})
        if not ok_p:
            # 确认找一个 4×4 合法但在 5×5 冲突的点
            ok_p, msg_p = m.set_decor_layout({"lucky_cat": [2.75, 1.8, 45]})
        self.assertTrue(ok_p, msg_p)
        # 模拟强冲突位置并在扩建后调用 reconcile
        m.decor_pos["lucky_cat"] = [2.2, 0.3, 45]
        m.reclaimed_plots.add(16)
        moved_exp = m.reconcile_decor_layout("浮岛扩建")
        self.assertIn("lucky_cat", moved_exp)
        ok3, reason3, _ = CFG.validate_decor_layout(
            m.decor_pos, owned=m.decor_owned, active=m.decor_active,
            tier=CFG.estate_tier_of(m.level), expanded=True, dim=5,
        )
        self.assertTrue(ok3, reason3)

    # ---------------------------------------------------------------- 4. Bridge 白名单、scene_state 与 P2P 串门兼容
    def test_bridge_whitelist_scene_state_and_p2p_compat(self):
        # 合法 decor_layout 消息
        raw_ok = FS3D.BRIDGE_PREFIX + json.dumps({"t": "decor_layout", "pos": {"fountain": [-0.5, 5.1, 45]}})
        parsed = FS3D.parse_bridge_message(raw_ok)
        self.assertEqual(parsed, {"t": "decor_layout", "pos": {"fountain": [-0.5, 5.1, 45]}})

        # 空布局（恢复默认）
        raw_empty = FS3D.BRIDGE_PREFIX + json.dumps({"t": "decor_layout", "pos": {}})
        self.assertEqual(FS3D.parse_bridge_message(raw_empty), {"t": "decor_layout", "pos": {}})

        # 非法消息全部丢弃
        bad_payloads = [
            {"t": "decor_layout", "pos": "not_a_dict"},
            {"t": "decor_layout", "pos": {"rainbow_arch": [0, 0, 0]}},
            {"t": "decor_layout", "pos": {"fountain": [True, 0, 0]}},
            {"t": "decor_layout", "pos": {"fountain": [99.0, 0, 0]}},
            {"t": "decor_layout", "pos": {"fountain": [0, 0]}},
        ]
        for bp in bad_payloads:
            self.assertIsNone(FS3D.parse_bridge_message(FS3D.BRIDGE_PREFIX + json.dumps(bp)), str(bp))
        # 超长拦截 (>2048 字节)
        self.assertIsNone(FS3D.parse_bridge_message(FS3D.BRIDGE_PREFIX + json.dumps({"t": "decor_layout", "pos": {}, "pad": "x" * 2100})))

        # scene_state：自家带 obstacles / decorLayout / fixedLayout；串门不带 obstacles
        m = FM.FarmModel()
        m.level = 31
        m.gold = 99_999_999
        m.buy_decor("fountain")
        m.set_decor_layout({"fountain": [-0.52, 5.12, 90]})
        pet = {"species": "cat", "name": "咪咪", "level": 10}
        st_self = FS3D.scene_state(m, None, pet, now=1_700_000_000.0, hover=-1, selected=-1, dark=False)
        self.assertIn("decorLayout", st_self)
        self.assertIn("fixedLayout", st_self)
        self.assertIn("obstacles", st_self)
        f_row = next(r for r in st_self["decorLayout"] if r["id"] == "fountain")
        self.assertEqual(f_row["deg"], 90)
        self.assertTrue(f_row["movable"])

        # P2P 快照 pv 保持 1，新客户端带 decor_pos，老客户端 legacy_peer=True 不带
        snap = m.public_snapshot("v1", "房主", pet, now=1_700_000_000.0)
        self.assertEqual(snap["pv"], 1)
        self.assertEqual(snap.get("decor_pos"), {"fountain": [-0.52, 5.12, 90]})
        snap_legacy = m.public_snapshot("v1", "房主", pet, now=1_700_000_000.0, legacy_peer=True)
        self.assertEqual(snap_legacy["pv"], 1)
        self.assertNotIn("decor_pos", snap_legacy)

        st_visit = FS3D.scene_state(m, snap, pet, now=1_700_000_000.0, hover=-1, selected=-1, dark=False)
        self.assertNotIn("obstacles", st_visit)
        fv_row = next(r for r in st_visit["decorLayout"] if r["id"] == "fountain")
        self.assertEqual(fv_row["deg"], 90)

        # FarmP2PService 接收端清洗恶意 decor_pos
        p2p = FP2P.FarmP2PService(m, FP2P.FarmNetworkAdapter())
        dirty_snap = dict(snap)
        dirty_snap["decor_pos"] = {
            "fountain": [-0.52, 5.12, 135],
            "rainbow_arch": [0, 0, 0],
            "unknown_id": [1, 1, 0],
        }
        p2p._handle_snap_resp("u1", "房主", dirty_snap, now=1_700_000_000.0)
        cached = p2p.snapshots.get("u1")
        self.assertIsNotNone(cached)
        self.assertEqual(cached.get("decor_pos"), {"fountain": [-0.52, 5.12, 135]})

        # 画布信号存在
        self.assertTrue(hasattr(FC3D.FarmStage3D, "decor_layout_saved"))
        self.assertTrue(hasattr(FC3D._FarmUnavailable, "decor_layout_saved"))

    # ---------------------------------------------------------------- 5. 3D 前端硬约束护栏
    def test_3d_frontend_guards_and_bundle(self):
        def _read(*parts):
            with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
                return fh.read()

        extra = _read("web", "farm3d", "src", "decor-extra.js")
        extra_code = _strip_js_comments(extra)
        self.assertNotIn("PointLight", extra_code)
        self.assertNotIn("SpotLight", extra_code)
        self.assertNotIn("pow(", extra_code)
        self.assertIn("buildMiniBubble", extra)
        self.assertIn("attachWonderAura", extra)

        props = _read("web", "farm3d", "src", "props.js")
        self.assertIn("buildDeluxeFountain", props)
        self.assertIn("buildDeluxeScarecrow", props)
        # 新增的商店豪华款函数内零真实光源、零 pow(
        for fn_name in ("buildDeluxeFountain", "buildDeluxeScarecrow"):
            idx = props.index(f"export function {fn_name}")
            nxt = props.find("export function ", idx + 20)
            body = _strip_js_comments(props[idx:nxt if nxt > 0 else len(props)])
            self.assertNotIn("PointLight", body, fn_name)
            self.assertNotIn("SpotLight", body, fn_name)
            self.assertNotIn("pow(", body, fn_name)

        estate = _read("web", "farm3d", "src", "estate.js")
        world = _read("web", "farm3d", "src", "world.js")
        embed = _read("web", "farm3d", "src", "embed.js")
        html = _read("assets", "farm3d", "index.html")
        bundle = _read("assets", "farm3d", "farm3d.bundle.js")

        self.assertIn("bakeStatic", estate)
        self.assertIn("buildMiniBubble", estate)
        self.assertIn("buildDeluxeFountain", estate)
        self.assertIn("buildDeluxeScarecrow", estate)
        for d in CFG.FARM_DECORS:
            self.assertIn(d["id"], estate, f"Missing {d['id']} in estate.js")
            self.assertIn(d["id"], world, f"Missing {d['id']} in world.js")
            self.assertIn(d["id"], bundle, f"Missing {d['id']} in bundle")

        # 补全后的 ANIM_DECORS 应包含之前遗漏的动态装饰
        for anim_id in ("cottage", "scarecrow", "star_house", "beehive", "sakura_tea", "camp_tent"):
            self.assertIn(f"'{anim_id}'", world)

        self.assertNotIn("OrbitControls", embed)
        m_idle = re.search(r"IDLE_ANIM_MS\s*=\s*(\d+)", embed)
        self.assertIsNotNone(m_idle)
        self.assertTrue(100 <= int(m_idle.group(1)) <= 125)
        self.assertIn("decor_layout", embed)
        self.assertIn("triggerWonderEgg", embed)

        # 零外链检查
        url_re = re.compile(r"https?://", re.I)
        self.assertNotRegex(html, url_re)
        for name in ("decor-extra.js", "props.js", "estate.js", "world.js", "embed.js"):
            self.assertNotRegex(_read("web", "farm3d", "src", name), url_re, name)
        self.assertIn('id="editBtn"', html)
        self.assertIn('id="editBar"', html)
        self.assertIn("decor_layout", bundle)


if __name__ == "__main__":
    unittest.main()
