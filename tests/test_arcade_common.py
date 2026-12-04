"""
游乐厅通用底座 arcade_common / 局域网排行同步 arcade_net 单元测试。

4.5.6 从已删除的 tests/test_td30.py 迁出（萌宠保卫战下线），回放验分改用合成大萌宠的模拟器：
  1. 严格零 Qt 依赖约束（arcade_common/*）
  2. sha256 RNG、固定步长、词条互斥、特效强度
  3. 多榜 pv=1 同步、回放验分、伪造高分识别
  4. arcade.bin 加密存储
"""
from __future__ import annotations

import ast
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
FAKEQT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fakeqt")

from miyu.arcade_common import determinism as DET  # noqa: E402
from miyu.arcade_common import leaderboard as LB  # noqa: E402
from miyu.arcade_common import mutators as MUT  # noqa: E402
from miyu.arcade_common import replay as REP  # noqa: E402
from miyu.arcade_common import vfx as VFX  # noqa: E402
from miyu.merge.merge_sim import make_merge_sim  # noqa: E402

BOARD = "daily:2026-11-27"


def _merge_run(seed: str):
    sim = make_merge_sim(seed, {"diff": "normal", "container": "classic"})
    for x in (120, 290, 200, 150, 250, 180):
        sim.drop_at(x)
        for _ in range(30):
            sim.step_tick()
    for _ in range(90):
        sim.step_tick()
    return sim


class ArcadeCommonTests(unittest.TestCase):
    def test_zero_qt_and_no_builtin_hash(self):
        """工程硬约束：arcade_common 绝不导入 PySide6 且不调用内置 hash()。"""
        for name in ("__init__.py", "determinism.py", "replay.py", "mutators.py", "leaderboard.py", "vfx.py"):
            path = os.path.join(ROOT, "miyu", "arcade_common", name)
            with open(path, encoding="utf-8") as f:
                src = f.read()
            self.assertNotIn("PySide6", src, f"{path} must not import PySide6")
            for node in ast.walk(ast.parse(src, filename=path)):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotEqual(node.func.id, "hash", f"{path} must not call builtin hash()")

    def test_rng_fixed_tick_mutators_vfx(self):
        r1 = DET.DeterministicRNG("merge", "seed-42")
        r2 = DET.DeterministicRNG("merge", "seed-42")
        self.assertEqual([r1.randint(1, 1000) for _ in range(20)], [r2.randint(1, 1000) for _ in range(20)])
        f1, f2 = r1.fork("visual"), r2.fork("visual")
        self.assertEqual([f1.random() for _ in range(10)], [f2.random() for _ in range(10)])

        runner = DET.FixedTickRunner(tick_rate=30)
        cnt = [0]
        ran, alpha = runner.advance(0.10, 2, lambda: (cnt.__setitem__(0, cnt[0] + 1) or True))
        self.assertEqual(ran, 6)  # 0.10s * 2x = 0.20s -> 6 ticks at 30Hz
        self.assertEqual(cnt[0], 6)
        self.assertTrue(0.0 <= alpha <= 1.0)

        pool = [
            MUT.MutatorSpec("m1", "低重力", "🪶", "desc", tags=("exclusive:grav",)),
            MUT.MutatorSpec("m2", "高重力", "🪨", "desc", tags=("exclusive:grav",)),
            MUT.MutatorSpec("m3", "狂风", "💨", "desc", incompatible=("m4",)),
            MUT.MutatorSpec("m4", "静风", "🍃", "desc"),
            MUT.MutatorSpec("m5", "双星", "⭐", "desc"),
        ]
        pick_a = MUT.select_mutators("merge", "2026-11-27", pool, 3)
        pick_b = MUT.select_mutators("merge", "2026-11-27", pool, 3)
        self.assertEqual([m.id for m in pick_a], [m.id for m in pick_b])
        ids = {m.id for m in pick_a}
        self.assertFalse({"m1", "m2"}.issubset(ids))
        self.assertFalse({"m3", "m4"}.issubset(ids))

        class _W:
            fun = {}

        w = _W()
        self.assertEqual(VFX.get_vfx_level(w), "full")
        VFX.set_vfx_level(w, "off")
        self.assertFalse(VFX.vfx_budget(w)["damage_nums"])
        self.assertFalse(VFX.vfx_budget(w)["shake"])
        VFX.set_vfx_level(w, "simple")
        self.assertTrue(VFX.vfx_budget(w)["damage_nums"])
        self.assertFalse(VFX.vfx_budget(w)["confetti"])

    def test_leaderboard_sync_and_replay_verification(self):
        sim = _merge_run("lb-seed")
        blob = REP.export_replay(sim).encode_compact()
        store = LB.ArcadeLeaderboardStore()
        payload = store.make_sync_payload("merge", BOARD, {
            "peer_id": "p1", "nick": "测试员", "score": sim.score, "replay": blob,
        })
        self.assertTrue(store.merge_sync_payload(payload))
        self.assertEqual(store.ranked_rows("merge", BOARD)[0]["verified"], "pending")
        self.assertFalse(store.merge_sync_payload(dict(payload, pv=99)))
        self.assertEqual(store.verify_board("merge", BOARD, make_merge_sim), 1)
        self.assertEqual(store.ranked_rows("merge", BOARD)[0]["verified"], "verified")


class ArcadeNetTests(unittest.TestCase):
    def setUp(self):
        if FAKEQT not in sys.path:
            sys.path.insert(0, FAKEQT)

    def _wins(self):
        from miyu.window.arcade_net import ArcadeNetMixin

        class _FakeCore:
            def __init__(self):
                self.sent = []

            def send_event(self, scope, peer, ev, data):
                self.sent.append((scope, peer, ev, data))
                return True

        class _FakeStore:
            def __init__(self, data):
                self.data = data
                self.saved = None

            def load_arcade(self):
                return self.data

            def save_arcade(self, d):
                self.saved = d

        class _FakeWin(ArcadeNetMixin):
            def __init__(self, pid, nick, data=None):
                self.store = _FakeStore(data or {})
                self.me = {"id": pid, "nick": nick}
                self.peers = {}
                self.core = _FakeCore()
                self._init_arcade()

        return _FakeWin

    def test_arcade_storage_encryption(self):
        from miyu import storage
        with tempfile.TemporaryDirectory() as tmp:
            st = storage.AccountStore(folder=tmp, stickers_folder=os.path.join(tmp, "stk"))
            st.save_arcade({"pv": 1, "boards": {"merge": {"endless": {"p1": {"peer_id": "p1", "score": 999}}}}})
            self.assertEqual(st.load_arcade()["boards"]["merge"]["endless"]["p1"]["score"], 999)
            st.set_password("secret-pass")
            self.assertEqual(st.load_arcade()["boards"]["merge"]["endless"]["p1"]["score"], 999)
            st.wipe()
            self.assertFalse(os.path.exists(os.path.join(tmp, storage.ARCADE_FILE)))

    def test_pv1_sync_verify_and_tamper_detection(self):
        W = self._wins()
        w_a, w_b = W("peerA", "甲"), W("peerB", "乙")
        w_a.peers = {"peerB": {"nick": "乙", "online": True}}
        w_b.peers = {"peerA": {"nick": "甲", "online": True}}
        sim = _merge_run("net-seed")
        blob = REP.export_replay(sim).encode_compact()
        self.assertTrue(w_a.submit_arcade_score("merge", BOARD, sim.score, detail="test", replay_blob=blob))
        self.assertEqual(len(w_a.core.sent), 1)
        _sc, _peer, ev_name, payload = w_a.core.sent[0]
        self.assertEqual(ev_name, "ac_lb_sub")
        self.assertEqual(payload["pv"], 1)

        w_b._ev_arcade({"peer": "peerA"}, ev_name, payload)
        rows = w_b.arcade_board_rows("merge", BOARD)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["verified"], "pending")
        self.assertEqual(w_b.verify_arcade_board("merge", BOARD), 1)
        self.assertEqual(w_b.arcade_board_rows("merge", BOARD)[0]["verified"], "verified")

        tampered = dict(payload, entry=dict(payload["entry"], peer_id="cheater", score=sim.score + 50000))
        w_b._ev_arcade({"peer": "cheater"}, "ac_lb_sub", tampered)
        w_b.verify_arcade_board("merge", BOARD)
        by_id = {r["peer_id"]: r for r in w_b.arcade_board_rows("merge", BOARD)}
        self.assertEqual(by_id["cheater"]["verified"], "failed")

    def test_retired_games_purged_and_dropped(self):
        """4.5.6：本地缓存里的 td / pvz 榜单启动即清掉；好友发来的 td / pvz 榜单直接丢弃、不报错；也不再发出去。"""
        W = self._wins()
        old = {"pv": 1, "boards": {
            "td": {"endless": {"p1": {"peer_id": "p1", "score": 999}}},
            "pvz": {"endless": {"p1": {"peer_id": "p1", "score": 888}}},
            "merge": {"endless": {"p1": {"peer_id": "p1", "score": 777}}},
        }}
        w = W("peerB", "乙", old)
        self.assertNotIn("td", w.arcade_lb.boards)
        self.assertNotIn("pvz", w.arcade_lb.boards)
        self.assertIn("merge", w.arcade_lb.boards)
        self.assertTrue(w._arcade_dirty)

        entry = {"peer_id": "peerA", "nick": "甲", "score": 123, "replay": ""}
        for g in ("td", "pvz"):
            sub = {"pv": 1, "game": g, "board": "endless", "entry": dict(entry)}
            w._ev_arcade({"peer": "peerA"}, "ac_lb_sub", sub)
            w._ev_arcade({"peer": "peerA"}, "ac_lb_sync", {"pv": 1, "items": [sub]})
            self.assertNotIn(g, w.arcade_lb.boards)

        w.arcade_lb.boards["td"] = {"endless": {"x": {"peer_id": "x", "score": 1, "ts": 1}}}
        self.assertFalse(any(it["game"] == "td" for it in w._collect_sync_items()))


if __name__ == "__main__":
    unittest.main()
