"""4.7.2 专项测试:
  · 骗子酒馆表情:16 个、旧房主只认 6 个(开局信息 ne)、3D 每局重新计数 / 特写时飘字 / 冷却变灰、😀 快捷按钮
  · 保底发牌:rv=4、每人至少 1 张桌牌或王、牌的总数不变、恶魔牌不被换走、关着时和以前发牌完全一样、核对牌序照样通过
  · 可佩戴称号:成就墙 / 农场赛季(到期摘下)/ 神秘园丁 / 酒馆段位 / 酒馆颁奖;存档键;宠物菜单;随消息发到公开大厅
  · 打字连击 ×N 的弹跳改柔和
  · 联机:保底发牌房间打完一局核对通过、新表情、旧版本进不了 / 看不了保底发牌房间、戴称号发大厅消息对方看得到
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import unittest
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "fakeqt"))
sys.path.insert(0, ROOT)

from miyu import fun                      # noqa: E402
from miyu import titles as TT             # noqa: E402
from miyu.liar import client as LC        # noqa: E402
from miyu.liar import rules as R          # noqa: E402


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class V472EmoteRuleTests(unittest.TestCase):
    def test_sixteen_emotes_and_legacy(self):
        self.assertEqual(len(R.EMOTES), 16)
        self.assertEqual(R.LEGACY_EMOTES, 6)
        self.assertEqual(R.EMOTES[:6], ("😏 我从不骗人", "🤨 你确定?", "😂 哈哈哈", "😰 好紧张", "🍺 干杯!", "👀 我看穿你了"))
        self.assertEqual(len(set(R.EMOTES)), 16)
        g = R.Game([{"id": "a", "nick": "a"}, {"id": "b", "nick": "b"}], seed=1)
        self.assertEqual(g.start_info_for("a")["ne"], 16)
        self.assertIsNone(g.act("a", "emote", {"e": 15}, 10.0))
        self.assertEqual(g.act("a", "emote", {"e": 16}, 20.0), "没有这个表情")
        info = g.start_info_for("a")
        self.assertEqual(LC.LiarClient(info, "a", "a").emote_n, 16)
        old = {k: v for k, v in info.items() if k != "ne"}                       # 4.7.1 房主
        self.assertEqual(LC.LiarClient(old, "a", "a").emote_n, 6)
        self.assertEqual(LC.LiarClient(dict(info, ne=99), "a", "a").emote_n, 16)

    def test_3d_emote_fixes_static(self):
        js = _read("web", "farm3d", "src", "liar3d", "embed.js")
        self.assertIn("seenGid", js)
        self.assertRegex(js, r"if \(\(st\.gid \|\| ''\) !== seenGid\) \{[^}]*seenEmoN = 0;[^}]*seenReactN = 0;")
        self.assertIn("floatReaction(`${who ? who.nick : ''}：${txt}`)", js)        # 特写时飘字
        self.assertIn("emoCoolUntil = now + 1200", js)
        self.assertIn("i >= n", js)                                                # 旧房主:新表情变灰
        self.assertEqual(js.count("send({ t: 'emote', e: i })"), 1)               # 只在 sendEmote 里(带冷却)
        html = _read("assets", "liar3d", "index.html")
        self.assertIn('id="emoQuick"', html)
        self.assertIn('id="emoPop"', html)
        self.assertNotIn("backdrop-filter", html.replace("backdrop-filter:none", ""))
        c3 = _read("miyu", "liar", "canvas3d.py")
        self.assertIn('"emoteN"', c3)


class V472GuaranteeTests(unittest.TestCase):
    def test_settings_and_versions(self):
        self.assertGreaterEqual(R.RULE_VERSION, 4)                    # 4.7.3 起是 5(5~6 人局)
        self.assertEqual(R.clean_settings({"gt": True}), {"think": 30, "gt": True})
        self.assertEqual(R.clean_settings({"gt": 1}), {"think": 30})
        self.assertEqual(R.rule_version_for({}), 2)
        self.assertEqual(R.rule_version_for({"devil": True}), 3)
        self.assertEqual(R.rule_version_for({"gt": True}), 4)
        self.assertEqual(R.rule_version_for({"gt": True, "devil": True}), 4)
        self.assertEqual((R.version_text(4), R.version_text(3)), ("4.7.2", "4.7.0"))
        g = R.Game([{"id": "a", "nick": "a"}, {"id": "b", "nick": "b"}], {"gt": True}, seed=3)
        self.assertTrue(g.guarantee)
        self.assertEqual(g.rv, 4)

    def test_every_hand_has_a_true_card(self):
        before = after = 0
        for seed in range(600):
            sh = "%032x" % (seed * 104729 + 7)
            for n in (2, 3, 4):
                order = [f"p{i}" for i in range(n)]
                for devil in (False, True):
                    h0, t0 = R.deal_round(sh, 2, order, 4, devil, False)
                    h1, t1 = R.deal_round(sh, 2, order, 4, devil, True)
                    self.assertEqual(t0, t1)
                    before += any(not any(c in (t0, R.JOKER) for c in h) for h in h0.values())
                    after += any(not any(c in (t1, R.JOKER) for c in h) for h in h1.values())
                    self.assertTrue(all(len(h) == R.HAND and h == R.sort_hand(h) for h in h1.values()))
                    self.assertEqual(sum(c == R.DEVIL for h in h1.values() for c in h), 1 if devil else 0)
                    pool = Counter(R.DECK)
                    used = Counter(c for h in h1.values() for c in h if c != R.DEVIL)
                    self.assertFalse(used - pool)                                    # 没有凭空多出来的牌
                    # 关着保底 / 旧规则版本:发牌和以前一模一样
                    self.assertEqual(R.deal_round(sh, 2, order, 3, devil, True), R.deal_round(sh, 2, order, 3, devil))
        self.assertGreater(before, 100)
        self.assertEqual(after, 0)

    def test_client_verify_with_guarantee(self):
        roster = [{"id": "a", "nick": "a"}, {"id": "b", "nick": "b"}, {"id": "c", "nick": "c"}]
        g = R.Game(roster, {"gt": True, "think": 20}, seed=12345, now=0.0)
        cl = LC.LiarClient(g.start_info_for("a"), "a", "a", 0.0)
        self.assertTrue(cl.guarantee)
        now = 0.0
        for _ in range(3000):
            if g.over:
                break
            cl.apply_state(g.state_for("a", now), now)
            now += 25.0
            g.tick(now)
        cl.apply_state(g.state_for("a", now), now)
        self.assertTrue(g.over)
        self.assertIs(cl.verified, True)


class V472TitleTests(unittest.TestCase):
    class Farm:
        season_title = "🌾 丰收大亨"
        season_title_week = ""
        mystery_codex_rewarded = True

    def growth(self):
        g = fun.PetGrowth({})
        g.badges = {"k1k": "2026-12-01"}
        g.liar_stats.update({"games": 6, "rating": 1080, "t_bluffs": 2, "t_dodges": 1})
        return g

    def test_owned_groups_and_resolve(self):
        today = dt.date(2026, 12, 10)
        farm = self.Farm()
        farm.season_title_week = "2026-W50"
        g = self.growth()
        groups = dict(TT.owned(g, farm, today))
        self.assertEqual([k for k, _t, _d in groups["🏅 成就墙"]], ["k1k"])
        self.assertEqual([t for _k, t, _d in groups["🌱 萌宠小农场"]], ["🌾 丰收大亨", "神秘园丁"])
        liar = [t for _k, t, _d in groups["🍺 萌宠骗子酒馆"]]
        self.assertEqual(liar, ["🥇黄金老狐狸", "🦊最佳骗子", "🍀命硬"])
        self.assertEqual(TT.resolve("farm:season", g, farm, today), "🌾 丰收大亨")
        self.assertEqual(TT.resolve("farm:season", g, farm, dt.date(2026, 12, 14)), "")     # 下周一到期
        self.assertEqual(TT.resolve("liar:tier", g, farm, today), "🥇黄金老狐狸")
        g.liar_stats["rating"] = 1300
        self.assertEqual(TT.resolve("liar:tier", g, farm, today), "🎩酒馆之王")             # 升段自动跟着变
        self.assertEqual(TT.resolve("k1k", g), "初出茅庐")
        self.assertEqual(TT.resolve("badge:k1k", g), "初出茅庐")
        self.assertEqual(TT.resolve("k10k", g), "")                                       # 没拿到
        self.assertEqual(TT.resolve("liar:award:devils", g), "")
        self.assertEqual(TT.resolve("farm:mystery", g, None), "")
        self.assertEqual(TT.resolve("x" * 80, g), "")
        # 名字旁边最多 8 个字:所有称号都放得下
        from miyu.core import clean_title
        for _n, rows in TT.owned(g, farm, today):
            for _k, t, _d in rows:
                self.assertEqual(clean_title(t), " ".join(t.split()))
        from miyu.farm import farm_config as CFG
        for b in CFG.SEASON_BOARDS:
            self.assertEqual(clean_title(b[3]), b[3])

    def test_placement_games_no_tier_and_saved_keys(self):
        g = fun.PetGrowth({"liar_stats": {"games": 3, "rating": 1200}})
        self.assertEqual(TT.resolve("liar:tier", g), "")                                  # 定级中没有段位称号
        for key in ("farm:season", "liar:tier", "liar:award:bluffs"):
            self.assertEqual(fun.PetGrowth({"title": key}).title, key)
        self.assertEqual(fun.PetGrowth({"title": "hack:xx"}).title, "")
        self.assertEqual(fun.PetGrowth({"title": "k1k"}).title, "")                       # 没拿到的成就
        self.assertEqual(fun.PetGrowth({"title": "k1k", "badges": {"k1k": "x"}}).title, "k1k")
        self.assertEqual(fun.PetGrowth({"title": "liar:" + "x" * 60}).title, "")


class V472StaticTests(unittest.TestCase):
    def test_wiring(self):
        self.assertIn("miyu.titles", _read("MiYu.spec"))
        self.assertIn("tests.test_v472", _read("test.bat"))
        self.assertIn("fill_title_menu", _read("miyu", "window", "petlife.py"))
        self.assertIn("🏷  佩戴称号", _read("miyu", "window", "petlife.py"))
        win = _read("miyu", "liar", "window.py")
        self.assertIn("self.gt_seg", win)
        self.assertIn("🛡 保底发牌", win)
        self.assertIn("self.emo_quick", win)
        from miyu import changelog
        entry = next(e for e in changelog.CHANGELOG if e[0] == "4.7.2")
        self.assertTrue(any("表情" in x for x in entry[2]))
        self.assertTrue(any("称号" in x for x in entry[2]))

    def test_combo_pop_softer(self):
        src = _read("miyu", "fun.py")
        self.assertNotIn("pop = 1.0 + 0.35", src)
        self.assertIn("pop = 1.0 + 0.08 * k * k", src)


class V472NetTests(unittest.TestCase):
    """甲开保底发牌房间、乙加入打完一局;丙装成旧版本进不了也看不了;甲戴称号发大厅消息,乙看得到。"""

    @classmethod
    def setUpClass(cls):
        from tests.test_gui_logic import BASE, Harness, pump_until
        from miyu.window import liar as L
        cls.pump_until = staticmethod(pump_until)
        cls.L = L
        cls._ask = L.ask
        L.ask = lambda *a, **k: True
        ports = [BASE + 110, BASE + 111, BASE + 112]
        mk = lambda i: [("127.0.0.1", p) for j, p in enumerate(ports) if j != i]  # noqa: E731
        cls.hs = [Harness(n, ports[i], mk(i)) for i, n in enumerate(("保底甲", "保底乙", "旧版丙"))]
        assert pump_until(cls.hs, lambda: all(len([p for p in h.win.peers.values() if p.get("online")]) >= 2
                                              for h in cls.hs), timeout=40), "三个节点没连上"

    @classmethod
    def tearDownClass(cls):
        cls.L.ask = cls._ask
        for h in cls.hs:
            h.core.stop()

    def test_1_guarantee_room_emotes_and_gating(self):
        A, Bh, Cc = self.hs
        self.assertTrue(A.win.lr_create_room("保底房"))
        rid = A.win.lr_room["id"]
        A.win.lr_set_setting("gt", True)
        self.assertTrue(A.win.lr_room["s"].get("gt"))
        self.assertTrue(self.pump_until(self.hs, lambda: Bh.win.lr_rooms.get(rid, {}).get("gt") is True))
        # 旧版本(rv=3)想进:被拒
        Cc.win._lr_send(A.id, "lr_join", {"id": rid, "pet": {}, "rv": 3})
        self.pump_until(self.hs, lambda: False, timeout=0.6)
        self.assertNotIn(Cc.id, [m["id"] for m in A.win.lr_room["members"]])
        Bh.win.lr_join(rid)
        self.assertTrue(self.pump_until(self.hs, lambda: len(A.win.lr_room["members"]) == 2))
        self.assertTrue(A.win.lr_start())
        g = A.win.lr_game
        self.assertTrue(g.guarantee)
        self.assertTrue(self.pump_until(self.hs, lambda: Bh.win.lr_client is not None and Bh.win.lr_client.states >= 1))
        self.assertEqual(Bh.win.lr_client.emote_n, 16)
        for pid, h in g.hands.items():
            self.assertTrue(any(c in (g.table, R.JOKER) for c in h), (pid, h, g.table))
        # 旧版本想观战:被拒
        Cc.win._lr_send(A.id, "lr_watch", {"id": rid, "rv": 3})
        self.pump_until(self.hs, lambda: False, timeout=0.6)
        self.assertNotIn(Cc.id, A.win.lr_room.get("watchers") or {})
        # 新表情(第 13 个)
        Bh.win.lr_emote(12)
        self.assertTrue(self.pump_until(self.hs, lambda: any(e["by"] == Bh.id and e["e"] == 12 for e in g.emo)))
        # 2D 牌桌:16 个表情按钮 + 😀 快捷菜单
        page = Bh.win.lr_win.pages["game"]
        self.assertEqual(len(page.emo_btns), 16)
        page._fill_emo_menu()
        self.assertEqual(len(page.emo_menu.actions()), 16)
        for _ in range(4000):
            if g.over:
                break
            if g.phase in ("reveal", "drink", "play"):
                g.phase_end = 0
            A.win._lr_host_step()
            self.pump_until(self.hs, lambda: False, timeout=0.01)
        self.assertTrue(g.over)
        self.assertTrue(self.pump_until(self.hs, lambda: Bh.win.lr_client.over is not None))
        self.assertIs(Bh.win.lr_client.verified, True)
        self.assertIs(A.win.lr_client.verified, True)
        for h in self.hs:
            if h.win.lr_room is not None:
                h.win.lr_leave_room(quiet=True)

    def test_2_wear_title_shows_in_lobby(self):
        A, Bh, _c = self.hs
        fm = getattr(A.win, "farm_model", None)
        self.assertIsNotNone(fm)
        fm.season_title = "🌾 丰收大亨"
        y, w, _ = dt.date.today().isocalendar()
        fm.season_title_week = f"{y}-W{w:02d}"
        from PySide6.QtWidgets import QMenu
        m = QMenu()
        A.win.fill_title_menu(m)
        texts = [a.text() for a in m.actions()]
        self.assertTrue(any("丰收大亨" in t for t in texts), texts)
        self.assertTrue(any(t == "不佩戴" for t in texts))
        A.win.wear_title("farm:season")
        self.assertEqual(A.win.core.title, "🌾 丰收大亨")
        self.assertEqual(A.win.pet_growth.title, "farm:season")
        mid = A.win.core.send_text("lobby", None, "看我的称号")
        self.assertTrue(mid)
        self.assertTrue(self.pump_until(self.hs, lambda: any(
            m.mid == mid for m in (Bh.win.convs.get("lobby").messages if Bh.win.convs.get("lobby") else []))))
        got = next(m for m in Bh.win.convs["lobby"].messages if m.mid == mid)
        self.assertEqual(got.title, "🌾 丰收大亨")
        # 赛季称号过期:下次刷新就不再发
        fm.season_title_week = "2000-W01"
        A.win.refresh_wear_title()
        self.assertEqual(A.win.core.title, "")
        A.win.wear_title("")
        self.assertEqual(A.win.pet_growth.title, "")


if __name__ == "__main__":
    unittest.main()
