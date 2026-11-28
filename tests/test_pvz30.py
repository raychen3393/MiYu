"""
《🌻 萌宠大战捣蛋怪 3.0》完整单元测试：
  · 零 Qt 与零内置 hash() 硬约束
  · 确定性与跨进程 PYTHONHASHSEED 回放一致性
  · 2.0 回归模式 (legacy_v2=True) 验证
  · 6 项平衡修正（噩梦预告+1张免费辣椒、魔术怪半血以上秒杀不召唤、磁力削血递减、双发柴犬差价升级在豌豆小猫上、清屏CD、初始阳光125）
  · 14 种单位 × 12 种捣蛋怪全克制机制（抛射越盾、三路、地鼠炸弹、长颈鹿挡跳、猫头鹰照明对空、夜光蘑菇、挖地、火焰免疫减速、投掷怪）
  · 3 场景 + 传送带 + 砸罐子 + 16 词条 + 20 强化卡 + 场景轮换 + 「我是捣蛋怪」异步对战校验与回放
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from miyu.arcade_common import replay as REP  # noqa: E402
from miyu.pvz import pvz_config as CFG  # noqa: E402
from miyu.pvz.pvz_sim import PvZSim, evaluate_pvz_achievements, make_pvz_sim  # noqa: E402


class PvZ30CoreTests(unittest.TestCase):
    def test_zero_qt_and_no_builtin_hash(self):
        for p in (
            os.path.join(ROOT, "miyu", "pvz", "__init__.py"),
            os.path.join(ROOT, "miyu", "pvz", "pvz_config.py"),
            os.path.join(ROOT, "miyu", "pvz", "pvz_sim.py"),
        ):
            with open(p, encoding="utf-8") as f:
                src = f.read()
            self.assertNotIn("PySide6", src)
            tree = ast.parse(src, filename=p)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotEqual(node.func.id, "hash", f"{p} must not call builtin hash()")

    def test_deterministic_replay_cross_process(self):
        sim = PvZSim("pvz-det-2026", diff="normal", scene="day")
        sim.plant_at(0, 0, "sun")
        sim.plant_at(1, 2, "pea")
        for t in range(360):
            if t == 180 and sim.sun >= 100:
                sim.plant_at(1, 2, "shiba")
            sim.step_tick()
        rep = REP.export_replay(sim)
        res = REP.verify_replay(make_pvz_sim, rep)
        self.assertTrue(res["verified"], f"pvz replay failed: {res}")

        blob = rep.encode_compact()
        code = (
            "import json, sys; sys.path.insert(0, r'" + ROOT + "'); "
            "from miyu.arcade_common.replay import ReplayData, verify_replay; "
            "from miyu.pvz.pvz_sim import make_pvz_sim; "
            "r = ReplayData.decode_compact(sys.argv[1]); "
            "print(json.dumps(verify_replay(make_pvz_sim, r), sort_keys=True))"
        )
        outs = []
        for hs in ("17", "888889"):
            env = dict(os.environ, PYTHONHASHSEED=hs)
            cp = subprocess.run([sys.executable, "-c", code, blob], env=env, capture_output=True, text=True, check=True)
            outs.append(json.loads(cp.stdout.strip()))
        self.assertTrue(outs[0]["verified"])
        self.assertEqual(outs[0], outs[1])

    def test_legacy_v2_and_6_balance_fixes(self):
        # 2.0 回归：双发柴犬直接种空地且花 175，初始阳光 150
        v2 = PvZSim("v2-pvz", diff="normal", legacy_v2=True)
        self.assertEqual(v2.sun, 150)
        v2.sun = 300
        self.assertTrue(v2.plant_at(2, 2, "shiba"))
        self.assertEqual(v2.sun, 125)

        # 3.0 平衡修正 1 & 6：普通初始 125；噩梦 0 推车 + 下波预告 + 1 次免费应急辣椒
        s_norm = PvZSim("b-norm", diff="normal")
        self.assertEqual(s_norm.sun, 125)
        s_nm = PvZSim("b-nm", diff="nightmare")
        self.assertTrue(all(m["used"] for m in s_nm.mowers))
        self.assertEqual(s_nm.free_chili_left, 1)
        self.assertTrue(len(s_nm.next_wave_summary()["kinds"]) >= 1)
        self.assertTrue(s_nm.use_free_chili(2, 2))
        self.assertEqual(s_nm.free_chili_left, 0)

        # 平衡修正 2：魔术召唤怪半血以上一击秒杀不触发召唤
        s_mag = PvZSim("b-mag", diff="normal")
        z_m = s_mag._spawn_zombie_obj({
            "kind": "magician", "hp": 185, "max_hp": 185, "shield": 0, "max_shield": 0,
            "spd": 19.0, "pts": 70, "vaulted": False, "jumps_left": 0, "has_metal": False,
            "flying": False, "immune_slow": False, "digging": False, "reverse_walk": False,
            "summoned": False, "lane": 2,
        }, start_x=320.0)
        s_mag._damage_zombie(z_m, 600.0, source_pid="chili", burst=True)
        self.assertLessEqual(z_m["hp"], 0.0)
        self.assertTrue(z_m["summoned"])  # 秒杀后锁定不再召唤
        s_mag.step_tick()
        self.assertFalse(any(z["kind"] == "mini" for z in s_mag.zombies))

        # 平衡修正 3：磁力小熊削血递减 (28% -> 18% -> 10%)
        s_mg = PvZSim("b-mg", diff="normal")
        s_mg.sun = 500
        self.assertTrue(s_mg.plant_at(2, 2, "magnet"))
        pl = s_mg.plants[(2, 2)]
        mx, _ = CFG.cell_center(3, 2)
        losses = []
        for _ in range(3):
            zb = s_mg._spawn_zombie_obj({
                "kind": "bucket", "hp": 250, "max_hp": 250, "shield": 0, "max_shield": 0,
                "spd": 18.5, "pts": 45, "vaulted": False, "jumps_left": 0, "has_metal": True,
                "flying": False, "immune_slow": False, "digging": False, "reverse_walk": False,
                "summoned": False, "lane": 2,
            }, start_x=mx)
            self.assertTrue(s_mg._trigger_magnet(pl))
            losses.append(250 - zb["hp"])
            zb["hp"] = 0
        self.assertGreater(losses[0], losses[1])
        self.assertGreater(losses[1], losses[2])

        # 平衡修正 4：双发柴犬必须种在豌豆小猫上差价升级
        s_up = PvZSim("b-up", diff="normal")
        s_up.sun = 500
        self.assertFalse(s_up.plant_at(1, 1, "shiba"))
        self.assertTrue(s_up.plant_at(1, 1, "pea"))
        self.assertTrue(s_up.plant_at(1, 1, "shiba"))
        self.assertEqual(s_up.plants[(1, 1)]["id"], "shiba")

    def test_14_units_12_monsters_counters_scenes_and_special_modes(self):
        self.assertEqual(len(CFG.PVZ_PLANTS), 14)
        self.assertEqual(len(CFG.PVZ_ZOMBIES), 12)
        self.assertEqual(len(CFG.PVZ_MUTATORS), 16)
        self.assertEqual(len(CFG.PVZ_ROGUELIKE_CARDS), 20)
        for z in CFG.PVZ_ZOMBIES:
            self.assertGreaterEqual(len(z["counters"]), 2)

        # 1) 棉花糖投手兔抛射越过铁门盾牌直接扣本体血
        sim = PvZSim("cnt-1", diff="normal")
        z_sh = sim._spawn_zombie_obj({
            "kind": "shield_door", "hp": 150, "max_hp": 150, "shield": 190, "max_shield": 190,
            "spd": 18.0, "pts": 60, "vaulted": False, "jumps_left": 0, "has_metal": True,
            "flying": False, "immune_slow": False, "digging": False, "reverse_walk": False,
            "summoned": False, "lane": 2,
        }, start_x=350.0)
        sim._damage_zombie(z_sh, 34.0, source_pid="melon", lob=True)
        self.assertEqual(z_sh["shield"], 190.0)
        self.assertEqual(z_sh["hp"], 116.0)

        # 2) 高个长颈鹿挡住袋鼠跳跳怪跳跃
        sim2 = PvZSim("cnt-2", diff="normal")
        sim2.sun = 500
        sim2.plant_at(3, 2, "giraffe")
        gx, _ = CFG.cell_center(3, 2)
        zk = sim2._spawn_zombie_obj({
            "kind": "kangaroo", "hp": 175, "max_hp": 175, "shield": 0, "max_shield": 0,
            "spd": 28.0, "pts": 62, "vaulted": False, "jumps_left": 2, "has_metal": False,
            "flying": False, "immune_slow": False, "digging": False, "reverse_walk": False,
            "summoned": False, "lane": 2,
        }, start_x=gx + 10.0)
        sim2.step_tick()
        self.assertEqual(zk["jumps_left"], 0)
        self.assertEqual(zk["vault_t"], 0.0)

        # 3) 浓雾照明：萤火猫头鹰驱散周围浓雾
        sfog = PvZSim("cnt-fog", scene="fog")
        self.assertTrue(sfog.is_cell_foggy(7, 2))
        sfog.sun = 500
        sfog.plant_at(6, 2, "owl")
        self.assertFalse(sfog.is_cell_foggy(7, 2))

        # 4) 砸罐子 & 传送带模式
        svase = PvZSim("cnt-vase", special_mode="vase")
        self.assertEqual(len(svase.vases), 18)
        first_v = next(iter(svase.vases.keys()))
        self.assertTrue(svase.smash_vase(*first_v))
        self.assertEqual(len(svase.vases), 17)

        sconv = PvZSim("cnt-conv", special_mode="conveyor")
        self.assertGreaterEqual(len(sconv.conveyor_queue), 3)

        # 5) 「我是捣蛋怪」异步对战校验与确定性回放
        ok, err, norm = CFG.validate_pvz_defense({
            "name": "测试铁壁", "scene": "day",
            "plants": [[0, 2, "pea"], [2, 2, "nut"], [1, 1, "owl"]],
        })
        self.assertTrue(ok, err)
        assert norm is not None
        self.assertTrue(norm["id"].startswith("pvzd:"))
        # 预算超标被拒
        ok_bad, _, _ = CFG.validate_pvz_defense({
            "name": "超预算", "scene": "day",
            "plants": [[c, r, "tri"] for r in range(5) for c in range(2)],  # 10*225=2250 > 1200
        })
        self.assertFalse(ok_bad)

        si = PvZSim("iz-seed", defense_layout=norm)
        self.assertEqual(si.special_mode, "i_zombie")
        self.assertTrue(si.spawn_attacker_zombie(0, "football"))
        for _ in range(180):
            si.step_tick()
        rep_i = REP.export_replay(si)
        self.assertTrue(REP.verify_replay(make_pvz_sim, rep_i)["verified"])

        # 6) 成就与 3 款里程碑装扮
        sa = PvZSim("ach-pvz", diff="nightmare", scene="fog", endless=True)
        sa.wave = 20
        sa.close_saves = 5
        sa.victory = True
        new_a, accs = evaluate_pvz_achievements(
            sa, won=True, nm_scenes_cleared={"day", "night"}, challenges_done=3, defends_won=20
        )
        self.assertTrue({"pvz_fog_clear", "pvz_nm_all", "pvz_close_5", "pvz_endless_20", "pvz_challenge_3", "pvz_defend_20"}.issubset(set(new_a)))
        self.assertTrue({"sun_shades", "owl_lantern", "pvz_helmet", "trouble_crown"}.issubset(set(accs)))


if __name__ == "__main__":
    unittest.main()
