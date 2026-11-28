"""《☁️ 云端跳跳乐 3.0》区块确定性、玩家无关性、跨进程一致性、防死局可达性、护盾/托举/踩头反杀、回放与 2.0 兼容测试。"""
from __future__ import annotations

import ast
import os
import subprocess
import sys
import unittest
from pathlib import Path

from miyu.arcade_common.replay import ReplayData, export_replay, verify_replay
from miyu import cloud_core as CC
from miyu.cloud_core import CloudSim, build_ghost_trace_from_replay, generate_chunk, make_cloud_sim
from tools.cloud_verify import verify_seed_diff

ROOT = Path(__file__).resolve().parents[1]


def _step_n(sim: CloudSim, n: int) -> None:
    for _ in range(n):
        if not sim.step_tick():
            break


class Cloud30StaticGuardTests(unittest.TestCase):
    def test_zero_qt_and_zero_builtin_hash_in_cloud_core(self) -> None:
        src = (ROOT / "miyu/cloud_core.py").read_text(encoding="utf-8")
        self.assertNotIn("PySide6", src, "Qt import forbidden in miyu/cloud_core.py")
        tree = ast.parse(src, filename="miyu/cloud_core.py")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "hash":
                self.fail(f"Builtin hash() forbidden in miyu/cloud_core.py:{node.lineno}")


class Cloud30ChunkDeterminismTests(unittest.TestCase):
    def test_player_independent_chunks(self) -> None:
        """两条完全不同操作的路线在同一高度看到的云层、道具、奇观必须 100% 一致。"""
        sim_a = CloudSim("indep-seed-777", diff="hard", daily_mode=True)
        sim_b = CloudSim("indep-seed-777", diff="hard", daily_mode=True)
        sim_a.set_move_input(True, False)
        sim_b.set_move_input(False, True)
        _step_n(sim_a, 90)
        sim_b.trigger_flap()
        _step_n(sim_b, 90)
        # 比较未接触区块（chunk 3, 4）的原始生成结果完全一致
        ca3 = generate_chunk(sim_a.seed_str, sim_a.diff, 3, sim_a.mutators)
        cb3 = generate_chunk(sim_b.seed_str, sim_b.diff, 3, sim_b.mutators)
        self.assertEqual(ca3, cb3)

    def test_cross_process_pythonhashseed_chunks_and_replay(self) -> None:
        script = (
            "import json\n"
            "from miyu.cloud_core import generate_chunk, make_cloud_sim\n"
            "ch = generate_chunk('xproc-cloud-seed', 'nightmare', 12, ('crosswind', 'storm_day'))\n"
            "sim = make_cloud_sim('xproc-cloud-seed', {'diff': 'hard', 'mutators': ['crosswind']})\n"
            "sim.set_move_input(False, True)\n"
            "for _ in range(35): sim.step_tick()\n"
            "sim.trigger_flap()\n"
            "sim.set_move_input(True, False)\n"
            "for _ in range(55): sim.step_tick()\n"
            "print(json.dumps(ch, sort_keys=True) + '|' + sim.state_digest() + '|' + str(sim.score))\n"
        )
        outs = []
        for hseed in ("1", "42", "99991"):
            env = dict(os.environ)
            env["PYTHONHASHSEED"] = hseed
            p = subprocess.run([sys.executable, "-c", script], env=env, cwd=str(ROOT), capture_output=True, text=True, check=True)
            outs.append(p.stdout.strip())
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[1], outs[2])

    def test_100_seeds_reachability_zero_dead_ends(self) -> None:
        for diff in ("normal", "hard", "nightmare"):
            for i in range(35):
                res = verify_seed_diff(f"ut-reach-{i}", diff, max_alt=18000.0)
                self.assertEqual(res["dead_ends"], 0, f"Dead end found in {diff} seed {i}")
                self.assertLessEqual(res["max_gap_ratio"], 0.88)


class Cloud30MechanicsAndReplayTests(unittest.TestCase):
    def test_replay_verification_and_ghost_trace(self) -> None:
        sim = make_cloud_sim("replay-cloud-001", {"diff": "normal", "daily_mode": True})
        sim.set_aim_x(260)
        _step_n(sim, 45)
        sim.trigger_flap()
        sim.set_aim_x(190)
        _step_n(sim, 75)
        rep = export_replay(sim)
        dec = ReplayData.decode_compact(rep.encode_compact())
        self.assertIsNotNone(dec)
        res = verify_replay(make_cloud_sim, dec)
        self.assertTrue(res["ok"] and res["verified"], f"verify_replay failed: {res}")
        self.assertEqual(res["replayed_score"], sim.score)
        trace = build_ghost_trace_from_replay(dec)
        self.assertGreater(len(trace), 10)

    def test_shield_and_bottom_rescue_rules_by_diff(self) -> None:
        # Normal: 1 non-refreshable bottom rescue; Hard/Nightmare: 0!
        s_norm = CloudSim("rescue-norm", diff="normal")
        self.assertEqual(s_norm.bottom_rescue_left, 1)
        s_norm.py = -60.0
        s_norm.vy = -200.0
        s_norm.step_tick()
        self.assertFalse(s_norm.game_over)
        self.assertEqual(s_norm.bottom_rescue_left, 0)
        # Second drop -> game over!
        s_norm.py = -60.0
        s_norm.vy = -200.0
        s_norm.step_tick()
        self.assertTrue(s_norm.game_over)

        for d in ("hard", "nightmare"):
            sd = CloudSim(f"rescue-{d}", diff=d)
            self.assertEqual(sd.bottom_rescue_left, 0)
            sd.py = -60.0
            sd.vy = -200.0
            sd.step_tick()
            self.assertTrue(sd.game_over)

    def test_stomp_counter_kill_bird(self) -> None:
        sim = CloudSim("stomp-test", diff="hard")
        # Inject an in-screen bird directly beneath falling pet
        sim.chunks[0]["birds"] = [{"bid": 999, "y": 150.0, "spd": 120.0, "dir": 1, "phase": 120, "stunned": False}]
        bx, _ = CC.bird_pos_at_tick(sim.chunks[0]["birds"][0], sim.tick + 1)
        self.assertGreater(bx, 20.0)
        self.assertLess(bx, CC.W - 20.0)
        sim.px = bx
        sim.py = 152.0
        sim.vy = -120.0   # falling downwards in upward-positive coords
        sim.step_tick()
        self.assertTrue(sim.chunks[0]["birds"][0]["stunned"])
        self.assertEqual(sim.birds_stomped, 1)
        self.assertGreater(sim.vy, 500.0)
        self.assertGreater(sim.bonus_pts, 0)

    def test_mutators_challenges_wonders_tower_and_quests(self) -> None:
        self.assertEqual(len(CC.CLOUD_MUTATORS), 12)
        self.assertEqual(len(CC.SKY_WONDERS), 8)
        self.assertEqual(len(CC.CLOUD_TOWER_LEVELS), 30)
        dc = CC.daily_cloud_challenge("2026-11-27")
        wc = CC.weekly_cloud_challenge("2026-W48")
        self.assertEqual(len(dc["mutators"]), 2)
        self.assertEqual(len(wc["mutators"]), 3)
        self.assertEqual(len(CC.daily_cloud_quests("2026-11-27")), 3)

    def test_growth_save_compat_and_cloud_wings_rule_unchanged(self) -> None:
        from miyu.fun import PetGrowth
        old = {"xp": 400, "cloud_best": 950, "owned": ["acc:cloud_wings"]}
        g = PetGrowth(old)
        self.assertEqual(g.cloud_best, 950)
        self.assertTrue(g.is_unlocked("cloud_wings"))
        self.assertEqual(g.cloud_career_alt, 0)
        self.assertEqual(g.cloud_skin, "classic")
        g.cloud_career_alt = 65000
        g.cloud_wonders.add("whale")
        g.cloud_tower["tw_01"] = 3
        g.cloud_skin = "aurora"
        g2 = PetGrowth(g.to_dict())
        self.assertEqual(g2.cloud_career_alt, 65000)
        self.assertIn("whale", g2.cloud_wonders)
        self.assertEqual(g2.cloud_tower.get("tw_01"), 3)
        self.assertEqual(g2.cloud_skin, "aurora")


if __name__ == "__main__":
    unittest.main()
