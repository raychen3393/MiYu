"""4.7.0 萌宠骗子酒馆大更新专项测试:
  · 防闪屏:3D 页面零 backdrop-filter、名牌/倒计时只在内容变化时改 DOM、局面倒计时按整秒、画面兼容模式
  · 开枪悬念:枪响(SHOT_AT)之前名牌 / 记录 / 弹巢 / 出局名单都不透露结果,枪响后才揭晓
  · 恶魔牌:规则版本 2/3 兼容、每轮恰好一张恶魔牌且可由种子核对、翻开后其他人依次开枪
  · 人机:机器人只看自己的局面、三档难度都能把整局打完、困难明显强于简单
  · 观战:lr_watch → lr_wstart → 只收没有手牌的局面、观战表情、观战人数
  · 结算颁奖、生涯战绩与「酒馆之王礼帽」解锁
"""
from __future__ import annotations

import collections
import os
import random
import re
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "fakeqt"))
sys.path.insert(0, ROOT)

from miyu.liar import bots as B          # noqa: E402
from miyu.liar import canvas3d as C3     # noqa: E402
from miyu.liar import client as CL       # noqa: E402
from miyu.liar import rules as R         # noqa: E402


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def roster(n, bots=0):
    out = [{"id": chr(97 + i) * 64, "nick": f"玩家{i}", "pet": {"sp": "cat"}} for i in range(n - bots)]
    rng = random.Random(7)
    for _ in range(bots):
        out.append(B.make_bot_member("normal", [m["nick"] for m in out], rng))
    return out


def run_bot_game(levels, seed, devil=False):
    rng = random.Random(seed)
    ros, brains = [], {}
    for i, lv in enumerate(levels):
        m = B.make_bot_member(lv, [r["nick"] for r in ros], rng)
        ros.append(m)
        brains[m["id"]] = B.LiarBot(m["id"], lv, m["persona"], seed=seed * 10 + i)
    g = R.Game(ros, {"think": 30, "devil": devil}, seed=seed, now=0)
    t = 0.0
    for _ in range(20000):
        if g.over:
            break
        t += 0.25
        g.tick(t)
        for pid in g.seats:
            if pid in g.left or g.over:
                continue
            a = brains[pid].decide(g.state_for(pid, t), t, 30)
            if a is not None:
                assert g.act(pid, a["a"], a["d"], t) is None, a
    return g, [m["id"] for m in ros]


class V470DevilRuleTests(unittest.TestCase):
    def test_rule_versions_and_settings(self):
        self.assertGreaterEqual(R.RULE_VERSION, 3)                      # 4.7.2 起是 4(保底发牌)
        self.assertEqual(R.clean_settings({"think": 20}), {"think": 20})          # 关着时和 4.6.x 一模一样
        self.assertEqual(R.clean_settings({"devil": True}), {"think": 30, "devil": True})
        self.assertEqual(R.clean_settings({"devil": 1}), {"think": 30})           # 只认真正的 True
        self.assertEqual(R.rule_version_for({}), 2)
        self.assertEqual(R.rule_version_for({"devil": True}), 3)
        g = R.Game(roster(3), {}, seed=1, now=0)
        self.assertEqual(g.start_info_for(g.seats[0])["rv"], 2)                    # 普通房间:4.6.x 照常核对
        gd = R.Game(roster(3), {"devil": True}, seed=1, now=0)
        self.assertEqual(gd.start_info_for(gd.seats[0])["rv"], 3)
        self.assertAlmostEqual(R.drink_secs(1), R.DRINK_SECS)
        self.assertAlmostEqual(R.drink_secs(3), R.DRINK_SECS + 2 * R.SHOT_GAP)
        self.assertGreater(R.SHOT_AT, 2.0)
        self.assertGreater(R.DRINK_SECS, R.SHOT_AT + 1.0)

    def test_devil_deal_one_card_and_deterministic(self):
        order = ["a", "b", "c", "d"]
        for s_ in range(200):
            seed = "%032x" % s_
            plain, t1 = R.deal_round(seed, 2, order, 3, False)
            hands, t2 = R.deal_round(seed, 2, order, 3, True)
            self.assertEqual(t1, t2)                                              # 桌牌不变
            flat = [c for h in hands.values() for c in h]
            self.assertEqual(flat.count(R.DEVIL), 1)
            self.assertNotIn(R.DEVIL, [c for h in plain.values() for c in h])
            diff = sum(1 for p in order if hands[p] != plain[p])
            self.assertEqual(diff, 1)                                              # 只换了一个人的一张牌
            self.assertEqual(R.deal_round(seed, 2, order, 3, True), (hands, t2))
            self.assertEqual(R.deal_round(seed, 2, order, 2, True), (plain, t1))   # rv=2 不会有恶魔牌

    def test_devil_reveal_makes_everyone_else_shoot(self):
        g = R.Game(roster(4), {"devil": True}, seed=3, now=0)
        a = g.turn
        g.hands[a] = ["D", "K", "Q", "A", "T"]
        self.assertIsNone(g.act(a, "play", {"c": [0]}, 1))
        b = g.turn
        self.assertIsNone(g.act(b, "liar", {}, 2))
        rev = g.reveal
        self.assertTrue(rev["devil"])
        self.assertTrue(rev["lie"])
        others = [p for p in g.seats if p != a]
        self.assertEqual(sorted(rev["losers"]), sorted(others))
        self.assertEqual(rev["losers"][0], b)                                     # 从喊骗子的人开始
        g.tick(g.phase_end)
        self.assertEqual(g.phase, "drink")
        shots = g.drink["multi"]
        self.assertEqual([x["who"] for x in shots], rev["losers"])
        self.assertAlmostEqual(g.phase_end - 2 - R.REVEAL_SECS, R.drink_secs(3), places=5)
        self.assertEqual(g.drunk[a], 0)
        for p in others:
            self.assertEqual(g.drunk[p], 1)
        self.assertEqual(g.stats[a]["devils"], 1)
        self.assertEqual(g.stats[b]["calls_bad"], 1)
        # 全员核对:恶魔牌局也能被种子核对通过
        cs = {p: CL.LiarClient(g.start_info_for(p), p, g.seats[0], 0) for p in g.seats}
        self.assertTrue(all(c.devil for c in cs.values()))

    def test_full_devil_games_verify(self):
        for seed in range(12):
            ros = roster(4)
            g = R.Game(ros, {"devil": True}, seed=seed, now=0)
            cs = {p: CL.LiarClient(g.start_info_for(p), p, g.seats[0], 0) for p in g.seats}
            rng = random.Random(seed)
            t = 0.0
            for _ in range(4000):
                if g.over:
                    break
                t += 0.1
                for p, c in cs.items():
                    c.apply_state(g.state_for(p, t), t)
                if g.phase == "play":
                    p = g.turn
                    hand = g.hands.get(p) or []
                    if g.last_play is not None and (not hand or rng.random() < 0.4):
                        self.assertIsNone(g.act(p, "liar", {}, t))
                    else:
                        k = min(len(hand), rng.randint(1, 3))
                        self.assertIsNone(g.act(p, "play", {"c": rng.sample(range(len(hand)), k)}, t))
                else:
                    t = g.phase_end
                    g.tick(t)
            for p, c in cs.items():
                c.apply_state(g.state_for(p, t), t)
            self.assertTrue(g.over)
            for c in cs.values():
                self.assertIs(c.verified, True, seed)

    def test_awards(self):
        seats = ["a", "b", "c"]
        stats = {"a": {"bluffs": 3, "calls_ok": 1, "dodges": 2}, "b": {"bluffs": 3, "calls_bad": 2},
                 "c": {"calls_ok": 0, "devils": 1}}
        aw = {a["k"]: a for a in R.awards_from_stats(stats, seats)}
        self.assertEqual(aw["bluffs"]["who"], ["a", "b"])                         # 并列都给
        self.assertEqual(aw["calls_ok"]["who"], ["a"])
        self.assertEqual(aw["calls_bad"]["who"], ["b"])
        self.assertEqual(aw["devils"]["who"], ["c"])
        self.assertEqual(R.awards_from_stats(None, seats), [])


class V470SuspenseTests(unittest.TestCase):
    def _drink_state(self, chili: bool):
        g = R.Game(roster(3), {}, seed=5, now=0)
        a = g.turn
        g.hands[a] = ["Q", "Q", "Q", "Q", "Q"]
        g.table = "K"
        g.act(a, "play", {"c": [0]}, 1)
        b = g.turn
        g.act(b, "liar", {}, 2)                                                    # a 骗人被抓
        g.chili[a] = 1 if chili else 6
        g.tick(g.phase_end)
        self.assertEqual(g.phase, "drink")
        me = next(p for p in g.seats if p != a)
        c = CL.LiarClient(g.start_info_for(me), me, g.seats[0], 0)
        t0 = 100.0
        c.apply_state(g.state_for(me, 10), t0)
        return g, c, a, t0

    def test_hidden_until_shot(self):
        g, c, a, t0 = self._drink_state(chili=True)
        self.assertNotIn(a, c.alive)                                              # 真实结果已经到了
        before = t0 + R.SHOT_AT - 0.2
        self.assertIn(a, c.shown_alive(before))                                   # 但枪响前照样显示活着
        self.assertEqual(c.shown_drunk(before)[a], 0)
        self.assertFalse(any(o["id"] == a for o in c.shown_out(before)))
        kinds = [e["k"] for e in c.shown_log(before) if e.get("by") == a and e.get("r") == c.round]
        self.assertIn("aim", kinds)
        self.assertNotIn("drink", kinds)
        st = C3.liar_scene_state(c, before)
        seat = next(s for s in st["seats"] if s["id"] == a)
        self.assertTrue(seat["alive"])
        self.assertEqual(seat["drunk"], 0)
        raw = C3.dumps_liar_state({k: v for k, v in st.items() if k != "drink"})
        self.assertNotIn("中弹", raw)
        self.assertIn("扣下第 1 枪……", raw)
        self.assertIsInstance(st["left"], int)                                     # 倒计时按整秒,局面不会每帧变
        after = t0 + R.SHOT_AT + 0.05
        self.assertNotIn(a, c.shown_alive(after))
        self.assertEqual(c.shown_drunk(after)[a], 1)
        st2 = C3.liar_scene_state(c, after)
        self.assertFalse(next(s for s in st2["seats"] if s["id"] == a)["alive"])
        self.assertIn("💥 砰！中弹出局！", C3.dumps_liar_state(st2))

    def test_dodge_also_waits(self):
        g, c, a, t0 = self._drink_state(chili=False)
        before = t0 + 1.0
        self.assertEqual(c.shown_drunk(before)[a], 0)
        self.assertNotIn("空弹", C3.dumps_liar_state(C3.liar_scene_state(c, before)))
        self.assertIn("空弹", C3.dumps_liar_state(C3.liar_scene_state(c, t0 + R.SHOT_AT + 0.1)))

    def test_multi_shot_timeline(self):
        g = R.Game(roster(4), {"devil": True}, seed=9, now=0)
        a = g.turn
        g.hands[a] = ["D", "K", "Q", "A", "T"]
        g.act(a, "play", {"c": [0]}, 1)
        g.act(g.turn, "liar", {}, 2)
        g.tick(g.phase_end)
        c = CL.LiarClient(g.start_info_for(a), a, g.seats[0], 0)
        c.apply_state(g.state_for(a, 10), 50.0)
        shots = c.shots()
        self.assertEqual(len(shots), 3)
        self.assertEqual([round(x["at"], 3) for x in shots],
                         [round(R.SHOT_AT + i * R.SHOT_GAP, 3) for i in range(3)])
        self.assertEqual(len(c.pending_shots(50.0 + R.SHOT_AT + 0.1)), 2)
        self.assertEqual(len(c.pending_shots(50.0 + R.SHOT_AT + R.SHOT_GAP * 2 + 0.1)), 0)


class V470BotTests(unittest.TestCase):
    def test_bot_members_and_privacy(self):
        m = B.make_bot_member("hard", [], random.Random(1))
        self.assertTrue(B.is_bot_id(m["id"]))
        self.assertEqual(m["bot"], "hard")
        self.assertTrue(m["nick"].startswith("🤖"))
        self.assertLessEqual(len(m["nick"]), 20)
        from miyu.window.liar import clean_pet
        self.assertEqual(clean_pet(m["pet"])["sp"], m["pet"]["sp"])
        self.assertFalse(B.is_bot_id("a" * 64))
        self.assertEqual(B.clean_level("nightmare"), "normal")
        # 机器人决策只用 state_for(自己):局面里没有别人的手牌
        g = R.Game(roster(3, bots=2), {}, seed=4, now=0)
        bot = next(p for p in g.seats if B.is_bot_id(p))
        view = g.state_for(bot, 0)
        self.assertEqual(view["hand"], g.hands[bot])
        self.assertNotIn("hands", view)
        info = g.start_info_for(g.seats[0])
        self.assertEqual(sum(1 for r in info["roster"] if r.get("bot")), 2)
        c = CL.LiarClient(info, g.seats[0], g.seats[0], 0)
        self.assertEqual(len(c.bots), 2)

    def test_probability_helper(self):
        self.assertAlmostEqual(B.p_can_be_true(1, 5, 0, 21), 0.0)
        self.assertAlmostEqual(B.p_can_be_true(1, 5, 21, 21), 1.0)
        self.assertGreater(B.p_can_be_true(1, 5, 8, 21), B.p_can_be_true(3, 5, 8, 21))

    def test_bot_games_finish_and_difficulty_ordering(self):
        wins = collections.Counter()
        for s in range(160):
            lv = ["easy", "hard"] if s % 2 else ["hard", "easy"]
            g, ids = run_bot_game(lv, 700 + s, devil=(s % 4 == 0))
            self.assertTrue(g.over)
            self.assertFalse(any(e.get("k") == "auto" for e in g.log))            # 机器人从不超时
            wins[lv[ids.index(g.winner)]] += 1
        self.assertGreater(wins["hard"], wins["easy"] * 1.4, wins)


class V470StaticTests(unittest.TestCase):
    def test_no_flicker_prone_css_and_dom_diffing(self):
        html = _read("assets", "liar3d", "index.html")
        self.assertNotIn("backdrop-filter", html)                                 # N 卡整屏闪烁的头号嫌疑
        self.assertNotIn("drop-shadow", html)
        for el in ("watchChip", "reactLayer", "heartVig", "reactBar", "btnBgm"):
            self.assertIn(f'id="{el}"', html)
        embed = _read("web", "farm3d", "src", "liar3d", "embed.js")
        self.assertIn("const compat = Q.get('compat') === '1';", embed)
        self.assertIn("if (compat) return;", embed)
        self.assertIn("function setText(el, v)", embed)
        self.assertIn("entry.tagEl._k !== tagKey", embed)
        self.assertIn("function updateTimer()", embed)
        self.assertNotIn("selfHud.innerHTML =", embed)
        self.assertIn("SanitizeShader", embed)
        self.assertIn("setGhost(entry.char, true)", embed)
        self.assertIn("sfx.heartbeat(k)", embed)
        chars = _read("web", "farm3d", "src", "liar3d", "characters.js")
        self.assertIn("export function setGhost(char, on)", chars)
        self.assertIn("watchShot = null", chars)
        self.assertNotIn("el >= 1.95", chars)
        tavern = _read("web", "farm3d", "src", "liar3d", "tavern.js")
        self.assertNotIn("pow(", tavern)
        block = tavern.split("4.7.0 酒馆氛围")[1].split("3. 核心")[0]
        for light in ("PointLight(", "SpotLight(", "DirectionalLight("):
            self.assertNotIn(light, block)                                       # 新摆件零真光源
        for word in ("keeper", "juke", "cat"):
            self.assertIn(word, tavern)
        sfx = _read("web", "farm3d", "src", "liar3d", "sfx.js")
        for fn in ("heartbeat", "devilLaugh", "reactPop", "setBgm"):
            self.assertIn(f"function {fn}(", sfx)
        for name in os.listdir(os.path.join(ROOT, "web", "farm3d", "src", "liar3d")):
            self.assertNotRegex(_read("web", "farm3d", "src", "liar3d", name), re.compile(r"https?://", re.I), name)
        self.assertEqual(C3.liar_query("auto", True), "aa=auto&compat=1")
        self.assertEqual(C3.liar_query("smaa", False), "aa=smaa")

    def test_bridge_and_events(self):
        self.assertEqual(C3.parse_liar_bridge('LIAR3D:{"t":"bgm","on":true}'), {"t": "bgm", "on": True})
        self.assertIsNone(C3.parse_liar_bridge('LIAR3D:{"t":"bgm","on":1}'))
        from miyu.window.events import EVENTS
        for n in ("lr_watch", "lr_wstart", "lr_unwatch", "lr_react"):
            self.assertEqual(EVENTS[n], (True, "peer+name", "_ev_lr"), n)
        self.assertIn("tests.test_v470", _read("test.bat"))
        spec = _read("MiYu.spec")
        self.assertIn("miyu.liar.canvas3d", spec)
        self.assertIn("miyu.liar.bots", spec)

    def test_tavern_hat_and_career(self):
        from miyu import arcade, fun
        self.assertIn("tavern_hat", fun.ACC_BY_ID)
        self.assertEqual(fun.ACC_BY_ID["tavern_hat"][2], 999)
        self.assertIn("tavern_hat", [a[0] for a in arcade.ARCADE_EXCLUSIVE_ACCS])
        g = fun.PetGrowth({})
        self.assertEqual(g.liar_stats["games"], 0)
        for _ in range(30):
            self.assertEqual(g.record_liar(win=True, vs_humans=False), "")      # 人机局不算礼帽进度
        self.assertFalse(g.is_unlocked("tavern_hat"))
        got = ""
        for i in range(10):
            got = g.record_liar(win=True, vs_humans=True, titles=["bluffs"]) or got
            if i < 9:
                self.assertFalse(g.is_unlocked("tavern_hat"))
        self.assertEqual(got, "酒馆之王礼帽")
        self.assertTrue(g.is_unlocked("tavern_hat"))
        self.assertEqual(g.record_liar(win=True, vs_humans=True), "")           # 只解锁一次
        g2 = fun.PetGrowth(g.to_dict())
        self.assertEqual(g2.liar_stats["wins"], 11)
        self.assertEqual(g2.liar_stats["bot_wins"], 30)
        self.assertEqual(g2.liar_stats["t_bluffs"], 10)
        bad = fun.PetGrowth({"liar_stats": {"wins": "x", "games": -5, "evil": 9}})
        self.assertEqual(bad.liar_stats["wins"], 0)
        self.assertEqual(bad.liar_stats["games"], 0)
        self.assertNotIn("evil", bad.liar_stats)


class V470NetTests(unittest.TestCase):
    """三台电脑联机:房主加机器人开局、第三个人观战(只收没有手牌的局面)、观战表情、恶魔牌房间拒绝旧版本。"""

    @classmethod
    def setUpClass(cls):
        from tests.test_gui_logic import BASE, Harness, pump_until
        from miyu.window import liar as L
        cls.pump_until = staticmethod(pump_until)
        cls.L = L
        cls._ask = L.ask
        L.ask = lambda *a, **k: True
        ports = [BASE + 104, BASE + 105, BASE + 106]
        mk = lambda i: [("127.0.0.1", p) for j, p in enumerate(ports) if j != i]  # noqa: E731
        cls.hs = [Harness(n, ports[i], mk(i)) for i, n in enumerate(("机器人房主", "观战甲", "老版本乙"))]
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

    def test_1_bots_and_spectator(self):
        A, W, O = self.hs
        self.assertTrue(A.win.lr_create_room("人机酒馆"))
        rid = A.win.lr_room["id"]
        self.assertTrue(A.win.lr_add_bot("easy"))
        self.assertTrue(A.win.lr_add_bot("hard"))
        self.assertTrue(A.win.lr_add_bot("normal"))
        self.assertTrue(A.win.lr_add_bot("normal"))                                # 4.7.3 起最多 6 人
        self.assertTrue(A.win.lr_add_bot("normal"))
        self.assertFalse(A.win.lr_add_bot("normal"))                               # 座位满了
        bots = [m["id"] for m in A.win.lr_room["members"] if B.is_bot_id(m["id"])]
        for b in bots[-3:]:
            A.win.lr_remove_bot(b)
        self.assertEqual(len(A.win.lr_room["members"]), 3)
        self.assertTrue(self.pump_until(self.hs, lambda: rid in W.win.lr_rooms))
        self.assertTrue(A.win.lr_start())
        g = A.win.lr_game
        self.assertEqual(len(A.win._lr_bots), 2)
        for bot in A.win._lr_bots.values():                                         # 测试里让机器人别磨蹭
            bot.rng.uniform = lambda a, b: 0.0
        self.assertTrue(self.pump(lambda: A.win.lr_client is not None and A.win.lr_client.states >= 1))
        # 开局后广播「游戏中」,观战甲来观战
        A.win._lr_broadcast_room()
        self.assertTrue(self.pump_until(self.hs, lambda: W.win.lr_rooms.get(rid, {}).get("st") == "play"
                                        and W.win.lr_rooms[rid].get("watch")))
        self.assertTrue(W.win.lr_watch(rid))
        self.assertTrue(self.pump(lambda: W.win.lr_client is not None and W.win.lr_client.watch
                                  and W.win.lr_client.states >= 1))
        wc = W.win.lr_client
        self.assertEqual(wc.hand, [])                                               # 观战看不到任何手牌
        self.assertIn(W.id, A.win.lr_room["watchers"])
        self.assertTrue(self.pump(lambda: A.win.lr_client.watchers == 1))
        W.win.lr_win.pages["game"].frame()
        st = C3.liar_scene_state(wc, time.monotonic())
        self.assertTrue(st["watch"])
        self.assertEqual(st["hand"], [])
        self.assertEqual(len(st["seats"]), 3)
        # 观战表情:房主局面里带上,大家都能看到
        W.win.lr_emote(2)
        self.assertTrue(self.pump(lambda: any(r["e"] == 2 for r in A.win.lr_client.reacts)))
        self.assertTrue(self.pump(lambda: any(r["e"] == 2 for r in wc.reacts)))
        # 观战的人不能出牌
        W.win.lr_action("play", {"c": [0]})
        # 快进到结束:真人超时托管,机器人自己想
        for _ in range(3000):
            if g.over:
                break
            if g.phase in ("reveal", "drink") or (g.phase == "play" and g.turn == A.id):
                g.phase_end = 0
            A.win._lr_host_step()
            self.pump_until(self.hs, lambda: False, timeout=0.01)
        self.assertTrue(g.over)
        self.assertTrue(self.pump(lambda: wc.over is not None and A.win.lr_client.over is not None))
        self.assertIs(wc.verified, True)
        self.assertIs(A.win.lr_client.verified, True)
        self.assertIn("stats", A.win.lr_client.over)
        A.win.lr_win.pages["game"].frame()
        W.win.lr_win.pages["game"].frame()
        # 生涯:这一桌只有房主一个真人 → 记成人机局
        st_ = A.win.pet_growth.liar_stats
        self.assertEqual(st_["bot_games"], 1)
        self.assertEqual(st_["games"], 0)
        self.assertEqual(W.win.pet_growth.liar_stats["bot_games"] + W.win.pet_growth.liar_stats["games"], 0)
        W.win.lr_back_to_room()
        self.assertIsNone(W.win.lr_watching)
        A.win._lr_over_t = time.monotonic() - 10
        A.win._lr_host_step()
        self.assertEqual(A.win.lr_room["watchers"], {})
        A.win.lr_leave_room(quiet=True)

    def test_2_devil_room_rejects_old_version(self):
        A, W, O = self.hs
        for h in self.hs:
            if h.win.lr_room is not None:
                h.win.lr_leave_room(quiet=True)
        self.assertTrue(A.win.lr_create_room("恶魔酒馆"))
        rid = A.win.lr_room["id"]
        A.win.lr_set_setting("devil", True)
        self.assertTrue(A.win.lr_room["s"].get("devil"))
        self.assertTrue(self.pump_until(self.hs, lambda: O.win.lr_rooms.get(rid, {}).get("devil")))
        O.win._lr_joining = (rid, time.monotonic() + 8)
        toasts = []
        orig = O.win._lr_toast
        O.win._lr_toast = lambda text: toasts.append(text)
        try:
            O.win.core.send_event("dm", A.id, "lr_join", {"id": rid, "pet": {"sp": "cat"}, "rv": 2})   # 4.6.x
            self.assertTrue(self.pump_until(self.hs, lambda: any("恶魔牌" in x for x in toasts)))
        finally:
            O.win._lr_toast = orig
        self.assertEqual(len(A.win.lr_room["members"]), 1)
        # 普通房间里有旧版本的人时,房主开不了恶魔牌
        A.win.lr_set_setting("devil", False)
        O.win.core.send_event("dm", A.id, "lr_join", {"id": rid, "pet": {"sp": "cat"}, "rv": 2})
        self.assertTrue(self.pump_until(self.hs, lambda: len(A.win.lr_room["members"]) == 2))
        A.win.lr_set_setting("devil", True)
        self.assertFalse(A.win.lr_room["s"].get("devil"))
        for h in self.hs:
            h.win.lr_leave_room(quiet=True)


if __name__ == "__main__":
    unittest.main()
