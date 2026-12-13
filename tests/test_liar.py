"""萌宠骗子酒馆:规则、裁判、辣椒杯、超时托管、隐私、开局承诺核对、客户端状态。联网(三台电脑一起玩)在 test_gui_logic.py 里。"""
import os
import random
import sys
import unittest
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fakeqt"))
sys.path.insert(0, os.path.dirname(HERE))

from miyu.liar import client as CL, rules as R      # noqa: E402


def roster(n):
    return [{"id": chr(97 + i) * 64, "nick": f"玩家{i}", "pet": {"sp": "cat"}} for i in range(n)]


def clients(g):
    return {p: CL.LiarClient(g.start_info_for(p), p, g.seats[0], 0) for p in g.seats}


def sync(g, cs, now):
    for p, c in cs.items():
        c.apply_state(g.state_for(p, now), now)


def finish_phase(g, now):
    """把翻牌 / 喝杯的演出时间快进完。返回新的时间。"""
    while g.phase in ("reveal", "drink"):
        now = g.phase_end
        g.tick(now)
    return now


def play_random_game(seed, n=4, liar_p=0.35, cs=None):
    g = R.Game(roster(n), {}, seed=seed, now=0)
    cs = cs if cs is not None else clients(g)
    rng = random.Random(seed)
    t = 0.0
    for _ in range(3000):
        if g.over:
            break
        t += 0.1
        sync(g, cs, t)
        if g.phase == "play":
            p = g.turn
            hand = g.hands.get(p) or []
            if g.last_play is not None and (not hand or rng.random() < liar_p):
                assert g.act(p, "liar", {}, t) is None
            else:
                k = min(len(hand), rng.randint(1, 3))
                assert g.act(p, "play", {"c": rng.sample(range(len(hand)), k)}, t) is None
        else:
            t = finish_phase(g, t)
    sync(g, cs, t)
    return g, cs


class DeckTests(unittest.TestCase):
    def test_deck_deal_and_settings(self):
        self.assertEqual(len(R.DECK), 26)                              # 4.6.2:加了 10
        self.assertEqual(Counter(R.DECK), {"K": 6, "Q": 6, "A": 6, "T": 6, "J": 2})
        self.assertEqual(R.RANKS, ("K", "Q", "A", "T"))
        self.assertEqual(R.CARD_NAME["T"], "10")
        self.assertEqual(R.RULE_VERSION, 5)                             # 3 恶魔牌、4 保底发牌、5 = 4.7.3 的 5~6 人局
        self.assertEqual(R.BASE_RULE_VERSION, 2)                        # 普通房间仍按 rv=2,4.6.x 照常同桌
        order = [p["id"] for p in roster(4)]
        hands, table = R.deal_round("ab" * 16, 3, order)
        self.assertIn(table, R.RANKS)
        self.assertEqual([len(hands[p]) for p in order], [5, 5, 5, 5])
        dealt = Counter(c for h in hands.values() for c in h)
        self.assertTrue(all(dealt[c] <= n for c, n in Counter(R.DECK).items()))   # 4 人发 20 张,剩 6 张不用
        # 旧牌堆(4.6.0/4.6.1)照样能算出来:新客户端核对旧房主用
        old, old_t = R.deal_round("ab" * 16, 3, order, rv=1)
        self.assertEqual(Counter(c for h in old.values() for c in h), Counter(R.LEGACY_DECK))
        self.assertIn(old_t, R.LEGACY_RANKS)
        # 桌牌 4 种都会出现,且每手平均真牌明显比旧牌堆少
        tables = Counter(R.deal_round("%032x" % s_, 1, order)[1] for s_ in range(400))
        self.assertEqual(set(tables), {"K", "Q", "A", "T"})
        def avg_true(rv):
            tot = 0
            for s_ in range(300):
                hs, t_ = R.deal_round("%032x" % s_, 1, order, rv=rv)
                tot += sum(1 for h in hs.values() for c in h if c in (t_, "J"))
            return tot / (300 * 4)
        self.assertLess(avg_true(2), 1.75)
        self.assertGreater(avg_true(1), 1.8)
        self.assertEqual(R.deal_round("ab" * 16, 3, order), (hands, table))                 # 同一个种子结果一样
        self.assertNotEqual(R.deal_round("ab" * 16, 4, order), (hands, table))
        h2, _ = R.deal_round("cd" * 16, 1, order[:2])
        self.assertEqual(sorted(h2), sorted(order[:2]))
        self.assertEqual(R.clean_settings({"think": 45}), {"think": 45})
        self.assertEqual(R.clean_settings({"think": 999}), {"think": 30})
        self.assertEqual(R.clean_settings({"think": True}), {"think": 30})
        self.assertEqual(R.clean_settings(None), {"think": 30})
        with self.assertRaises(ValueError):
            R.Game(roster(1), {})
        with self.assertRaises(ValueError):
            R.Game(roster(7), {})                                       # 4.7.3 起最多 6 人
        cups = Counter(R.chili_cup("%032x" % s, "x") for s in range(600))
        self.assertEqual(sorted(cups), [1, 2, 3, 4, 5, 6])
        self.assertTrue(all(70 < v < 130 for v in cups.values()), cups)
        self.assertTrue(R.is_lie(["K", "Q"], "K"))
        self.assertFalse(R.is_lie(["K", "J", "K"], "K"))                                    # 大王算桌牌


class RulesTests(unittest.TestCase):
    def setUp(self):
        self.g = R.Game(roster(3), {"think": 20}, seed=1, now=0)   # 没人前 3 杯喝到辣椒

    def test_turns_play_validation_and_privacy(self):
        g = self.g
        self.assertEqual(g.phase, "play")
        self.assertEqual(g.round, 1)
        p = g.turn
        other = next(x for x in g.seats if x != p)
        self.assertEqual(g.act(other, "play", {"c": [0]}, 1), "还没轮到你")
        self.assertEqual(g.act(p, "liar", {}, 1), "这轮还没人出牌")
        for bad in ([], [0, 1, 2, 3], [0, 0], [9], ["0"], "0", [True]):
            self.assertEqual(g.act(p, "play", {"c": bad}, 1), "出 1~3 张牌", bad)
        self.assertEqual(g.act(p, "dance", {}, 1), "不认识的操作")
        hand = list(g.hands[p])
        self.assertIsNone(g.act(p, "play", {"c": [0, 2]}, 1))
        self.assertEqual(g.last_play, {"by": p, "cards": [hand[0], hand[2]]})
        self.assertEqual(len(g.hands[p]), 3)
        self.assertEqual(g.turn, g.next_alive(p))
        # 隐私:每个人的局面里只有自己的手牌,桌上那一手只有张数
        for q in g.seats:
            st = g.state_for(q, 1)
            self.assertEqual(st["hand"], g.hands[q])
            self.assertEqual(st["last"], {"by": p, "n": 2})
            self.assertNotIn("cards", st["last"])
            self.assertNotIn("rev", st)
            flat = repr({k: v for k, v in st.items() if k != "hand"})
            self.assertNotIn("'cards': [", flat.replace("'cards': {", ""))
        # 相信并出牌:记一条「相信」
        q = g.turn
        self.assertIsNone(g.act(q, "play", {"c": [1]}, 2))
        kinds = [e["k"] for e in g.log]
        self.assertEqual(kinds, ["round", "play", "trust", "play"])

    def _rig(self, g, by_cards, table):
        """把局面摆好:轮到 by,他手里是 by_cards,桌牌是 table。"""
        g.table = table
        g.hands[g.turn] = list(by_cards)

    def test_reveal_lie_and_truth(self):
        g = self.g
        a = g.turn
        self._rig(g, ["K", "Q", "Q", "A", "J"], "Q")
        self.assertIsNone(g.act(a, "play", {"c": [1, 4]}, 1))       # Q + 大王:真话
        b = g.turn
        self.assertIsNone(g.act(b, "liar", {}, 2))
        self.assertEqual(g.phase, "reveal")
        self.assertEqual(g.reveal["loser"], b)                         # 喊错的人输
        self.assertFalse(g.reveal["lie"])
        st = g.state_for(a, 2)
        self.assertEqual(st["rev"]["cards"], ["Q", "J"])
        g.tick(g.phase_end)
        self.assertEqual(g.phase, "drink")
        self.assertEqual(g.drink["who"], b)
        self.assertEqual(g.drunk[b], 1)
        now = finish_phase(g, 2)
        if b not in g.alive:                                           # 第一杯就喝到辣椒(1/6):换人先出
            self.assertEqual(g.chili[b], 1)
            self.assertEqual(g.turn, g.next_alive(b))
            return
        self.assertEqual(g.phase, "play")
        self.assertEqual(g.round, 2)
        self.assertEqual(g.turn, b)                                    # 喝杯的人下一轮先出
        # 撒谎被抓
        self._rig(g, ["K", "K", "A", "A", "Q"], "Q")
        self.assertIsNone(g.act(b, "play", {"c": [0, 1]}, now + 1))
        c = g.turn
        self.assertIsNone(g.act(c, "liar", {}, now + 2))
        self.assertTrue(g.reveal["lie"])
        self.assertEqual(g.reveal["loser"], b)

    def test_empty_hand_must_call_and_timeouts(self):
        g = self.g
        a = g.turn
        g.hands[a] = ["Q"]
        g.table = "K"
        self.assertIsNone(g.act(a, "play", {"c": [0]}, 1))
        self.assertEqual(g.hands[a], [])
        # 其他两个人都相信并出牌,又轮回 a:他没牌了,只能喊骗子
        for _ in range(2):
            self.assertIsNone(g.act(g.turn, "play", {"c": [0]}, 2))
        self.assertEqual(g.turn, a)
        self.assertEqual(g.act(a, "play", {"c": [0]}, 3), "你没有牌了,只能喊骗子")
        # 超时:没牌的人自动喊骗子
        g.tick(g.phase_end)
        self.assertEqual(g.phase, "reveal")
        self.assertEqual(g.reveal["caller"], a)
        self.assertIn({"k": "auto", "r": 1, "by": a}, g.log)
        # 超时:有牌的人自动相信并出 1 张
        now = finish_phase(g, g.phase_end)
        if g.over:
            return
        p = g.turn
        n0 = len(g.hands[p])
        g.tick(g.phase_end)
        self.assertEqual(len(g.hands[p]), n0 - 1)
        self.assertEqual(g.last_play["by"], p)
        self.assertGreater(now, 0)

    def test_chili_sixth_cup_always_and_winner(self):
        g = R.Game(roster(2), {}, seed=5, now=0)
        a, b = g.seats
        self.assertTrue(all(1 <= g.chili[p] <= 6 for p in g.seats))
        t = 0.0
        for _ in range(40):                                            # 一直让 b 撒谎被抓,直到喝到辣椒
            if g.over:
                break
            if g.turn != b:
                g.hands[g.turn] = [g.table] * len(g.hands[g.turn])
                g.act(g.turn, "play", {"c": [0]}, t)
            g.table = "K"
            g.hands[b] = ["A", "A", "A", "A", "A"]
            self.assertIsNone(g.act(b, "play", {"c": [0]}, t))
            self.assertIsNone(g.act(a, "liar", {}, t))
            t = finish_phase(g, t)
        self.assertTrue(g.over)
        self.assertEqual(g.winner, a)
        self.assertEqual(g.drunk[b], g.chili[b])                       # 正好在辣椒那一杯出局
        self.assertLessEqual(g.drunk[b], R.CUPS)
        self.assertEqual(g.out[-1], {"id": b, "r": g.round, "why": "chili"})
        st = g.state_for(a, t)
        self.assertEqual(st["over"]["win"], a)
        self.assertEqual(st["over"]["seed"], g.seed_hex)
        self.assertEqual(g.act(a, "play", {"c": [0]}, t), "不在游戏中")

    def test_leave_reshuffles_or_ends(self):
        g = R.Game(roster(3), {}, seed=9, now=0)
        a = g.turn
        g.act(a, "play", {"c": [0]}, 1)
        third = g.next_alive(g.turn)
        g.leave(third, 2)
        self.assertEqual(g.round, 2)                                   # 有人跑了:重新发牌
        self.assertIsNone(g.last_play)
        self.assertNotIn(third, g.hands)
        self.assertEqual(len(g.state_for(a, 2)["cards"]), 2)
        self.assertEqual(g.act(third, "play", {"c": [0]}, 2), "不在游戏中")
        g.leave(g.turn, 3)
        self.assertTrue(g.over)
        self.assertIsNotNone(g.winner)

    def test_leave_during_reveal(self):
        g = R.Game(roster(3), {}, seed=21, now=0)
        a = g.turn
        g.table = "K"
        g.hands[a] = ["A"] * 5
        g.act(a, "play", {"c": [0]}, 1)
        g.act(g.turn, "liar", {}, 1)
        g.leave(a, 1.5)                                                # 撒谎的人翻牌时跑了:不用喝
        g.tick(g.phase_end)
        self.assertEqual(g.phase, "play")
        self.assertEqual(g.round, 2)
        self.assertNotIn(a, g.alive)

    def test_emotes(self):
        g = self.g
        a = g.seats[0]
        self.assertIsNone(g.act(a, "emote", {"e": 2}, 1))
        self.assertEqual(g.act(a, "emote", {"e": 2}, 1.5), "慢一点")
        self.assertEqual(g.act(a, "emote", {"e": 99}, 5), "没有这个表情")
        self.assertIsNone(g.act(a, "emote", {"e": 0}, 5))
        self.assertEqual([e["e"] for e in g.emo], [2, 0])


class FairnessTests(unittest.TestCase):
    def test_full_games_end_and_verify(self):
        for seed in range(12):
            for n in (2, 3, 4):
                g, cs = play_random_game(seed * 7 + n, n=n)
                self.assertTrue(g.over, (seed, n))
                self.assertIn(g.winner, g.seats)
                self.assertEqual(len(g.alive), 1)
                for c in cs.values():
                    self.assertEqual(c.phase, "over")
                    self.assertIs(c.verified, True, (seed, n))

    def test_host_tampering_is_detected(self):
        # 1) 中途偷偷换掉别人的手牌:翻开的牌和种子算出来的对不上
        g = R.Game(roster(3), {}, seed=33, now=0)
        cs = clients(g)
        sync(g, cs, 0)
        a = g.turn
        g.hands[a] = [x for x in "KKKKK"] if g.table != "K" else [x for x in "QQQQQ"]
        g.act(a, "play", {"c": [0, 1, 2]}, 1)
        g.act(g.turn, "liar", {}, 1)
        sync(g, cs, 1)
        g.seed_hex = g.seed_hex                                        # 种子不变,牌被改过
        while not g.over:
            t = finish_phase(g, 2)
            if g.over:
                break
            g.leave(next(p for p in g.alive if p != g.seats[0]) if len(g.alive) > 1 else g.seats[0], t)
        sync(g, cs, 9)
        self.assertIn(False, {c.verified for c in cs.values()})
        # 2) 结束时公开一个假的种子:开局指纹对不上
        g2, cs2 = play_random_game(77, n=3, cs=None)
        c = next(iter(cs2.values()))
        self.assertTrue(c.verify(g2.seed_hex))
        self.assertFalse(c.verify("%032x" % 12345))
        # 3) 喝杯结果被改:谁喝到辣椒和种子不符
        c.over = dict(c.over or {})
        fake = dict(next(iter(c._drinks.values())))
        key = next(iter(c._drinks))
        fake["chili"] = not fake["chili"]
        c._drinks[key] = fake
        self.assertFalse(c.verify(g2.seed_hex))

    def test_new_client_verifies_old_host(self):
        """4.6.2 的客户端进了 4.6.1 房主的房间:开局信息没有 rv,按旧牌堆核对,不会误报。"""
        old_deal = R.deal_round
        # 模拟旧房主:用旧牌堆发牌,开局信息里没有 rv
        R.deal_round = lambda seed, rd, order, rv=1, devil=False, guarantee=False, big=False: old_deal(seed, rd, order, 1)
        try:
            g = R.Game(roster(3), {}, seed=55, now=0)
            for h in g.hands.values():
                self.assertNotIn("T", h)
            infos = {p: {k: v for k, v in g.start_info_for(p).items() if k != "rv"} for p in g.seats}
            cs = {p: CL.LiarClient(infos[p], p, g.seats[0], 0) for p in g.seats}
            self.assertEqual({c.rv for c in cs.values()}, {1})
            rng = random.Random(1)
            t = 0.0
            for _ in range(3000):
                if g.over:
                    break
                t += 0.1
                sync(g, cs, t)
                if g.phase == "play":
                    p = g.turn
                    hand = g.hands.get(p) or []
                    if g.last_play is not None and (not hand or rng.random() < 0.4):
                        g.act(p, "liar", {}, t)
                    else:
                        g.act(p, "play", {"c": [0]}, t)
                else:
                    t = finish_phase(g, t)
            sync(g, cs, t)
        finally:
            R.deal_round = old_deal
        self.assertTrue(g.over)
        self.assertEqual({c.verified for c in cs.values()}, {True})
        # 同样的旧局面,如果客户端误以为是新牌堆,就会核对失败(说明 rv 真的起作用)
        c0 = next(iter(cs.values()))
        c0.rv = 2
        self.assertFalse(c0.verify(g.seed_hex))

    def test_client_state(self):
        g = R.Game(roster(3), {"think": 45}, seed=8, now=0)
        me = g.seats[1]
        c = CL.LiarClient(g.start_info_for(me), me, g.seats[0], 0)
        self.assertEqual(c.s, {"think": 45})
        self.assertEqual(len(c.commit), 64)
        self.assertEqual(c.rv, 2)
        self.assertEqual(c.pet(me), {"sp": "cat"})
        self.assertTrue(c.apply_state(g.state_for(me, 0), 0))
        self.assertEqual(c.hand, g.hands[me])
        self.assertEqual(c._dealt[1], g.hands[me])
        old = g.state_for(me, 0)
        g.act(g.turn, "play", {"c": [0]}, 1)
        self.assertTrue(c.apply_state(g.state_for(me, 1), 1))
        self.assertFalse(c.apply_state(old, 2))                       # 旧的局面不要
        self.assertIsNotNone(c.last)
        self.assertGreater(c.phase_left(1), 0)
        self.assertFalse(c.apply_state({"v": "x"}, 3))
        self.assertFalse(c.apply_state(None, 3))
        # 乱七八糟的局面字段不会让客户端出错
        self.assertTrue(c.apply_state({"v": 999, "ph": "bogus", "hand": ["Z", "K", 3], "cards": {"x": "y"},
                                       "log": [1, {"k": "round", "r": "x"}], "emo": [{"by": 3}]}, 4))
        self.assertEqual(c.hand, ["K"])


class WiringTests(unittest.TestCase):
    def test_events_entries_and_version(self):
        from miyu.window.events import EVENTS
        names = ("lr_room", "lr_join", "lr_roster", "lr_leave", "lr_end", "lr_inv", "lr_err", "lr_start", "lr_st", "lr_act")
        for n in names:
            self.assertEqual(EVENTS[n], (True, "peer+name", "_ev_lr"), n)          # 只走加密私聊
        root = os.path.dirname(HERE)
        read = lambda *p: open(os.path.join(root, *p), encoding="utf-8").read()  # noqa: E731
        gui = read("miyu", "gui.py")
        self.assertIn("LiarMixin", gui)
        self.assertIn('"spy", "liar", "enter"', gui)
        self.assertIn("self.lr_invite(pid)", gui)
        self.assertIn("open_liar", read("miyu", "arcade.py"))
        self.assertIn("open_liar", read("miyu", "window", "games.py"))
        self.assertIn("tests.test_liar", read("test.bat"))
        from miyu import changelog, version
        self.assertEqual(version.VERSION, "4.8.0")
        self.assertEqual(changelog.CHANGELOG[0][0], version.VERSION)
        rules_src = read("miyu", "liar", "rules.py")
        self.assertNotIn("PySide6", rules_src)                                   # 规则层不依赖界面
        self.assertNotIn("PySide6", read("miyu", "liar", "client.py"))

    def test_clean_pet(self):
        from miyu.window.liar import clean_pet
        self.assertEqual(clean_pet(None)["sp"], "cat")
        p = clean_pet({"sp": "fox", "lv": 999, "wear": ["td_crown", "<script>", 3], "coat": "x", "eyes": None,
                       "pn": "很长很长很长很长很长的名字"})
        self.assertEqual(p["sp"], "fox")
        self.assertEqual(p["lv"], 100)
        self.assertEqual(p["wear"], ["td_crown"])
        self.assertEqual((p["coat"], p["eyes"]), ("classic", "obsidian"))
        self.assertEqual(len(p["pn"]), 10)


class Liar3DCanvasTests(unittest.TestCase):
    def test_bridge_whitelist_validation(self):
        from miyu.liar import canvas3d as C3
        self.assertEqual(C3.parse_liar_bridge('LIAR3D:{"t":"ready","webgl":true}'), {"t": "ready"})
        self.assertEqual(C3.parse_liar_bridge('LIAR3D:{"t":"error","msg":"oom"}'), {"t": "error", "msg": "oom"})
        self.assertEqual(C3.parse_liar_bridge('LIAR3D:{"t":"lost"}'), {"t": "lost"})
        self.assertEqual(C3.parse_liar_bridge('LIAR3D:{"t":"liar"}'), {"t": "liar"})
        self.assertEqual(C3.parse_liar_bridge('LIAR3D:{"t":"quit"}'), {"t": "quit"})
        self.assertEqual(C3.parse_liar_bridge('LIAR3D:{"t":"play","c":[0,2,4]}'), {"t": "play", "c": [0, 2, 4]})
        self.assertEqual(C3.parse_liar_bridge('LIAR3D:{"t":"emote","e":0}'), {"t": "emote", "e": 0})
        # 非法前缀、坏 JSON、类型伪造（bool）、越界、重复出牌、未知指令必须全部拦截
        for bad in (
            'OTHER:{"t":"liar"}',
            'LIAR3D:not-json',
            'LIAR3D:[]',
            'LIAR3D:{"t":"eval","code":"1+1"}',
            'LIAR3D:{"t":"play","c":[]}',
            'LIAR3D:{"t":"play","c":[0,1,2,3]}',
            'LIAR3D:{"t":"play","c":[1,1]}',
            'LIAR3D:{"t":"play","c":[True]}',
            'LIAR3D:{"t":"play","c":[-1]}',
            'LIAR3D:{"t":"play","c":[9]}',
            'LIAR3D:{"t":"emote","e":99}',
            'LIAR3D:{"t":"emote","e":false}',
            'LIAR3D:' + 'x' * 5000,
        ):
            self.assertIsNone(C3.parse_liar_bridge(bad), bad)

    def test_scene_state_privacy_seating_and_fakeqt_fallback(self):
        from miyu.liar import canvas3d as C3
        # fakeqt 环境下应安全跳过 QtWebEngine，自动回退 2D 牌桌
        ok, reason = C3.liar3d_available()
        self.assertFalse(ok)
        self.assertTrue(reason)

        g = R.Game(roster(4), {"think": 30}, seed=42, now=0)
        me = g.seats[2]
        c = CL.LiarClient(g.start_info_for(me), me, g.seats[0], 0)
        p0 = g.turn
        g.hands[p0] = ["K", "Q", "A", "J", "K"]
        g.act(p0, "play", {"c": [0, 1]}, 1)
        c.apply_state(g.state_for(me, 1), 1)

        st = C3.liar_scene_state(c, 1.5, muted=True)
        self.assertEqual(st["me"], me)
        self.assertEqual(st["seats"][0]["id"], me)                      # 顺时针排座以自己为 0 号位
        self.assertEqual(len(st["seats"]), 4)
        self.assertEqual(st["hand"], g.hands[me])
        self.assertTrue(st["muted"])
        # 序列化给 3D 网页的 JSON 绝不包含他人暗牌
        raw = C3.dumps_liar_state(st)
        self.assertNotIn("hands", raw)
        self.assertEqual(st["last"], {"by": p0, "n": 2})
        self.assertNotIn("cards", st["last"])

    def test_static_3d_offline_shader_and_packaging_guards(self):
        import re
        root = os.path.dirname(HERE)

        def _read(*parts):
            with open(os.path.join(root, *parts), encoding="utf-8") as fh:
                return fh.read()

        liar_html = _read("assets", "liar3d", "index.html")
        self.assertNotRegex(liar_html, re.compile(r"https?://", re.I))
        self.assertIn("liar3d.bundle.js", liar_html)

        src_dir = os.path.join(root, "web", "farm3d", "src", "liar3d")
        js_files = sorted(f for f in os.listdir(src_dir) if f.endswith(".js"))
        self.assertGreaterEqual(len(js_files), 5)
        for name in js_files:
            code = _read("web", "farm3d", "src", "liar3d", name)
            self.assertNotRegex(code, re.compile(r"https?://", re.I), name)
            if name == "tavern.js":
                self.assertNotIn("pow(", code)                          # GLSL 护栏：避免负数基底 pow() NaN
            if name == "embed.js":
                self.assertIn("SanitizeShader", code)                   # Bloom 前 NaN/Inf 净化护栏
                self.assertIn("UnrealBloomPass", code)
                self.assertIn("window.LIAR3D", code)

        spec = _read("MiYu.spec")
        self.assertIn("miyu.liar.canvas3d", spec)
        self.assertIn("miyu.liar.window", spec)
        build_mjs = _read("web", "farm3d", "build.mjs")
        self.assertIn("liar3d.bundle.js", build_mjs)


if __name__ == "__main__":
    unittest.main()
