"""《🍉 合成大萌宠 3.0》核心确定性物理、Fever 平衡与防暴毙保护、道具配额、4 种容器、20 谜题与跨进程回放测试。"""
from __future__ import annotations

import ast
import os
import subprocess
import sys
import unittest
from pathlib import Path

from miyu.arcade_common.replay import ReplayData, export_replay, verify_replay
from miyu.merge import merge_config as CFG
from miyu.merge.merge_sim import MergeBall, MergeSim, make_merge_sim

ROOT = Path(__file__).resolve().parents[1]


def _step_n(sim: MergeSim, n: int) -> None:
    for _ in range(n):
        if not sim.step_tick():
            break


class Merge30StaticGuardTests(unittest.TestCase):
    def test_zero_qt_and_zero_builtin_hash_in_merge_core(self) -> None:
        for rel in ("miyu/merge/__init__.py", "miyu/merge/merge_config.py", "miyu/merge/merge_sim.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("PySide6", src, f"Qt import forbidden in {rel}")
            tree = ast.parse(src, filename=rel)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "hash":
                    self.fail(f"Builtin hash() forbidden in {rel}:{node.lineno}")


class Merge30DeterminismAndReplayTests(unittest.TestCase):
    def _run_sample_game(self, seed: str, cfg: dict) -> MergeSim:
        sim = make_merge_sim(seed, cfg)
        xs = [120, 290, 200, 150, 250, 180, 220, 130, 270, 200, 165, 235]
        for idx, x in enumerate(xs):
            sim.drop_at(x)
            _step_n(sim, 30)
            if idx == 4 and not cfg.get("pure_mode"):
                sim.use_swap()
            if idx == 7 and not cfg.get("pure_mode"):
                sim.use_shake(1)
        _step_n(sim, 120)
        return sim

    def test_same_seed_replay_verification_exact(self) -> None:
        cfg = {"diff": "normal", "container": "classic", "pure_mode": False}
        sim = self._run_sample_game("merge-test-seed-001", cfg)
        rep = export_replay(sim)
        blob = rep.encode_compact()
        dec = ReplayData.decode_compact(blob)
        self.assertIsNotNone(dec)
        res = verify_replay(make_merge_sim, dec)
        self.assertTrue(res["ok"] and res["verified"], f"verify_replay failed: {res}")
        self.assertEqual(res["replayed_score"], sim.score)
        self.assertEqual(res["replayed_hash"], sim.state_digest())

    def test_cross_process_pythonhashseed_determinism(self) -> None:
        script = (
            "from miyu.merge.merge_sim import make_merge_sim\n"
            "sim = make_merge_sim('xproc-merge-seed', {'diff': 'hard', 'container': 'boat', 'mutators': ['high_bounce']})\n"
            "for i, x in enumerate((130, 270, 195, 160, 240, 210, 145, 255)):\n"
            "    sim.drop_at(x)\n"
            "    for _ in range(26): sim.step_tick()\n"
            "sim.use_shake(-1)\n"
            "for _ in range(90): sim.step_tick()\n"
            "print(f'{sim.score}|{sim.state_digest()}|{sim.boat_tilt_idx}')\n"
        )
        outs = []
        for hseed in ("1", "42", "99991"):
            env = dict(os.environ)
            env["PYTHONHASHSEED"] = hseed
            p = subprocess.run([sys.executable, "-c", script], env=env, cwd=str(ROOT), capture_output=True, text=True, check=True)
            outs.append(p.stdout.strip())
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[1], outs[2])


class Merge30MechanicsTests(unittest.TestCase):
    def test_fever_smooth_recovery_and_grace_prevent_instakill(self) -> None:
        sim = MergeSim("fever-safe-test", diff="normal", container="classic")
        sim.fever_s = 0.05
        dy = sim.danger_y()
        b = MergeBall(200.0, dy + 20.0, 3, ball_id=99, born_tick=-200)
        sim.balls = [b]
        # Fever ends -> enters 1.2s smooth recovery, then 2.5s danger grace
        _step_n(sim, 10)
        self.assertEqual(sim.fever_s, 0.0)
        self.assertGreater(sim.fever_recover_t, 0.5)
        self.assertFalse(sim.game_over)
        # During the entire 1.2s recovery + 2.5s grace (150 ticks = 2.5s), MUST NOT insta-kill!
        _step_n(sim, 150)
        self.assertFalse(sim.game_over)
        self.assertGreater(sim.fever_grace_t, 0.0)

    def test_quotas_standard_vs_pure_and_rainbow(self) -> None:
        sim_std = MergeSim("quota-std", diff="normal", pure_mode=False)
        self.assertEqual(sim_std.hammer_left, CFG.STANDARD_QUOTAS["hammer"])
        self.assertEqual(sim_std.shake_left, CFG.STANDARD_QUOTAS["shake"])
        self.assertEqual(sim_std.swap_left, CFG.STANDARD_QUOTAS["swap"])
        self.assertEqual(sim_std.rainbow_ready, 0)

        sim_pure = MergeSim("quota-pure", diff="normal", pure_mode=True)
        self.assertEqual(sim_pure.hammer_left, 0)
        self.assertEqual(sim_pure.shake_left, 0)
        self.assertEqual(sim_pure.swap_left, 0)
        self.assertFalse(sim_pure.use_swap())

        # Test rainbow universal ball promotes any touched ball (< tier 6) by +1 tier
        sim_rb = MergeSim("rainbow-test", diff="normal")
        sim_rb.balls = [
            MergeBall(200.0, 420.0, 4, ball_id=1, born_tick=-100),
            MergeBall(205.0, 418.0, 2, ball_id=2, born_tick=-50, rainbow=True),
        ]
        _step_n(sim_rb, 4)
        self.assertEqual(len(sim_rb.balls), 1)
        self.assertEqual(sim_rb.balls[0].tier, 5)
        self.assertGreaterEqual(sim_rb.max_tier, 5)

    def test_double_capybara_cosmic_reunion(self) -> None:
        sim = MergeSim("cosmic-test", diff="normal")
        sim.balls = [
            MergeBall(190.0, 420.0, 7, ball_id=1, born_tick=-100),
            MergeBall(215.0, 420.0, 7, ball_id=2, born_tick=-100),
            MergeBall(200.0, 380.0, 0, ball_id=3, born_tick=-100),
            MergeBall(210.0, 390.0, 1, ball_id=4, born_tick=-100),
        ]
        _step_n(sim, 3)
        self.assertEqual(sim.cosmic_reunions, 1)
        self.assertGreaterEqual(sim.score, 260)
        # Small balls nearby were swept away!
        self.assertEqual(len(sim.balls), 0)

    def test_four_containers_and_boat_tilt(self) -> None:
        self.assertEqual(len(CFG.MERGE_CONTAINERS), 4)
        for c in CFG.MERGE_CONTAINERS:
            sim = MergeSim(f"cont-{c['id']}", container=c["id"])
            sim.drop_at(140)
            _step_n(sim, 45)
            sim.drop_at(140)
            _step_n(sim, 45)
            self.assertGreaterEqual(len(sim.balls), 1)
            for b in sim.balls:
                self.assertGreaterEqual(b.y, 0.0)
                self.assertLessEqual(b.y, sim.H + 10.0)
        # Specifically verify boat tilts when heavy balls sit on the right side
        boat = MergeSim("boat-tilt", container="boat")
        boat.balls = [
            MergeBall(300.0, 420.0, 5, ball_id=1, born_tick=-100),
            MergeBall(310.0, 390.0, 4, ball_id=2, born_tick=-100),
        ]
        _step_n(boat, 45)
        self.assertGreater(boat.boat_tilt_idx, 0)

    def test_timed_rush_overflow_penalizes_instead_of_gameover(self) -> None:
        sim = MergeSim("timed-test", timed_mode=True)
        # Use non-matching tiers stacked tall so top ball sits above danger_y without merging
        sim.balls = [
            MergeBall(200.0, 440.0, 6, ball_id=1, born_tick=-200),
            MergeBall(200.0, 330.0, 5, ball_id=2, born_tick=-200),
            MergeBall(200.0, 230.0, 4, ball_id=3, born_tick=-200),
            MergeBall(200.0, 145.0, 3, ball_id=4, born_tick=-200),
            MergeBall(200.0, 82.0,  2, ball_id=5, born_tick=-200),
        ]
        sim.score = 300
        _step_n(sim, 160)
        self.assertFalse(sim.game_over)
        self.assertLess(sim.score, 300)

    def test_20_puzzles_and_12_mutators_and_challenges(self) -> None:
        self.assertEqual(len(CFG.MERGE_PUZZLES), 20)
        self.assertEqual(len(CFG.MERGE_MUTATORS), 12)
        d_ch = CFG.daily_merge_challenge("2026-11-27")
        w_ch = CFG.weekly_merge_challenge("2026-W48")
        self.assertEqual(len(d_ch["mutators"]), 1)
        self.assertEqual(len(w_ch["mutators"]), 2)
        # First puzzle solvable by dropping its queue balls at center
        pz0 = MergeSim("pz-0", puzzle_idx=0)
        for _ in range(len(CFG.MERGE_PUZZLES[0]["queue"])):
            if pz0.victory:
                break
            pz0.drop_at(200)
            _step_n(pz0, 40)
        _step_n(pz0, 40)
        self.assertTrue(pz0.victory)

    def test_duel_snapshot_and_ice_injection(self) -> None:
        sim = MergeSim("duel-test", diff="normal")
        sim.drop_at(200)
        _step_n(sim, 20)
        snap = sim.duel_snapshot()
        self.assertIn("balls", snap)
        self.assertGreaterEqual(len(snap["balls"]), 1)
        before = len(sim.balls)
        self.assertTrue(sim.inject_duel_ice("小明"))
        self.assertEqual(len(sim.balls), before + 1)
        self.assertTrue(sim.balls[-1].frozen)

    def test_growth_save_compat_v2_to_v3(self) -> None:
        from miyu.fun import PetGrowth
        old_data = {"xp": 500, "merge_best": 1450, "wear": ["capy_crown"]}
        g = PetGrowth(old_data)
        self.assertEqual(g.merge_best, 1450)
        self.assertEqual(g.merge_counts, {})
        self.assertEqual(g.merge_cosmic, 0)
        self.assertEqual(g.merge_puzzles, {})
        g.merge_counts["7"] = 2
        g.merge_cosmic = 1
        g.merge_puzzles["p01"] = 3
        g.merge_achievements.add("mg_cosmic")
        d = g.to_dict()
        g2 = PetGrowth(d)
        self.assertEqual(g2.merge_counts.get("7"), 2)
        self.assertEqual(g2.merge_cosmic, 1)
        self.assertEqual(g2.merge_puzzles.get("p01"), 3)
        self.assertIn("mg_cosmic", g2.merge_achievements)


if __name__ == "__main__":
    unittest.main()
