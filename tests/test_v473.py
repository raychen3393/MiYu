"""4.7.3 专项测试:
  · 6 人局:35 张牌堆(5~6 人)、规则版本 5、2~4 人局完全不变、6 人局核对牌序通过、机器人按 35 张算概率
  · 淘汰动作 / 空枪庆祝编号:每台电脑算出来一样、稀有礼花约 5%、局面里带 ds / ss
  · 遗言:只有被打中出局的人能留、每局一次、结束以后也能留、字幕和 3D 网页的指令
  · 💀 最搞笑出局:稀有礼花才算,结算颁奖 + 可佩戴称号
  · 3D 前端:fx.js 的 8 种动作、第一人称效果、慢镜头黑边、遗言面板、6 人座位
  · 联机:旧版本坐不了第 5、6 个座位;有旧版本的人在,这桌最多 4 人;6 人桌(2 人 + 4 机器人)打完核对通过
"""
from __future__ import annotations

import os
import sys
import time
import unittest
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "fakeqt"))
sys.path.insert(0, ROOT)

from miyu import fun                      # noqa: E402
from miyu import titles as TT             # noqa: E402
from miyu.liar import bots as BOTS        # noqa: E402
from miyu.liar import canvas3d as C3      # noqa: E402
from miyu.liar import client as LC        # noqa: E402
from miyu.liar import rank as RK          # noqa: E402
from miyu.liar import rules as R          # noqa: E402


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def roster(n: int) -> list[dict]:
    return [{"id": f"p{i}", "nick": f"玩家{i}"} for i in range(n)]


def play_out(g, clients=None, *, step=25.0, seed=1):
    """快进打完一局:所有人超时托管(有牌出 1 张,没牌喊骗子)。"""
    now = 0.0
    for _ in range(6000):
        if g.over:
            break
        for p, cl in (clients or {}).items():
            cl.apply_state(g.state_for(p, now), now)
        now += step
        g.tick(now)
    for p, cl in (clients or {}).items():
        cl.apply_state(g.state_for(p, now), now)
    return now


class V473DeckTests(unittest.TestCase):
    def test_big_deck_and_versions(self):
        self.assertEqual((R.MIN_PLAYERS, R.MAX_PLAYERS, R.BASE_SEATS), (2, 6, 4))
        self.assertEqual(R.RULE_VERSION, 5)
        self.assertEqual(len(R.BIG_DECK), 35)
        self.assertEqual(Counter(R.BIG_DECK), Counter({"K": 8, "Q": 8, "A": 8, "T": 8, "J": 3}))
        # 桌牌 + 王的比例和 26 张时差不多
        self.assertAlmostEqual((8 + 3) / 35, (6 + 2) / 26, delta=0.01)
        self.assertEqual(R.rule_version_for({}, 4), 2)
        self.assertEqual(R.rule_version_for({}, 5), 5)
        self.assertEqual(R.rule_version_for({"devil": True}, 6), 5)
        self.assertEqual(R.version_text(5), "4.7.3")
        g6 = R.Game(roster(6), {}, seed=7)
        self.assertTrue(g6.big)
        self.assertEqual(g6.rv, 5)
        self.assertTrue(all(len(h) == 5 for h in g6.hands.values()))
        used = Counter(c for h in g6.hands.values() for c in h)
        self.assertFalse(used - Counter(R.BIG_DECK))
        g4 = R.Game(roster(4), {}, seed=7)
        self.assertFalse(g4.big)
        self.assertEqual(g4.rv, 2)
        with self.assertRaises(ValueError):
            R.Game(roster(7), {})

    def test_small_games_unchanged(self):
        for seed in range(80):
            sh = "%032x" % (seed * 31337 + 5)
            order = ["a", "b", "c", "d"]
            self.assertEqual(R.deal_round(sh, 1, order, 5), R.deal_round(sh, 1, order, 4))
            self.assertEqual(R.deal_round(sh, 1, order, 5, big=False), R.deal_round(sh, 1, order, 2))
            # 旧规则版本不会用大牌堆
            self.assertEqual(R.deal_round(sh, 1, order, 4, big=True), R.deal_round(sh, 1, order, 4))

    def test_big_deck_counts_in_later_rounds(self):
        """开局 6 人、后面只剩 2 人:整局都用 35 张。"""
        for seed in range(300):
            h, _t = R.deal_round("%032x" % seed, 5, ["a", "b"], 5, big=True)
            self.assertFalse(Counter(c for x in h.values() for c in x) - Counter(R.BIG_DECK))
            h2, _t = R.deal_round("%032x" % seed, 5, ["a", "b"], 5, big=False)
            self.assertFalse(Counter(c for x in h2.values() for c in x) - Counter(R.DECK))
        six = [f"p{i}" for i in range(6)]
        three_jokers = sum(sum(c == "J" for x in R.deal_round("%032x" % s, 1, six, 5, big=True)[0].values() for c in x) == 3
                           for s in range(60))
        self.assertGreater(three_jokers, 10)                                     # 只有 35 张的牌堆才有 3 张王

    def test_six_player_games_verify(self):
        for i, s in enumerate(({}, {"devil": True}, {"gt": True}, {"devil": True, "gt": True})):
            g = R.Game(roster(6), dict(s, think=20), seed=1000 + i, now=0.0)
            cl = {p: LC.LiarClient(g.start_info_for(p), p, "p0", 0.0) for p in ("p0", "p3")}
            self.assertTrue(all(c.big for c in cl.values()))
            play_out(g, cl)
            self.assertTrue(g.over, s)
            for c in cl.values():
                self.assertIs(c.verified, True, s)

    def test_bot_uses_big_deck(self):
        b = BOTS.LiarBot("bot:x", "hard", seed=1)
        view = {"t": "K", "rd": 1, "cards": {"p1": 3}}
        b.big = False
        p_small = b.p_truth(view, ["Q", "Q", "A", "T", "T"], {"by": "p1", "n": 2})
        b.big = True
        p_big = b.p_truth(view, ["Q", "Q", "A", "T", "T"], {"by": "p1", "n": 2})
        self.assertTrue(0 <= p_small <= 1 and 0 <= p_big <= 1)
        self.assertNotEqual(p_small, p_big)


class V473StyleTests(unittest.TestCase):
    def test_styles_deterministic_and_rare_rate(self):
        self.assertEqual(R.death_style("g", 3, "p1"), R.death_style("g", 3, "p1"))
        cnt = Counter(R.death_style("%012x" % i, i % 9 + 1, f"p{i % 6}") for i in range(20000))
        self.assertEqual(set(cnt), set(range(8)))
        rare = cnt[R.RARE_DEATH] / 20000
        self.assertGreater(rare, 0.035)
        self.assertLess(rare, 0.065)
        for k in range(7):
            self.assertGreater(cnt[k], 2000)                                    # 普通动作大致平均
        self.assertEqual({R.survive_style("g", 1, "p", n) for n in range(1, 7)} <= set(range(4)), True)

    def test_scene_state_carries_styles(self):
        g = R.Game(roster(3), {"think": 20}, seed=99, now=0.0)
        cl = LC.LiarClient(g.start_info_for("p0"), "p0", "p0", 0.0)
        now = 0.0
        seen = False
        for _ in range(3000):
            if g.over:
                break
            cl.apply_state(g.state_for("p0", now), now)
            if cl.phase == "drink":
                st = C3.liar_scene_state(cl, now)
                for x in st["drink"]["shots"]:
                    self.assertEqual(x["ds"], R.death_style(cl.gid, cl.round, x["who"]))
                    self.assertEqual(x["ss"], R.survive_style(cl.gid, cl.round, x["who"], x["n"]))
                    seen = True
            now += 7.0
            g.tick(now)
        self.assertTrue(seen)


class V473LastWordTests(unittest.TestCase):
    def test_lastword_rules(self):
        g = R.Game(roster(2), {"think": 20}, seed=5, now=0.0)
        self.assertEqual(g.start_info_for("p0")["lw"], 1)
        self.assertEqual(g.act("p0", "lastword", {"w": 0}, 1.0), "还没出局")
        play_out(g)
        self.assertTrue(g.over)
        loser = next(p for p in g.seats if p != g.winner)
        self.assertEqual(g.act(g.winner, "lastword", {"w": 0}, 1.0), "还没出局")
        self.assertEqual(g.act(loser, "lastword", {"w": 99}, 1.0), "没有这句遗言")
        self.assertIsNone(g.act(loser, "lastword", {"w": 2}, 1.0))                # 结束以后也能留
        self.assertEqual(g.act(loser, "lastword", {"w": 3}, 1.0), "遗言只能留一次")
        self.assertEqual(g.act(loser, "emote", {"e": 0}, 1.0), "不在游戏中")      # 其它操作结束后照样不行
        st = g.state_for(g.winner, 999.0)
        self.assertEqual(st["lw"], [{"by": loser, "w": 2, "n": 1}])
        cl = LC.LiarClient(g.start_info_for(loser), loser, "p0", 0.0)
        cl.apply_state(g.state_for(loser, 999.0), 999.0)
        self.assertEqual(cl.lastwords[0]["w"], 2)
        self.assertFalse(cl.can_lastword(999.0))                                   # 留过了
        sc = C3.liar_scene_state(cl, 999.0)
        self.assertEqual(sc["lw"][0]["text"], R.LAST_WORDS[2])
        self.assertEqual(sc["lwLines"], list(R.LAST_WORDS))
        self.assertFalse(sc["lwCan"])
        self.assertEqual(C3.parse_liar_bridge('LIAR3D:{"t":"lastword","w":3}'), {"t": "lastword", "w": 3})
        self.assertIsNone(C3.parse_liar_bridge('LIAR3D:{"t":"lastword","w":8}'))
        self.assertIsNone(C3.parse_liar_bridge('LIAR3D:{"t":"lastword","w":"1"}'))

    def test_can_lastword_waits_for_gunshot(self):
        g = R.Game(roster(3), {"think": 20}, seed=77, now=0.0)
        me = None
        cl = {p: LC.LiarClient(g.start_info_for(p), p, "p0", 0.0) for p in g.seats}
        now = 0.0
        checked = False
        for _ in range(4000):
            if g.over:
                break
            for p, c in cl.items():
                c.apply_state(g.state_for(p, now), now)
            if g.phase == "drink":
                for x in cl["p0"].shots():
                    if x["chili"]:
                        me = x["who"]
                        c = cl[me]
                        self.assertFalse(c.can_lastword(c.recv_at + 0.1))           # 枪还没响:不能留(不剧透)
                        self.assertTrue(c.can_lastword(c.recv_at + R.SHOT_AT + R.SHOT_GAP * 3))
                        checked = True
            now += 6.0
            g.tick(now)
            if checked:
                break
        self.assertTrue(checked)

    def test_old_host_has_no_lastwords(self):
        g = R.Game(roster(2), {}, seed=3)
        info = {k: v for k, v in g.start_info_for("p0").items() if k != "lw"}
        cl = LC.LiarClient(info, "p0", "p0")
        self.assertFalse(cl.lw_cap)
        self.assertFalse(cl.can_lastword(0.0))


class V473FunnyAwardTests(unittest.TestCase):
    def test_funny_award_and_title(self):
        self.assertIn("funny", R.STAT_KEYS)
        aw = R.awards_from_stats({"a": {"funny": 1}, "b": {"funny": 0}}, ["a", "b"])
        self.assertEqual([(x["k"], x["ico"], x["title"], x["who"]) for x in aw], [("funny", "💀", "最搞笑出局", ["a"])])
        # 房主结算:稀有礼花出局才 +1
        hit = 0
        for seed in range(120):
            g = R.Game(roster(4), {"think": 20}, seed=seed, now=0.0)
            play_out(g)
            for o in g.out:
                if o["why"] == "chili":
                    rare = R.death_style(g.gid, o["r"], o["id"]) == R.RARE_DEATH
                    self.assertEqual(g.stats[o["id"]]["funny"], 1 if rare else 0)
                    hit += rare
        self.assertGreater(hit, 0)
        gr = fun.PetGrowth({})
        self.assertIn("t_funny", gr.liar_stats)
        gr.record_liar(win=False, vs_humans=True, titles=["funny"])
        self.assertEqual(gr.liar_stats["t_funny"], 1)
        rows = dict(TT.owned(gr))["🍺 萌宠骗子酒馆"]
        self.assertIn(("liar:award:funny", "💀最搞笑出局"), [(k, t) for k, t, _d in rows])

    def test_rank_card_caps_player_count(self):
        from miyu import crypto as C
        ident = C.Identity()
        g = fun.PetGrowth({})
        g.record_liar(win=True, vs_humans=True, gid="g6", players=6, winner="me", week=RK.week_key())
        self.assertEqual(g.liar_recent[-1]["n"], 6)
        card = RK.make_card(ident.pub.hex(), "x", "cat", "p", False, g.liar_stats, g.liar_week, g.liar_recent)
        self.assertEqual(card["rc"][-1][2], 4)                                     # 旧版本只认 2~4
        self.assertIsNotNone(RK.clean_card(RK.sign_card(card, ident)))


class V473FrontendStaticTests(unittest.TestCase):
    def test_fx_and_embed(self):
        fx = _read("web", "farm3d", "src", "liar3d", "fx.js")
        for name in ("辣到喷火", "转圈晕倒", "连人带椅后翻", "灵魂出窍", "举白旗", "当场睡着", "软成面条", "礼花炸裂"):
            self.assertIn(name, fx)
        for fn in ("export function startDeath", "export function startSurvive", "export function resetFx",
                   "export function applyFx", "export function deathDuration"):
            self.assertIn(fn, fx)
        for bad in ("PointLight", "SpotLight", "DirectionalLight", "OrbitControls", "http://", "https://"):
            self.assertNotIn(bad, fx)
        ch = _read("web", "farm3d", "src", "liar3d", "characters.js")
        self.assertIn("applyFx(char, t, dt, { alive, rouletteState })", ch)
        self.assertIn("root.rotation.order = 'YXZ'", ch)
        js = _read("web", "farm3d", "src", "liar3d", "embed.js")
        for s in ("startDeath(shotSeat.char, cur.ds, t)", "startSurvive(shotSeat.char, cur.ss)", "showFpDeath(cur.ds)",
                  "closeup = { who: cur.who", "send({ t: 'lastword', w: i })", "syncLastWords(st, prev)",
                  "nOpponents === 5", "slice(0, 6)", "seenLwN = 0;"):
            self.assertIn(s, js)
        self.assertIn("partyPop", _read("web", "farm3d", "src", "liar3d", "sfx.js"))
        html = _read("assets", "liar3d", "index.html")
        for i in ('id="fpDeath"', 'id="letterbox"', 'id="lwPick"', 'id="lwSub"'):
            self.assertIn(i, html)
        self.assertNotIn("backdrop-filter:blur", html.replace(" ", ""))

    def test_python_ui_wiring(self):
        win = _read("miyu", "liar", "window.py")
        self.assertIn("self.lw_btn", win)
        self.assertIn("i // 3, i % 3", win)
        self.assertIn("lastword_requested", _read("miyu", "liar", "canvas3d.py"))
        from miyu import changelog
        entry = next(e for e in changelog.CHANGELOG if e[0] == "4.7.3")
        self.assertTrue(any("6 人" in x for x in entry[2]))
        self.assertTrue(any("淘汰动作" in x for x in entry[2]))
        self.assertTrue(any("遗言" in x for x in entry[2]))


class V473NetTests(unittest.TestCase):
    """甲开房;旧版丙(装成 rv=4)坐不了第 5 个座位;有丙在时这桌最多 4 人;甲 + 乙 + 4 个机器人打满 6 人局。"""

    @classmethod
    def setUpClass(cls):
        from tests.test_gui_logic import BASE, Harness, pump_until
        from miyu.window import liar as L
        cls.pump_until = staticmethod(pump_until)
        cls.L = L
        cls._ask = L.ask
        L.ask = lambda *a, **k: True
        ports = [BASE + 113, BASE + 114, BASE + 115]
        mk = lambda i: [("127.0.0.1", p) for j, p in enumerate(ports) if j != i]  # noqa: E731
        cls.hs = [Harness(n, ports[i], mk(i)) for i, n in enumerate(("六人甲", "六人乙", "旧版丙"))]
        assert pump_until(cls.hs, lambda: all(len([p for p in h.win.peers.values() if p.get("online")]) >= 2
                                              for h in cls.hs), timeout=40), "三个节点没连上"

    @classmethod
    def tearDownClass(cls):
        cls.L.ask = cls._ask
        for h in cls.hs:
            h.core.stop()

    def test_1_old_member_caps_room_at_four(self):
        A, _b, Cc = self.hs
        self.assertTrue(A.win.lr_create_room("有旧版的桌"))
        rid = A.win.lr_room["id"]
        Cc.win._lr_send(A.id, "lr_join", {"id": rid, "pet": {}, "rv": 4})
        self.assertTrue(self.pump_until(self.hs, lambda: len(A.win.lr_room["members"]) == 2))
        self.assertTrue(A.win.lr_add_bot("easy"))
        self.assertTrue(A.win.lr_add_bot("easy"))
        self.assertFalse(A.win.lr_add_bot("easy"))                                  # 有旧版本在:最多 4 人
        self.assertEqual(len(A.win.lr_room["members"]), 4)
        A.win.lr_leave_room(quiet=True)
        self.pump_until(self.hs, lambda: False, timeout=0.5)

    def test_2_six_seat_game(self):
        A, Bh, Cc = self.hs
        Cc.win.lr_room = None
        self.assertTrue(A.win.lr_create_room("六人桌"))
        rid = A.win.lr_room["id"]
        for _ in range(3):
            self.assertTrue(A.win.lr_add_bot("easy"))
        # 已经 4 人:旧版本(rv=4)坐不了第 5 个座位
        Cc.win._lr_send(A.id, "lr_join", {"id": rid, "pet": {}, "rv": 4})
        self.pump_until(self.hs, lambda: False, timeout=0.6)
        self.assertNotIn(Cc.id, [m["id"] for m in A.win.lr_room["members"]])
        self.assertTrue(self.pump_until(self.hs, lambda: rid in Bh.win.lr_rooms))
        Bh.win.lr_join(rid)
        self.assertTrue(self.pump_until(self.hs, lambda: len(A.win.lr_room["members"]) == 5))
        self.assertTrue(A.win.lr_add_bot("normal"))
        self.assertFalse(A.win.lr_add_bot("normal"))                                # 6 人满了
        self.assertTrue(A.win.lr_start())
        g = A.win.lr_game
        self.assertTrue(g.big)
        self.assertEqual(len(g.seats), 6)
        self.assertTrue(all(b.big for b in A.win._lr_bots.values()))
        for bot in A.win._lr_bots.values():
            bot.rng.uniform = lambda a, b: 0.0
        self.assertTrue(self.pump_until(self.hs, lambda: Bh.win.lr_client is not None and Bh.win.lr_client.states >= 1))
        self.assertTrue(Bh.win.lr_client.big)
        # 旧版本想观战 6 人局:被拒
        Cc.win._lr_send(A.id, "lr_watch", {"id": rid, "rv": 4})
        self.pump_until(self.hs, lambda: False, timeout=0.5)
        self.assertNotIn(Cc.id, A.win.lr_room.get("watchers") or {})
        st = C3.liar_scene_state(Bh.win.lr_client, time.monotonic())
        self.assertEqual(len(st["seats"]), 6)
        for _ in range(8000):
            if g.over:
                break
            if g.phase in ("reveal", "drink", "play"):
                g.phase_end = 0
            A.win._lr_host_step()
            self.pump_until(self.hs, lambda: False, timeout=0.005)
        self.assertTrue(g.over)
        self.assertTrue(self.pump_until(self.hs, lambda: Bh.win.lr_client.over is not None))
        self.assertIs(Bh.win.lr_client.verified, True)
        # 出局的人留遗言(如果乙是被打中出局的)
        c = Bh.win.lr_client
        if any(o["id"] == Bh.id and o["why"] == "chili" for o in c.out):
            Bh.win.lr_lastword(1)
            self.assertTrue(self.pump_until(self.hs, lambda: any(x["by"] == Bh.id for x in g.lastwords), timeout=5))
        for h in self.hs:
            if h.win.lr_room is not None:
                h.win.lr_leave_room(quiet=True)


if __name__ == "__main__":
    unittest.main()
