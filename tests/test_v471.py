"""4.7.1 萌宠骗子酒馆排行榜与段位专项测试:
  · 段位:定级赛、五档门槛;名次(赢家第一、按出局倒序);多人 Elo(零和、爆冷多加、单局封顶)
  · 名片:签名往返、篡改 / 冒名、数字合理性、比手上旧的不收;和自己亲眼见过的局对不上 → 可疑、不排名
  · 六个榜单:胜场 / 胜率(满 10 局) / 骗术 / 火眼 / 命硬 / 本周(跨周清零),同分并列
  · 战绩存档:真人局累计各项次数、积分、本周、最近 30 局;人机局不动段位;坏数据回落
  · 联机:两个真人 + 1 个机器人打完一局 → 双方积分一正一负、互发名片、榜单有两人、上线转发、伪造被识破
"""
from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "fakeqt"))
sys.path.insert(0, ROOT)

from miyu import crypto as C             # noqa: E402
from miyu import fun                     # noqa: E402
from miyu.liar import rank as RK         # noqa: E402

NOW = 1_790_000_100_000
WK = "2026-W50"


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def stats(**kw) -> dict:
    base = {"games": 12, "wins": 5, "n_bluffs": 9, "n_calls_ok": 4, "n_calls_bad": 2, "n_dodges": 6, "n_devils": 1,
            "rating": 1080, "wk_games": 3, "wk_wins": 2}
    base.update(kw)
    return base


def card(ident, ts=NOW - 1000, wk=WK, recent=None, nick="小明", hat=False, **kw) -> dict:
    c = RK.make_card(ident.pub.hex(), nick, "cat", "团团", hat, stats(**kw), wk, recent or [], ts_ms=ts)
    c["wk"] = wk                    # make_card 用本机当前周;测试固定一个周编号
    if wk != RK.week_key():
        st = stats(**kw)
        c["wg"], c["ww"] = st["wk_games"], st["wk_wins"]
    return RK.sign_card(c, ident)


class V471TierEloTests(unittest.TestCase):
    def test_tiers(self):
        self.assertFalse(RK.tier_of(1400, 4)["placed"])
        self.assertIn("定级中 4/5", RK.tier_of(1400, 4)["name"])
        cases = {900: "青铜骗子", 949: "青铜骗子", 950: "白银老千", 1049: "白银老千", 1050: "黄金老狐狸",
                 1150: "钻石赌神", 1249: "钻石赌神", 1250: "酒馆之王", 3000: "酒馆之王", 0: "青铜骗子"}
        for r, name in cases.items():
            self.assertEqual(RK.tier_of(r, 5)["name"], name, r)
            self.assertTrue(RK.tier_of(r, 5)["placed"])

    def test_placement(self):
        seats = ["a", "b", "c", "d"]
        out = [{"id": "c", "r": 1, "why": "chili"}, {"id": "a", "r": 3, "why": "chili"}, {"id": "d", "r": 4, "why": "left"}]
        self.assertEqual(RK.placement("b", out, seats), ["b", "d", "a", "c"])
        # 机器人不在 seats 里:直接跳过;没有赢家时按出局倒序
        self.assertEqual(RK.placement(None, out, ["a", "c"]), ["a", "c"])
        self.assertEqual(RK.placement("bot:x", [], ["a", "c"]), ["a", "c"])

    def test_elo_zero_sum_and_upsets(self):
        order = ["a", "b", "c", "d"]
        eq = {p: 1000 for p in order}
        ds = [RK.elo_delta(p, order, eq) for p in order]
        self.assertEqual(ds, [16, 5, -5, -16])
        self.assertEqual(sum(ds), 0)
        self.assertEqual([RK.elo_delta(p, ["a", "b"], {}) for p in "ab"], [16, -16])
        upset = {"a": 900, "b": 1300}
        self.assertGreater(RK.elo_delta("a", ["a", "b"], upset), 16)            # 爆冷多加
        self.assertLess(RK.elo_delta("a", ["b", "a"], upset), 16)
        self.assertGreater(RK.elo_delta("a", ["b", "a"], upset), -16)            # 输给强手少扣
        self.assertLessEqual(RK.elo_delta("a", ["a", "b"], {"a": 0, "b": 4000}), RK.MAX_STEP)
        self.assertEqual(RK.elo_delta("x", ["a", "b"], eq), 0)
        self.assertEqual(RK.elo_delta("a", ["a"], eq), 0)


class V471CardTests(unittest.TestCase):
    def test_sign_verify_tamper(self):
        a, b = C.Identity(), C.Identity()
        c = card(a, hat=True)
        got = RK.clean_card(c, NOW)
        self.assertIsNotNone(got)
        self.assertEqual((got["g"], got["w"], got["bl"], got["r"], got["hat"]), (12, 5, 9, 1080, True))
        self.assertIsNone(RK.clean_card(dict(c, w=6), NOW))                     # 改了数字验签失败
        forged = RK.sign_card(dict(c, w=6), b)                                  # 别人签的冒充 a
        self.assertIsNone(RK.clean_card(forged, NOW))
        self.assertIsNone(RK.clean_card(dict(c, ts=NOW + 3_600_000), NOW))
        self.assertIsNone(RK.clean_card(dict(c, v=2), NOW))
        self.assertIsNone(RK.clean_card("x", NOW))
        self.assertIsNone(RK.clean_card({k: v for k, v in c.items() if k != "rc"}, NOW))

    def test_plausibility(self):
        a = C.Identity()
        bad = [dict(wins=13), dict(rating=1500, games=2, wins=1, wk_games=1, wk_wins=1),   # 积分涨得比局数允许的多
               dict(n_bluffs=12 * 40 + 1), dict(wk_games=2, wk_wins=3)]
        for kw in bad:
            c = RK.make_card(a.pub.hex(), "x", "cat", "p", False, stats(**kw), WK, [], ts_ms=NOW - 5)
            # make_card 会把胜场 / 本周夹到合理范围;这里直接改字段再签名,模拟改过的软件
            raw = dict(c, **{"w": stats(**kw)["wins"], "ww": stats(**kw)["wk_wins"], "wg": stats(**kw)["wk_games"]})
            self.assertIsNone(RK.clean_card(RK.sign_card(raw, a), NOW), kw)
        rc_bad = RK.sign_card(dict(card(a), rc=[["g1", 2, 2]]), a)
        self.assertIsNone(RK.clean_card(rc_bad, NOW))
        rc_bad = RK.sign_card(dict(card(a), rc=[["g1", 1, 7]]), a)
        self.assertIsNone(RK.clean_card(rc_bad, NOW))
        self.assertIsNotNone(RK.clean_card(card(a, recent=[{"g": "g1", "w": 1, "n": 3}]), NOW))

    def test_make_card_clamps_and_week_reset(self):
        a = C.Identity()
        c = RK.make_card(a.pub.hex(), "名" * 40, "dragon??", "宠" * 20, 1, stats(wins=99, wk_wins=9), "1999-W01",
                         [{"g": "x", "w": True, "n": 9}, {"bad": 1}], ts_ms=NOW)
        self.assertEqual(len(c["n"]), 24)
        self.assertEqual(c["sp"], "cat")
        self.assertEqual(c["w"], 12)                                            # 胜场不超过局数
        self.assertEqual((c["wg"], c["ww"]), (0, 0))                            # 不是这周的本周战绩清零
        self.assertEqual(c["wk"], RK.week_key())
        self.assertEqual(c["rc"], [["x", 1, 4]])                               # 4.7.3:几人局封顶写 4(兼容旧版本)
        self.assertIsNone(RK.clean_card(RK.sign_card(dict(c, rc=[["x", 1, 9]]), a), NOW))   # 9 人局不可能 → 收不下
        ok = RK.make_card(a.pub.hex(), "x", "cat", "p", True, stats(), RK.week_key(), [{"g": "x", "w": 1, "n": 4}])
        self.assertIsNotNone(RK.clean_card(RK.sign_card(ok, a)))

    def test_accept_newer_suspicious_and_witness(self):
        a, b = C.Identity(), C.Identity()
        cards, flags = {}, {}
        self.assertIsNotNone(RK.accept(cards, flags, card(a, ts=NOW - 9000), NOW))
        self.assertIsNone(RK.accept(cards, flags, card(a, ts=NOW - 9500), NOW))     # 旧的不收
        # 一局之间胜场多涨了 → 可疑
        jump = card(a, ts=NOW - 8000, games=13, wins=8)
        self.assertIsNotNone(RK.accept(cards, flags, jump, NOW))
        self.assertTrue(flags.get(a.pub.hex()))
        self.assertEqual(RK.standings(cards, "wins", flags=flags), [])               # 可疑的不排名
        ok = card(a, ts=NOW - 7000, games=14, wins=8)
        RK.accept(cards, flags, ok, NOW)
        self.assertFalse(flags.get(a.pub.hex()))
        # 重装 / 存档丢了:数字变小,不算可疑
        reset = card(a, ts=NOW - 6000, games=1, wins=0, n_bluffs=0, n_calls_ok=0, n_calls_bad=0, n_dodges=0,
                     n_devils=0, rating=1016, wk_games=1, wk_wins=0)
        self.assertIsNotNone(RK.accept(cards, flags, reset, NOW))
        self.assertFalse(flags.get(a.pub.hex()))
        burst = card(a, ts=NOW - 5000, games=2, wins=0, n_bluffs=60, n_calls_ok=0, n_calls_bad=0, n_dodges=0,
                     n_devils=0, rating=1000, wk_games=2, wk_wins=0)
        RK.accept(cards, flags, burst, NOW)
        self.assertTrue(flags.get(a.pub.hex()))                                    # 一局骗过去 60 次
        RK.accept(cards, flags, ok_after := card(a, ts=NOW - 4000, games=3, wins=1, n_bluffs=61, n_calls_ok=0,
                                                n_calls_bad=0, n_dodges=0, n_devils=0, rating=1016,
                                                wk_games=3, wk_wins=1), NOW)
        self.assertIsNotNone(ok_after)
        self.assertFalse(flags.get(a.pub.hex()))
        # 我亲眼见过 g1 是 a 赢的;b 的名片说 g1 是 b 赢的 → 可疑
        witness = {"g1": a.pub.hex(), "g2": b.pub.hex()}
        lie = card(b, recent=[{"g": "g1", "w": 1, "n": 2}])
        RK.accept(cards, flags, lie, NOW, witness=witness)
        self.assertTrue(flags.get(b.pub.hex()))
        honest = card(b, ts=NOW - 500, recent=[{"g": "g1", "w": 0, "n": 2}, {"g": "g2", "w": 1, "n": 2},
                                               {"g": "zz", "w": 1, "n": 4}])
        RK.accept(cards, flags, honest, NOW, witness=witness)
        self.assertFalse(flags.get(b.pub.hex()))
        self.assertTrue(RK.contradicts(dict(honest, id="someone-else"), witness))


class V471BoardTests(unittest.TestCase):
    def setUp(self):
        self.ids = [C.Identity() for _ in range(4)]
        wk = RK.week_key()
        specs = [dict(games=20, wins=9, n_bluffs=30, n_calls_ok=2, n_dodges=0, rating=1130, wk_games=4, wk_wins=3),
                 dict(games=8, wins=7, n_bluffs=3, n_calls_ok=11, n_dodges=5, rating=1110, wk_games=0, wk_wins=0),
                 dict(games=10, wins=5, n_bluffs=0, n_calls_ok=0, n_dodges=5, rating=1050, wk_games=2, wk_wins=1),
                 dict(games=30, wins=9, n_bluffs=12, n_calls_ok=11, n_dodges=1, rating=990, wk_games=1, wk_wins=1)]
        self.cards = {}
        for i, sp in zip(self.ids, specs):
            c = RK.make_card(i.pub.hex(), f"p{len(self.cards)}", "cat", "p", False, stats(**sp), wk, [])
            self.cards[c["id"]] = RK.clean_card(RK.sign_card(c, i))
        self.p = [i.pub.hex() for i in self.ids]

    def names(self, kind, **kw):
        return [(r["nick"], r["rank"]) for r in RK.standings(self.cards, kind, **kw)]

    def test_six_boards(self):
        self.assertEqual(len(RK.BOARDS), 6)
        self.assertEqual({k for k, _t, _r in RK.BOARDS}, {"wins", "rate", "bluff", "eye", "lucky", "week"})
        # 胜场同为 9:积分高的在前
        self.assertEqual(self.names("wins"), [("p0", 1), ("p3", 2), ("p1", 3), ("p2", 4)])
        # 胜率:p1 只有 8 局不上榜
        self.assertEqual(self.names("rate"), [("p2", 1), ("p0", 2), ("p3", 3)])
        self.assertEqual(self.names("bluff"), [("p0", 1), ("p3", 2), ("p1", 3)])        # 0 次的不上
        self.assertEqual(self.names("eye"), [("p1", 1), ("p3", 2), ("p0", 3)])
        self.assertEqual(self.names("lucky"), [("p1", 1), ("p2", 2), ("p3", 3)])
        self.assertEqual(self.names("week"), [("p0", 1), ("p2", 2), ("p3", 3)])
        self.assertEqual(self.names("week", wk="1999-W01"), [])                         # 不是这周的不算
        self.assertEqual(self.names("wins", flags={self.p[0]: True})[0], ("p3", 1))
        row = RK.standings(self.cards, "rate")[0]
        self.assertEqual(RK.fmt_value(row, "rate"), "50%")
        self.assertEqual(RK.fmt_value(RK.standings(self.cards, "wins")[0], "wins"), "9 胜")
        self.assertEqual(RK.standings(self.cards, "wins")[0]["tier"]["name"], "黄金老狐狸")

    def test_ties_share_rank(self):
        a, b = C.Identity(), C.Identity()
        cs = {}
        for i in (a, b):
            c = RK.make_card(i.pub.hex(), "x", "cat", "p", False, stats(), RK.week_key(), [])
            cs[c["id"]] = RK.clean_card(RK.sign_card(c, i))
        self.assertEqual([r["rank"] for r in RK.standings(cs, "wins")], [1, 1])


class V471GrowthTests(unittest.TestCase):
    def test_record_rank_fields_and_persist(self):
        g = fun.PetGrowth({})
        self.assertEqual(g.liar_stats["rating"], 1000)
        self.assertEqual(g.liar_recent, [])
        g.record_liar(win=True, vs_humans=True, counts={"bluffs": 2, "calls_ok": 1, "dodges": 3, "devils": 0,
                                                       "calls_bad": 99, "evil": 5},
                      gid="g1", players=3, winner="w" * 64, rating_delta=16, week="2026-W50", now_ms=5)
        g.record_liar(win=False, vs_humans=True, counts={"bluffs": 1}, gid="g2", players=2, winner="x",
                      rating_delta=-99, week="2026-W50")
        g.record_liar(win=True, vs_humans=False, counts={"bluffs": 9}, gid="g3", rating_delta=30, week="2026-W50")
        st = g.liar_stats
        self.assertEqual((st["games"], st["wins"], st["bot_games"]), (2, 1, 1))
        self.assertEqual((st["n_bluffs"], st["n_calls_ok"], st["n_dodges"], st["n_calls_bad"]), (3, 1, 3, 0))
        self.assertEqual(st["rating"], 1000 + 16 - 40)                       # 单局封顶 40;人机局不动积分
        self.assertEqual((st["wk_games"], st["wk_wins"]), (2, 1))
        self.assertEqual([x["g"] for x in g.liar_recent], ["g1", "g2"])
        self.assertEqual(g.liar_recent[0]["wi"], "w" * 64)
        # 新的一周:本周战绩重新算
        g.record_liar(win=True, vs_humans=True, gid="g4", players=2, winner="me", week="2026-W51")
        self.assertEqual((g.liar_stats["wk_games"], g.liar_stats["wk_wins"]), (1, 1))
        g2 = fun.PetGrowth(g.to_dict())
        self.assertEqual(g2.liar_stats, g.liar_stats)
        self.assertEqual(g2.liar_week, "2026-W51")
        self.assertEqual(g2.liar_recent, g.liar_recent)
        for i in range(40):
            g2.record_liar(win=False, vs_humans=True, gid=f"z{i}", players=2, week="2026-W51")
        self.assertEqual(len(g2.liar_recent), fun.LIAR_RECENT_MAX)
        self.assertEqual(g2.liar_recent[-1]["g"], "z39")

    def test_bad_saved_data(self):
        g = fun.PetGrowth({"liar_stats": {"rating": "x"}, "liar_week": 5,
                           "liar_recent": [{"g": 3}, "x", {"g": "ok", "n": 99, "t": "?"}]})
        self.assertEqual(g.liar_stats["rating"], 1000)
        self.assertEqual(g.liar_week, "")
        self.assertEqual(g.liar_recent, [{"g": "ok", "w": 0, "n": 6, "wi": "", "t": 0}])     # 4.7.3 最多 6 人局
        self.assertEqual(fun.PetGrowth({"liar_stats": {"rating": 99999}}).liar_stats["rating"], 4000)
        # 4.7.0 的存档(没有积分字段)读进来是 1000 分
        self.assertEqual(fun.PetGrowth({"liar_stats": {"games": 3, "wins": 1}}).liar_stats["rating"], 1000)


class V471StaticTests(unittest.TestCase):
    def test_wiring(self):
        self.assertIn('"lr_card"', _read("miyu", "window", "events.py"))
        self.assertIn("miyu.liar.rank", _read("MiYu.spec"))
        self.assertIn("miyu.window.liar_rank", _read("MiYu.spec"))
        self.assertIn("tests.test_v471", _read("test.bat"))
        win = _read("miyu", "liar", "window.py")
        self.assertIn("class LiarRankPage", win)
        self.assertIn('"rank": LiarRankPage(self)', win)
        self.assertIn("🏆 排行榜", win)
        from miyu import changelog
        entry = next(e for e in changelog.CHANGELOG if e[0] == "4.7.1")
        self.assertTrue(any("排行榜" in x for x in entry[2]))
        self.assertTrue(any("段位" in x for x in entry[2]))

    def test_rank_change_text(self):
        from miyu.liar.window import rank_change_text
        t = lambda r, g: RK.tier_of(r, g)                                     # noqa: E731
        self.assertEqual(rank_change_text(None, "g"), "")
        self.assertEqual(rank_change_text({"gid": "x"}, "g"), "")
        lr = {"gid": "g", "delta": 16, "before": 1000, "after": 1016, "tier0": t(1000, 0), "tier1": t(1016, 1), "games": 1}
        self.assertIn("定级赛 1/5", rank_change_text(lr, "g"))
        lr = dict(lr, tier0=t(1040, 4), tier1=t(1056, 5), after=1056, before=1040, games=5)
        self.assertIn("定级完成", rank_change_text(lr, "g"))
        lr = dict(lr, tier0=t(1040, 9), tier1=t(1056, 10), games=10)
        self.assertIn("⬆ 升段", rank_change_text(lr, "g"))
        lr = dict(lr, tier0=t(1056, 9), tier1=t(1040, 10), after=1040, before=1056, delta=-16)
        self.assertIn("⬇ 掉段", rank_change_text(lr, "g"))
        self.assertIn("(-16)", rank_change_text(lr, "g"))


class V471NetTests(unittest.TestCase):
    """三台电脑:甲开房、乙加入、加 1 个机器人打完一局 → 段位一正一负、互发名片、榜单、上线转发、伪造被识破。"""

    @classmethod
    def setUpClass(cls):
        from tests.test_gui_logic import BASE, Harness, pump_until
        from miyu.window import liar as L
        cls.pump_until = staticmethod(pump_until)
        cls.L = L
        cls._ask = L.ask
        L.ask = lambda *a, **k: True
        ports = [BASE + 107, BASE + 108, BASE + 109]
        mk = lambda i: [("127.0.0.1", p) for j, p in enumerate(ports) if j != i]  # noqa: E731
        cls.hs = [Harness(n, ports[i], mk(i)) for i, n in enumerate(("段位甲", "段位乙", "路人丙"))]
        assert pump_until(cls.hs, lambda: all(len([p for p in h.win.peers.values() if p.get("online")]) >= 2
                                              for h in cls.hs), timeout=40), "三个节点没连上"

    @classmethod
    def tearDownClass(cls):
        cls.L.ask = cls._ask
        for h in cls.hs:
            h.core.stop()

    def pump(self, cond, timeout=10.0):
        A = self.hs[0]

        def step():
            A.win._lr_host_step()
            return cond()
        return self.pump_until(self.hs, step, timeout=timeout)

    def test_1_ranked_game_cards_and_boards(self):
        A, Bh, Cc = self.hs
        self.assertTrue(A.win.lr_create_room("段位赛"))
        rid = A.win.lr_room["id"]
        self.assertTrue(self.pump_until(self.hs, lambda: rid in Bh.win.lr_rooms))
        Bh.win.lr_join(rid)
        self.assertTrue(self.pump_until(self.hs, lambda: len(A.win.lr_room["members"]) == 2))
        self.assertTrue(A.win.lr_add_bot("easy"))
        self.assertTrue(A.win.lr_start())
        g = A.win.lr_game
        for bot in A.win._lr_bots.values():
            bot.rng.uniform = lambda a, b: 0.0
        self.assertTrue(self.pump(lambda: Bh.win.lr_client is not None and Bh.win.lr_client.states >= 1))
        for _ in range(4000):
            if g.over:
                break
            if g.phase in ("reveal", "drink", "play"):
                g.phase_end = 0
            A.win._lr_host_step()
            self.pump_until(self.hs, lambda: False, timeout=0.01)
        self.assertTrue(g.over)
        self.assertTrue(self.pump(lambda: Bh.win.lr_client.over is not None and A.win.lr_client.over is not None))
        self.assertIs(A.win.lr_client.verified, True)
        gid = A.win.lr_client.gid
        sa, sb = A.win.pet_growth.liar_stats, Bh.win.pet_growth.liar_stats
        self.assertEqual((sa["games"], sb["games"], sa["bot_games"]), (1, 1, 0))
        self.assertEqual(sa["rating"] + sb["rating"], 2000)                      # 机器人不参与积分,两人一正一负
        self.assertEqual(abs(sa["rating"] - 1000), 16)
        self.assertEqual(A.win.lr_last_rank["gid"], gid)
        self.assertEqual(Bh.win.lr_last_rank["delta"], sb["rating"] - 1000)
        win = g.winner
        self.assertEqual(A.win.pet_growth.liar_recent[-1]["wi"], win)
        # 结算界面显示定级赛进度
        A.win.lr_win.pages["game"].frame()
        self.assertIn("定级赛 1/5", A.win.lr_win.pages["game"].res_awards.text())
        # 打完互发名片(签名、能验过、没有被标可疑);路人丙也收到了
        self.assertTrue(self.pump_until(self.hs, lambda: Bh.id in A.win.lr_cards and A.id in Bh.win.lr_cards
                                        and A.id in Cc.win.lr_cards and Bh.id in Cc.win.lr_cards))
        self.assertFalse(A.win.lr_flags.get(Bh.id))
        self.assertFalse(Bh.win.lr_flags.get(A.id))
        self.assertEqual(A.win.lr_cards[Bh.id]["rc"][-1][0], gid)
        rows = A.win.lrk_rows("wins")                                            # 胜场榜:打过真人局的都在
        self.assertEqual({r["id"] for r in rows}, {A.id, Bh.id})
        if win in (A.id, Bh.id):
            self.assertEqual(rows[0]["id"], win)
            self.assertEqual([r["rank"] for r in rows], [1, 2])
        both = {r["id"] for r in RK.standings({**A.win.lr_cards, A.id: A.win.lrk_my_card(sign=False)}, "rate")}
        self.assertEqual(both, set())                                            # 不满 10 局不上胜率榜
        # 榜单页面
        A.win.lr_win.go("rank")
        page = A.win.lr_win.pages["rank"]
        for kind in ("wins", "rate", "bluff", "eye", "lucky", "week"):
            page.tabs.select(kind)
            page.refresh(force=True)
        self.assertIn("定级中 1/5", page.tier.text())
        A.win.lr_win.toggle_rank()
        self.assertNotEqual(A.win.lr_win.current(), "rank")
        # 人机局 / 观战不改段位
        self.assertEqual(Cc.win.pet_growth.liar_stats["rating"], 1000)
        self.assertIsNone(Cc.win.lrk_my_card())
        # 有人上线:甲把自己和乙的名片转给他
        Cc.win.lr_cards.clear()
        A.win._lrk_peer_online(Cc.id)
        self.assertTrue(self.pump_until(self.hs, lambda: {A.id, Bh.id} <= set(Cc.win.lr_cards)))
        # 改过的软件:乙把这局的输赢改了再签名发给甲 → 和甲亲眼见过的对不上 → 可疑、不排名
        mine = Bh.win.lrk_my_card(sign=False)
        rc = [list(x) for x in mine["rc"]]
        rc[-1][1] = 1 - rc[-1][1]
        fake = RK.sign_card(dict(mine, rc=rc, ts=mine["ts"] + 5), Bh.core.identity)
        Bh.win._lr_send(A.id, "lr_card", {"cs": [fake]})
        self.assertTrue(self.pump_until(self.hs, lambda: A.win.lr_flags.get(Bh.id) is True))
        self.assertNotIn(Bh.id, {r["id"] for r in A.win.lrk_rows("wins")})
        self.assertEqual(A.win.lrk_sus_count(), 1)
        # 冒名:丙签名、却写着乙的 id → 直接丢掉
        forged = RK.sign_card(dict(mine, w=mine["g"], ts=mine["ts"] + 99), Cc.core.identity)
        before = dict(A.win.lr_cards[Bh.id])
        Cc.win._lr_send(A.id, "lr_card", {"cs": [forged]})
        self.pump_until(self.hs, lambda: False, timeout=0.5)
        self.assertEqual(A.win.lr_cards[Bh.id]["ts"], before["ts"])
        # 存档往返:名片和可疑标记都在
        saved = A.win._lrk_save()["lrank"]
        A.win._lrk_init()
        A.win._lrk_restore({"lrank": saved})
        self.assertIn(Bh.id, A.win.lr_cards)
        self.assertTrue(A.win.lr_flags.get(Bh.id))
        for h in self.hs:
            if h.win.lr_room is not None:
                h.win.lr_leave_room(quiet=True)


if __name__ == "__main__":
    unittest.main()
