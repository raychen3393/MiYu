"""4.8.0 萌宠花园岛专项测试:
  · 规则:颜色遗传、等级与格数、生长与浇水、收获与相邻杂交、授粉与魔法配方、保底、花篮、商店、存档往返
  · 联机(内存假网络):存在感、角色位置、快照、帮浇水 / 采花粉由花圃主人裁判、限频、协议版本、恶意数据
  · 画面:状态构造、花圃顺序大家一致、网页桥接白名单
  · 真联网:三台电脑(真实网络核心 + Qt 替身)一起上岛,帮浇水、采花粉、授粉、首位培育者同步
  · 打包与版本:3D 资源、打包脚本、事件表、PyInstaller、版本号与更新日志
"""
from __future__ import annotations

import json
import os
import random
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "fakeqt"))
sys.path.insert(0, ROOT)

from miyu import changelog, version                                    # noqa: E402
from miyu.garden import garden_config as C                              # noqa: E402
from miyu.garden import garden_scene as S                               # noqa: E402
from miyu.garden.garden_model import (GardenModel, clean_snapshot, plant_stage, plant_trait,  # noqa: E402
                                      snapshot_stage)
from miyu.garden.garden_p2p import (EV_EMOTE, EV_POLLEN_REQ, EV_POS, EV_PRES, EV_SNAP,  # noqa: E402
                                    EV_WATER_REQ, GardenNetworkAdapter, GardenP2PService, clean_pos)

T0 = 1_790_000_000.0          # 2026-09:比现在早,联网测试用真实时钟时这些植物都已开花


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class FixedRng(random.Random):
    """random() 依次返回给定的值,其余照常。"""

    def __init__(self, seq, seed=1):
        super().__init__(seed)
        self.seq = list(seq)

    def random(self):
        return self.seq.pop(0) if self.seq else super().random()


def grown(m: GardenModel, cell: int, sp: str, col: str = "", *, pid: str = "x") -> dict:
    """直接在格子上放一株已经开花的植物。"""
    m._sync_plot_slots()
    m.plots[cell] = m._clean_plant({"id": f"{pid}{cell}", "sp": sp, "col": col, "at": T0 - 10_000, "g": 60}, T0)
    return m.plots[cell]


# ======================================================================== 规则
class GardenRuleTests(unittest.TestCase):
    def test_new_player_gets_seeds_and_first_plant_blooms_in_30s(self):
        m = GardenModel(now=T0)
        self.assertEqual(m.dew, C.START_DEW)
        self.assertEqual(m.seeds, {"daisy|white": 3})
        self.assertEqual(m.plot_count, 6)
        ok, msg, _ = m.plant(0, "daisy|white", now=T0)
        self.assertTrue(ok, msg)
        self.assertEqual(plant_stage(m.plots[0], T0 + 29), 3)
        self.assertEqual(plant_stage(m.plots[0], T0 + 30), C.STAGES)
        # 第二株按真实时长(新人加速 1.5 倍):3 分钟 / 1.5 = 120 秒
        m.plant(1, "daisy|white", now=T0)
        self.assertAlmostEqual(m.plots[1]["g"], 120.0)
        self.assertTrue(m.newbie(T0 + 86400 * 2.9))
        self.assertFalse(m.newbie(T0 + 86400 * 3.1))

    def test_plots_and_levels(self):
        self.assertEqual([C.plots_for_level(lv) for lv in (1, 3, 4, 7, 16, 19, 20)], [6, 6, 8, 10, 16, 18, 18])
        self.assertEqual(C.plots_for_level(20, 6), 24)
        self.assertEqual(C.exp_to_next(5), 300)
        m = GardenModel(now=T0)
        ups = m._gain_exp(60 + 120 + 180)
        self.assertEqual(ups, [2, 3, 4])
        self.assertEqual(m.plot_count, 8)
        self.assertEqual(len(m.plots), 8)

    def test_watering_each_stage_once_and_speeds_up(self):
        m = GardenModel(now=T0)
        m.planted_any = True
        m.start = T0 - 86400 * 10                      # 不是新人
        m.dew = 1000
        m.level = 5
        ok, _msg, _ = m.buy("rose", "white", 1)
        self.assertTrue(ok)
        m.plant(0, "rose|white", now=T0)
        g = m.plots[0]["g"]
        self.assertEqual(g, 15 * 60)
        self.assertTrue(m.water(0, now=T0 + 1)[0])
        self.assertFalse(m.water(0, now=T0 + 2)[0])    # 这一阶段已经浇过
        self.assertAlmostEqual(m.plots[0]["b"], 0.2 * g / 4)
        ok, why = m.apply_friend_water(0, m.plots[0]["id"], now=T0 + 3)
        self.assertFalse(ok)                           # 朋友也不能在同一阶段再浇
        self.assertIn("浇过", why)
        t2 = T0 + g / 4 + 5                            # 下一阶段
        ok, why = m.apply_friend_water(0, m.plots[0]["id"], now=t2)
        self.assertTrue(ok, why)
        self.assertEqual(m.plots[0]["fw"], 1)
        self.assertAlmostEqual(m.plots[0]["b"], 0.2 * g / 4 + 0.3 * g / 4)
        self.assertFalse(m.apply_friend_water(0, "wrong-id", now=t2)[0])

    def test_color_mixing_rules(self):
        rng = random.Random(3)
        def mostly(a, b):
            from collections import Counter
            return Counter(C.mix_colors(a, b, rng) for _ in range(400)).most_common(1)[0][0]
        self.assertEqual(mostly("poppy", "butter"), "tangerine")      # 红 + 黄 → 橘
        self.assertEqual(mostly("poppy", "cornflower"), "plum")       # 红 + 蓝 → 紫
        self.assertEqual(mostly("butter", "cornflower"), "mint")      # 黄 + 蓝 → 薄荷绿
        self.assertEqual(mostly("magenta", "white"), "blush")         # 配白变浅
        self.assertEqual(mostly("sky", "sky"), "sky")
        self.assertEqual(C.mix_colors("sky", "sky", FixedRng([0.5, 0.1])), "cornflower")   # 30% 更深
        self.assertEqual(C.mix_colors("sky", "sky", FixedRng([0.5, 0.9])), "sky")
        for a in C.COLOR_IDS:
            for b in C.COLOR_IDS:
                self.assertIn(C.mix_colors(a, b, rng), C.COLORS)

    def test_harvest_adjacent_hybrid_and_pity(self):
        m = GardenModel(now=T0)
        grown(m, 0, "tulip", "poppy")
        grown(m, 1, "tulip", "butter")
        # 第一次掷到 0.99:不杂交,保底 +1
        ok, _msg, extra = m.harvest(0, now=T0, rng=FixedRng([0.99]))
        self.assertTrue(ok)
        self.assertEqual(extra["hybrids"], [])
        self.assertEqual(m.pity, 1)
        self.assertEqual(m.basket, {"tulip|poppy|": 1})
        self.assertIn("tulip|poppy", m.codex)
        # 保底:连续 10 次失败后第 11 次必成
        m.pity = C.HYBRID_PITY
        grown(m, 0, "tulip", "poppy")
        ok, _msg, extra = m.harvest(0, now=T0, rng=FixedRng([0.99, 0.5, 0.5, 0.5]))
        self.assertEqual(len(extra["hybrids"]), 1)
        self.assertEqual(m.pity, 0)
        self.assertEqual(m.hseeds[-1]["sp"], "tulip")
        # 果蔬不杂交;不相邻的不杂交
        m2 = GardenModel(now=T0)
        grown(m2, 0, "tulip", "poppy")
        grown(m2, 2, "tulip", "butter")
        grown(m2, 3, "carrot")
        _ok, _m, extra = m2.harvest(0, now=T0, rng=FixedRng([0.0]))
        self.assertEqual(extra["hybrids"], [])
        _ok, _m, extra = m2.harvest(3, now=T0, rng=FixedRng([0.0]))
        self.assertEqual(extra["hybrids"], [])
        self.assertIn("carrot|", m2.codex)

    def test_recipes(self):
        m = GardenModel(now=T0)
        rng = random.Random(1)
        self.assertEqual(m.breed(("sunflower", "marigold"), ("forgetmenot", "sky"), cross=False, night=False, rng=rng),
                         ("starflower", "butter", True))
        self.assertEqual(m.breed(("lavender", "lilac"), ("lily", "white"), cross=True, night=True, rng=rng)[0], "moonflower")
        self.assertNotEqual(m.breed(("lavender", "lilac"), ("lily", "white"), cross=True, night=False, rng=rng)[0],
                            "moonflower")                    # 月光花要在夜里
        self.assertEqual(m.breed(("marigold", "marigold"), ("foxglove", "magenta"), cross=True, night=False, rng=rng)[0],
                         "lantern")
        self.assertNotEqual(m.breed(("marigold", "marigold"), ("foxglove", "magenta"), cross=False, night=False,
                                    rng=rng)[0], "lantern")  # 灯笼草要跨玩家
        self.assertEqual(m.breed(("starflower", "butter"), ("moonflower", "white"), cross=True, night=False, rng=rng)[0],
                         "crystal")
        self.assertTrue(C.is_night(0 + 60 * 21))                 # 游戏时间 21 点
        self.assertFalse(C.is_night(60 * 12))

    def test_pollinate_and_first_breeder(self):
        m = GardenModel(now=T0)
        grown(m, 0, "sunflower", "marigold")
        self.assertTrue(m.add_pollen("forgetmenot", "sky", "friend", "小王", now=T0))
        self.assertEqual(m.pollen_taken, 1)
        ok, msg, extra = m.pollinate(0, 0, now=T0, rng=FixedRng([0.1]))
        self.assertTrue(ok, msg)
        self.assertTrue(extra["ok"])
        self.assertEqual((extra["sp"], extra["magic"]), ("starflower", True))
        self.assertFalse(m.pollinate(0, 0, now=T0)[0])          # 每株只能授粉一次
        ok, _msg, hx = m.harvest(0, now=T0, rng=FixedRng([0.99]), me="me", nick="晨")
        self.assertEqual(hx["hybrids"][0]["sp"], "starflower")
        # 种下杂交种子 → 开花收获 → 首位培育者
        idx = len(m.hseeds) - 1
        m.planted_any = True
        self.assertTrue(m.plant(1, hybrid=idx, now=T0)[0])
        m.plots[1]["at"] = T0 - 99999
        _ok, _msg, hx = m.harvest(1, now=T0, rng=FixedRng([0.99]), me="me", nick="晨")
        self.assertEqual(hx["magic"], ["starflower"])
        self.assertEqual(m.first_breeders["starflower"]["pid"], "me")
        self.assertTrue(m.recipe_known("starflower"))
        # 更早的人覆盖;更晚的不覆盖;假数据忽略
        self.assertTrue(m.merge_first_breeder("starflower", {"pid": "zz", "nick": "早鸟", "ts": T0 - 50}))
        self.assertFalse(m.merge_first_breeder("starflower", {"pid": "aa", "nick": "晚到", "ts": T0 + 50}))
        self.assertFalse(m.merge_first_breeder("rose", {"pid": "aa", "ts": 5}))
        self.assertFalse(m.merge_first_breeder("crystal", {"pid": "", "ts": 5}))
        self.assertEqual(m.first_breeders["starflower"]["nick"], "早鸟")

    def test_pollen_limits_and_owner_side(self):
        m = GardenModel(now=T0)
        for i in range(C.POLLEN_MAX):
            self.assertTrue(m.add_pollen("rose", "rose", "p", "好友", now=T0))
            if len(m.pollen) >= C.POLLEN_KEEP:
                break
        self.assertFalse(m.can_take_pollen(T0)[0])
        self.assertTrue(m.can_take_pollen(T0 + 86400 * 2)[0] or len(m.pollen) >= C.POLLEN_KEEP)
        owner = GardenModel(now=T0)
        p = grown(owner, 0, "rose", "white")
        dew = owner.dew
        ok, _why, got = owner.give_pollen(0, p["id"], "req", now=T0)
        self.assertTrue(ok)
        self.assertEqual(got, {"sp": "rose", "col": "white"})
        self.assertEqual(owner.dew, dew + C.POLLEN_OWNER_REWARD)
        self.assertFalse(owner.give_pollen(0, p["id"], "req", now=T0)[0])    # 同一个人同一株一天一次
        self.assertTrue(owner.give_pollen(0, p["id"], "other", now=T0)[0])
        grown(owner, 1, "carrot")
        self.assertFalse(owner.give_pollen(1, owner.plots[1]["id"], "req", now=T0)[0])

    def test_help_water_daily_cap(self):
        m = GardenModel(now=T0)
        dew = m.dew
        for _ in range(C.HELP_WATER_MAX):
            self.assertTrue(m.note_help_water(now=T0))
        self.assertFalse(m.note_help_water(now=T0))
        self.assertEqual(m.dew, dew + C.HELP_WATER_MAX * C.HELP_WATER_REWARD)
        self.assertTrue(m.note_help_water(now=T0 + 86400))

    def test_shop_basket_and_traits(self):
        m = GardenModel(now=T0)
        self.assertFalse(m.buy("rose", "rose")[0])               # 5 级解锁
        self.assertFalse(m.buy("starflower")[0])                 # 魔法植物买不到
        self.assertTrue(m.buy("tulip", "nope", 2)[0])            # 不认识的颜色换成默认色
        self.assertEqual(m.seeds.get("tulip|poppy"), 2)
        m.dew = 5
        self.assertFalse(m.buy("daisy", "white", 1)[0])
        m.basket = {"rose|rose|": 2, "rose|rose|glow": 1}
        self.assertEqual(m.item_price("rose|rose|glow"), 80 * 3)
        cnt, total = m.sell_all()
        self.assertEqual((cnt, total), (2, 160))                 # 稀有的留着
        self.assertTrue(m.keep_seed("rose|rose|glow")[0])
        self.assertEqual(m.seeds["rose|rose"], 1)
        # 稀有特性按植株编号算,每台电脑一样;朋友浇得多几率更高
        hits = sum(1 for i in range(4000) if plant_trait({"id": f"t{i}", "sp": "rose", "fw": 0}))
        hits5 = sum(1 for i in range(4000) if plant_trait({"id": f"t{i}", "sp": "rose", "fw": 9}))
        self.assertTrue(40 < hits < 130, hits)
        self.assertTrue(hits5 > hits * 2.5, (hits, hits5))

    def test_save_roundtrip_and_hostile_save(self):
        m = GardenModel(now=T0)
        grown(m, 0, "rose", "white")
        m.hseeds.append({"sp": "tulip", "col": "mint"})
        m.add_pollen("tulip", "butter", "p", "好友", now=T0)
        m.codex.add("rose|white")
        d = json.loads(json.dumps(m.to_dict()))
        m2 = GardenModel(d, now=T0)
        self.assertEqual(m2.to_dict()["plots"][0]["sp"], "rose")
        self.assertEqual(m2.hseeds, m.hseeds)
        self.assertEqual(len(m2.pollen), 1)
        bad = {"dew": "x", "lv": 999, "plots": [{"sp": "evil"}, "x", {"sp": "rose", "col": "nope", "w": [1, 99, "a"]}],
               "seeds": {"bad|": 5, "daisy|white": -3, "tulip|butter": 2}, "hseeds": [{"sp": "zz"}], "basket": {"x|y|z": 3},
               "fb": {"crystal": {"pid": "a", "ts": "nan"}}, "cache": {"p": 5}}
        m3 = GardenModel(bad, now=T0)
        self.assertEqual(m3.level, C.MAX_LEVEL)
        self.assertIsNone(m3.plots[0])
        self.assertEqual(m3.plots[2]["col"], "rose")
        self.assertEqual(m3.plots[2]["w"], [1])
        self.assertEqual(m3.seeds, {"tulip|butter": 2})
        self.assertEqual(m3.hseeds, [])
        self.assertEqual(m3.first_breeders, {})

    def test_snapshot_sanitizing(self):
        m = GardenModel(now=T0)
        grown(m, 0, "rose", "white")
        m.plant(1, "daisy|white", now=T0)
        snap = m.snapshot(now=T0, nick="晨", pet="fox")
        clean = clean_snapshot(json.loads(json.dumps(snap)), now=T0)
        self.assertEqual(clean["plots"][0]["sp"], "rose")
        self.assertEqual(snapshot_stage(clean["plots"][0], T0, T0), C.STAGES)
        self.assertEqual(snapshot_stage(clean["plots"][1], T0, T0 + 31), C.STAGES)
        self.assertIsNone(clean_snapshot({"plots": "x"}))
        evil = clean_snapshot({"n": 99999, "plots": [{"sp": "evil"}, {"sp": "rose", "col": "x", "pr": 5, "g": -1, "tr": "hack"}],
                               "nick": "A" * 999, "lv": 999, "ts": T0 + 99999}, now=T0)
        self.assertEqual(evil["n"], 24)
        self.assertIsNone(evil["plots"][0])
        self.assertEqual(evil["plots"][1]["pr"], 1.0)
        self.assertEqual(evil["plots"][1]["g"], 1.0)
        self.assertEqual(evil["plots"][1]["tr"], "")
        self.assertEqual(len(evil["nick"]), 20)
        self.assertLessEqual(evil["ts"], T0 + 5)


# ======================================================================== 联机(内存假网络)
class Bus:
    def __init__(self):
        self.nodes: dict[str, "FakeAdapter"] = {}
        self.sent: list[tuple[str, str, str, dict]] = []
        self.queue: list[tuple[str, str, str, dict]] = []

    def flush(self, now=None, mono=None):
        n = 0
        while self.queue and n < 500:
            src, dst, ev, data = self.queue.pop(0)
            node = self.nodes.get(dst)
            if node is not None and node.svc is not None:
                node.svc.on_message(src, ev, json.loads(json.dumps(data)), now=now, mono=mono)
            n += 1


class FakeAdapter(GardenNetworkAdapter):
    def __init__(self, bus: Bus, pid: str, nick: str, pet: str = "cat"):
        self.bus, self.pid, self.nick, self.pet = bus, pid, nick, pet
        self.svc = None
        self.ui: list[tuple[str, dict]] = []
        self.saves = 0
        bus.nodes[pid] = self

    def my_id(self): return self.pid
    def my_nick(self): return self.nick
    def my_pet(self): return self.pet
    def online_peers(self): return {p: {"nick": a.nick} for p, a in self.bus.nodes.items() if p != self.pid}

    def send_to_peer(self, peer_id, msg_type, payload):
        self.bus.sent.append((self.pid, peer_id, msg_type, payload))
        self.bus.queue.append((self.pid, peer_id, msg_type, payload))
        return True

    def save_debounced(self): self.saves += 1
    def on_ui_event(self, kind, payload): self.ui.append((kind, payload))


def make_net(n=2):
    bus = Bus()
    out = []
    for i, (pid, nick) in enumerate([("aaaa", "晨"), ("bbbb", "小王"), ("cccc", "阿美")][:n]):
        ad = FakeAdapter(bus, pid, nick, pet=["cat", "shiba", "bunny"][i])
        m = GardenModel(now=T0)
        ad.svc = GardenP2PService(m, ad)
        out.append(ad)
    return bus, out


class GardenP2PTests(unittest.TestCase):
    def test_presence_snapshots_and_positions(self):
        bus, (a, b) = make_net()
        a.svc.set_in_island(True, mono=0)
        b.svc.set_in_island(True, mono=0)
        bus.flush(now=T0, mono=1)
        self.assertEqual(a.svc.online_islanders(mono=1), ["bbbb"])
        self.assertEqual(b.svc.online_islanders(mono=1), ["aaaa"])
        self.assertIn("aaaa", b.svc.snaps)
        self.assertIn("bbbb", a.svc.snaps)
        self.assertTrue(any(k == "toast" and "来到了花园岛" in p["text"] for k, p in a.ui))
        self.assertEqual(a.svc.send_pos({"a": "bbbb", "x": 1.5, "z": -2, "ry": 0.3, "mv": 1}, mono=1.5), 1)
        bus.flush(now=T0, mono=2)
        self.assertEqual(b.svc.positions["aaaa"]["x"], 1.5)
        self.assertEqual(b.svc.positions["aaaa"]["a"], "bbbb")
        self.assertEqual(a.svc.send_emote(2, mono=2), 1)
        bus.flush(now=T0, mono=2)
        self.assertTrue(any(k == "emote" and p["e"] == 2 for k, p in b.ui))
        # 离岛:位置清掉
        a.svc.set_in_island(False, mono=3)
        bus.flush(now=T0, mono=3)
        self.assertNotIn("aaaa", b.svc.positions)
        self.assertEqual(b.svc.online_islanders(mono=3), [])
        self.assertEqual(a.svc.send_pos({"x": 1, "z": 1, "ry": 0}, mono=3), 0)

    def test_water_request_is_judged_by_owner(self):
        bus, (a, b) = make_net()
        for ad in (a, b):
            ad.svc.set_in_island(True, mono=0)
        b.svc.model.planted_any = True
        b.svc.model.plant(0, "daisy|white", now=time.time())
        b.svc.push_snapshot(mono=0)
        bus.flush(mono=1)
        dew = a.svc.model.dew
        ok, why = a.svc.request_water("bbbb", 0, mono=1)
        self.assertTrue(ok, why)
        self.assertFalse(a.svc.request_water("bbbb", 0, mono=1)[0])   # 还在等回音
        bus.flush(mono=1)
        self.assertEqual(b.svc.model.plots[0]["fw"], 1)
        self.assertEqual(a.svc.model.dew, dew + C.HELP_WATER_REWARD)
        self.assertEqual(a.svc.model.help_water, 1)
        self.assertTrue(any(k == "toast" and "帮你浇了水" in p["text"] for k, p in b.ui))
        # 同一阶段再浇:主人拒绝,没有奖励
        a.svc.snaps["bbbb"]["plots"][0]["id"] = b.svc.model.plots[0]["id"]
        self.assertTrue(a.svc.request_water("bbbb", 0, mono=2)[0])
        bus.flush(mono=2)
        self.assertEqual(a.svc.model.dew, dew + C.HELP_WATER_REWARD)
        self.assertTrue(any(k == "toast" and "没浇成" in p["text"] for k, p in a.ui))
        # 不在线 / 空地
        self.assertFalse(a.svc.request_water("zzzz", 0)[0])
        self.assertFalse(a.svc.request_water("bbbb", 5)[0])

    def test_pollen_request_and_unsolicited_reply_ignored(self):
        bus, (a, b) = make_net()
        for ad in (a, b):
            ad.svc.set_in_island(True, mono=0)
        grown(b.svc.model, 0, "lily", "white", pid="b")
        b.svc.model.planted_any = True
        b.svc.push_snapshot(mono=0)
        bus.flush(mono=1)
        bdew = b.svc.model.dew
        self.assertTrue(a.svc.request_pollen("bbbb", 0, mono=1)[0])
        bus.flush(mono=1)
        self.assertEqual(a.svc.model.pollen[0]["sp"], "lily")
        self.assertEqual(a.svc.model.pollen[0]["nick"], "小王")
        self.assertEqual(b.svc.model.dew, bdew + C.POLLEN_OWNER_REWARD)
        # 没请求过的「回复」不算数(不能凭空塞花粉)
        before = len(a.svc.model.pollen)
        self.assertFalse(a.svc.on_message("bbbb", "gd_pollen_resp",
                                          {"pv": 1, "cell": 3, "ok": True, "sp": "crystal", "col": "sky"}, mono=5))
        self.assertEqual(len(a.svc.model.pollen), before)
        self.assertFalse(a.svc.on_message("bbbb", "gd_water_resp", {"pv": 1, "cell": 0, "ok": True}, mono=5))

    def test_rate_limit_version_and_hostile_payloads(self):
        bus, (a, b) = make_net()
        a.svc.set_in_island(True, mono=0)
        b.svc.set_in_island(True, mono=0)
        bus.flush(mono=0.5)
        self.assertFalse(a.svc.on_message("bbbb", EV_POS, {"pv": 99, "x": 1, "z": 1, "ry": 0}, mono=1))
        self.assertFalse(a.svc.on_message("bbbb", EV_POS, {"pv": 1, "x": float("nan"), "z": 1, "ry": 0}, mono=1))
        self.assertFalse(a.svc.on_message("bbbb", EV_POS, {"pv": 1, "x": 1e9, "z": 1, "ry": 0}, mono=1))
        self.assertFalse(a.svc.on_message("bbbb", EV_EMOTE, {"pv": 1, "e": 999}, mono=1))
        self.assertFalse(a.svc.on_message("bbbb", EV_WATER_REQ, {"pv": 1, "cell": "x", "sid": 1}, mono=1))
        self.assertFalse(a.svc.on_message("aaaa", EV_PRES, {"pv": 1, "in": True}, mono=1))     # 冒充自己
        self.assertFalse(a.svc.on_message("bbbb", "gd_unknown", {"pv": 1}, mono=1))
        self.assertFalse(a.svc.on_message("bbbb", EV_SNAP, {"pv": 1, "plots": "x"}, mono=1))
        ok = sum(1 for i in range(40) if a.svc.on_message("bbbb", EV_POS, {"pv": 1, "x": i * 0.01, "z": 0, "ry": 0},
                                                            mono=10 + i * 0.001))
        self.assertEqual(ok, C.RATE_LIMITS["gd_pos"])
        self.assertIsNone(clean_pos({"x": True, "z": 0, "ry": 0}))
        self.assertEqual(clean_pos({"a": "x" * 999, "x": 1, "z": 2, "ry": 3, "mv": 5})["a"], "")

    def test_snapshot_pushes_are_coalesced_not_dropped(self):
        bus, (a, b) = make_net()
        a.svc.set_in_island(True, mono=0)
        b.svc.set_in_island(True, mono=0)
        bus.flush(mono=0.1)
        b.svc._last_push = -1e9
        self.assertEqual(b.svc.push_snapshot(mono=10), 1)
        b.svc.model.plant(0, "daisy|white", now=time.time())
        self.assertEqual(b.svc.push_snapshot(mono=10.1), 0)     # 太密:先记下
        self.assertTrue(b.svc._push_due)
        bus.flush(mono=10.1)
        self.assertIsNone(a.svc.snaps["bbbb"]["plots"][0])
        b.svc.tick(mono=10.2)
        self.assertTrue(b.svc._push_due)                        # 间隔还不够
        b.svc.tick(mono=10.6)
        self.assertFalse(b.svc._push_due)
        bus.flush(mono=10.6)
        self.assertEqual(a.svc.snaps["bbbb"]["plots"][0]["sp"], "daisy")

    def test_presence_changes_are_never_lost(self):
        bus, (a, b) = make_net()
        a.svc.set_in_island(True, mono=100)
        b.svc.set_in_island(True, mono=100)
        bus.flush(mono=100.1)
        self.assertEqual(b.svc.online_islanders(mono=100.2), ["aaaa"])
        a.svc.set_in_island(False, mono=100.2)                  # 刚发过:先记下,不发
        self.assertIn("bbbb", a.svc._pres_due)
        bus.flush(mono=100.2)
        self.assertEqual(b.svc.online_islanders(mono=100.3), ["aaaa"])
        a.svc.tick(mono=100.9)
        bus.flush(mono=100.9)
        self.assertEqual(b.svc.online_islanders(mono=101), [])
        self.assertEqual(a.svc._pres_due, set())

    def test_first_breeder_gossip(self):
        bus, (a, b) = make_net()
        b.svc.model.merge_first_breeder("lantern", {"pid": "bbbb", "nick": "小王", "ts": T0})
        b.svc.announce_presence(mono=0)
        bus.flush(mono=1)
        self.assertEqual(a.svc.model.first_breeders["lantern"]["nick"], "小王")
        self.assertTrue(a.svc.model.recipe_known("lantern"))

    def test_request_timeout(self):
        bus, (a, b) = make_net()
        a.svc.set_in_island(True, mono=0)
        b.svc.set_in_island(True, mono=0)
        b.svc.model.planted_any = True
        b.svc.model.plant(0, "daisy|white", now=time.time())
        b.svc.push_snapshot(mono=0)
        bus.flush(mono=0)
        self.assertTrue(a.svc.request_water("bbbb", 0, mono=1)[0])
        bus.queue.clear()                                   # 回复丢了
        a.svc.tick(mono=1 + C.REQUEST_TIMEOUT + 1)
        self.assertEqual(a.svc.pending, {})
        self.assertTrue(any(k == "toast" and "没有回应" in p["text"] for k, p in a.ui))


# ======================================================================== 画面状态与桥接
class GardenSceneTests(unittest.TestCase):
    def test_bed_order_is_the_same_everywhere(self):
        self.assertEqual(S.bed_order("b", ["a", "c"], ["z", "a"]), ["a", "b", "c", "z"])
        self.assertEqual(S.bed_order("a", ["b", "c"], ["z"]), ["a", "b", "c", "z"])
        self.assertEqual(len(S.bed_order("a", [f"p{i}" for i in range(20)], [])), C.MAX_BEDS)

    def test_build_state(self):
        bus, (a, b) = make_net()
        for ad in (a, b):
            ad.svc.set_in_island(True, mono=0)
        b.svc.model.planted_any = True
        grown(b.svc.model, 1, "rose", "white", pid="b")
        b.svc.push_snapshot(mono=0)
        b.svc.announce_presence(mono=0)
        bus.flush(mono=0.5)
        m = a.svc.model
        grown(m, 0, "tulip", "poppy")
        m.basket = {"rose|rose|glow": 1}
        a.svc.islanders["bbbb"]["seen"] = time.monotonic() - C.PRESENCE_STALE - 5   # 很久没收到 B 的存在感
        st = S.build_state(m, a.svc, me="aaaa", nick="晨", pet="cat", now=T0)
        self.assertEqual([x["owner"] for x in st["beds"]], ["aaaa", "bbbb"])  # 不在线的好友:花圃照样摆着(最后的样子)
        self.assertFalse(st["beds"][1]["online"])
        a.svc.islanders["bbbb"]["seen"] = time.monotonic()
        st = S.build_state(m, a.svc, me="aaaa", nick="晨", pet="cat", now=T0)
        self.assertEqual([x["owner"] for x in st["beds"]], ["aaaa", "bbbb"])
        self.assertTrue(st["beds"][1]["online"])
        self.assertTrue(st["beds"][0]["mine"])
        self.assertEqual(st["beds"][0]["cells"][0]["st"], C.STAGES)
        self.assertEqual(st["beds"][1]["cells"][1]["sp"], "rose")
        self.assertEqual(st["seeds"][0]["key"], "daisy|white")
        self.assertEqual(st["basket"][0]["price"], 240)
        self.assertEqual(st["hud"]["hw"], C.HELP_WATER_MAX)
        self.assertEqual(len(st["catalog"]), len(C.SPECIES))
        self.assertEqual(set(st["codex"]["magic"]), {"starflower", "moonflower", "lantern", "crystal"})
        js = S.dumps(st)
        self.assertNotIn("<", js)
        json.loads(js)

    def test_parse_bridge_whitelist(self):
        P = lambda d: S.parse_bridge(S.BRIDGE_PREFIX + json.dumps(d))     # noqa: E731
        self.assertEqual(P({"t": "ready"}), {"t": "ready"})
        self.assertEqual(P({"t": "move", "a": "x", "x": 1, "z": 2, "ry": 0.5, "mv": 1})["mv"], 1)
        self.assertIsNone(P({"t": "move", "a": "x", "x": 1e6, "z": 2, "ry": 0}))
        self.assertEqual(P({"t": "act", "op": "plant", "cell": 2, "key": "daisy|white"})["key"], "daisy|white")
        self.assertEqual(P({"t": "act", "op": "plant", "cell": 2, "h": 0})["h"], 0)
        self.assertIsNone(P({"t": "act", "op": "plant", "cell": 2, "key": "evil|x"}))
        self.assertIsNone(P({"t": "act", "op": "plant", "cell": 99, "key": "daisy|white"}))
        self.assertIsNone(P({"t": "act", "op": "plant", "cell": True, "key": "daisy|white"}))
        self.assertIsNone(P({"t": "act", "op": "water", "cell": 1}))           # 没写主人
        self.assertEqual(P({"t": "act", "op": "water", "cell": 1, "owner": "bb"})["owner"], "bb")
        self.assertIsNone(P({"t": "act", "op": "rm_rf", "cell": 1}))
        self.assertEqual(P({"t": "act", "op": "buy", "sp": "tulip", "col": "poppy", "n": 5})["n"], 5)
        self.assertIsNone(P({"t": "act", "op": "buy", "sp": "tulip", "col": "nope", "n": 5}))
        self.assertIsNone(P({"t": "act", "op": "buy", "sp": "tulip", "n": 500}))
        self.assertIsNone(P({"t": "act", "op": "pollinate", "cell": 1, "i": 99}))
        self.assertIsNone(P({"t": "act", "op": "sell", "item": "evil|x"}))
        self.assertEqual(P({"t": "emote", "e": 3}), {"t": "emote", "e": 3})
        self.assertIsNone(P({"t": "emote", "e": 99}))
        self.assertIsNone(S.parse_bridge("OTHER:" + json.dumps({"t": "ready"})))
        self.assertIsNone(S.parse_bridge(S.BRIDGE_PREFIX + "{" * 2000))


# ======================================================================== 打包、事件表与版本
class GardenPackagingTests(unittest.TestCase):
    def test_version_and_changelog_480(self):
        self.assertEqual(version.VERSION, "4.8.0")
        self.assertEqual(changelog.CHANGELOG[0][0], "4.8.0")
        notes = "\n".join(changelog.CHANGELOG[0][2])
        self.assertIn("萌宠花园岛", notes)
        self.assertIn("杂交", notes)

    def test_assets_build_and_spec(self):
        html = _read("assets", "garden3d", "index.html")
        self.assertIn('src="garden3d.bundle.js"', html)
        self.assertNotIn("http://", html.replace("http://www.w3.org", ""))
        self.assertNotIn("https://", html)
        build = _read("web", "farm3d", "build.mjs")
        self.assertIn("src/garden3d/embed.js", build)
        self.assertIn("garden3d.bundle.js", build)
        spec = _read("MiYu.spec")
        for mod in ("miyu.garden.garden_model", "miyu.garden.garden_p2p", "miyu.garden.garden_window", "miyu.window.garden"):
            self.assertIn(f'"{mod}"', spec)
        gi = _read(".gitignore")
        self.assertIn("assets/garden3d/garden3d.bundle.js", gi)
        self.assertIn("tests.test_v480", _read("test.bat"))
        embed = _read("web", "farm3d", "src", "garden3d", "embed.js")
        self.assertIn("GARDEN3D:", embed)
        self.assertNotIn("fetch(", embed)
        self.assertNotIn("XMLHttpRequest", embed)
        plants = _read("web", "farm3d", "src", "garden3d", "plants.js")
        for sid in C.SPECIES:
            self.assertTrue(f"{sid}:" in plants or f"{sid}(ctx)" in plants or f"'{sid}'" in plants, sid)
        for cid, (_n, hx) in C.COLORS.items():
            self.assertIn(f"{cid}: 0x{hx[1:]}", plants)

    def test_events_registered(self):
        from miyu.window.events import EVENTS
        from miyu.garden.garden_p2p import ALL_GARDEN_EVENTS
        for ev in ALL_GARDEN_EVENTS:
            self.assertEqual(EVENTS[ev], (True, "peer+name", "_ev_garden"))

    def test_storage_garden_file(self):
        import tempfile
        from miyu import storage
        with tempfile.TemporaryDirectory() as d:
            st = storage.AccountStore(d)
            self.assertEqual(st.load_garden(), {})
            m = GardenModel(now=T0)
            self.assertTrue(st.save_garden(m.to_dict()))
            self.assertEqual(GardenModel(st.load_garden(), now=T0).seeds, m.seeds)
            st.wipe()
            self.assertEqual(st.load_garden(), {})


# ======================================================================== 真联网:三台电脑一起上岛
class GardenNetTests(unittest.TestCase):
    """真实网络核心 + Qt 替身:三个人进花园岛、看到彼此的花圃和走动、帮浇水、采花粉、授粉。"""

    @classmethod
    def setUpClass(cls):
        from tests.test_gui_logic import BASE, Harness, pump_until
        cls.pump_until = staticmethod(pump_until)
        ports = [BASE + 141, BASE + 142, BASE + 143]
        mk = lambda i: [("127.0.0.1", p) for j, p in enumerate(ports) if j != i]  # noqa: E731
        cls.hs = [Harness(n, ports[i], mk(i)) for i, n in enumerate(("园丁甲", "园丁乙", "园丁丙"))]
        assert pump_until(cls.hs, lambda: all(len([p for p in h.win.peers.values() if p.get("online")]) >= 2
                                              for h in cls.hs), timeout=40), "三个节点没连上"

    @classmethod
    def tearDownClass(cls):
        for h in cls.hs:
            if h.win.garden_win is not None:
                h.win.garden_window_closed()
            h.core.stop()

    def test_garden_together(self):
        A, B, Cc = self.hs
        pu = self.pump_until
        for h in (A, B):
            h.win.open_garden()
        self.assertIsNotNone(A.win.garden_win)
        self.assertIsNotNone(A.win.garden_win.fallback)          # 替身环境没有 WebEngine:显示提示面板
        self.assertTrue(pu(self.hs, lambda: B.id in A.win.garden_p2p.online_islanders()
                           and A.id in B.win.garden_p2p.online_islanders()))
        # B 种花 → A 看到 B 的花圃
        B.win.garden_act({"t": "act", "op": "plant", "cell": 0, "key": "daisy|white"})
        self.assertIsNotNone(B.win.garden_model.plots[0])
        B.win._garden_snap_timer.timeout.emit()                 # 防抖计时器到点(替身 Qt 的计时器不会自己走)
        self.assertTrue(pu(self.hs, lambda: (B.win._tick_garden(0),
                                             (A.win.garden_p2p.snaps.get(B.id) or {}).get("plots", [None])[0])[1]
                           is not None))
        st = S.build_state(A.win.garden_model, A.win.garden_p2p, me=A.id, nick="园丁甲", pet="cat")
        self.assertEqual(sorted(x["owner"] for x in st["beds"]), sorted([A.id, B.id]))
        # A 帮 B 浇水:B 的电脑裁判,A 拿奖励
        dew = A.win.garden_model.dew
        A.win.garden_act({"t": "act", "op": "water", "owner": B.id, "cell": 0})
        self.assertTrue(pu(self.hs, lambda: B.win.garden_model.plots[0]["fw"] == 1))
        self.assertTrue(pu(self.hs, lambda: A.win.garden_model.dew == dew + C.HELP_WATER_REWARD))
        # 走动:A 发位置,B 收到
        A.win.garden_move({"t": "move", "a": B.id, "x": 0.4, "z": 1.8, "ry": 0.2, "mv": 0})
        self.assertTrue(pu(self.hs, lambda: B.win.garden_p2p.positions.get(A.id, {}).get("x") == 0.4))
        # B 的花开了:A 采花粉,给自己开花的向日葵授粉 → 星星花配方
        p = B.win.garden_model.plots[0]
        p["sp"], p["col"], p["at"] = "forgetmenot", "sky", time.time() - 99999
        B.win.garden_p2p.push_snapshot()                        # 刚推过一次的话会合并,由心跳补发
        self.assertTrue(pu(self.hs, lambda: (B.win._tick_garden(0),
                                             A.win.garden_p2p.snaps[B.id]["plots"][0]["sp"] == "forgetmenot")[1]))
        A.win.garden_act({"t": "act", "op": "pollen", "owner": B.id, "cell": 0})
        self.assertTrue(pu(self.hs, lambda: len(A.win.garden_model.pollen) == 1))
        grown(A.win.garden_model, 0, "sunflower", "marigold", pid="A")
        A.win.garden_rng = FixedRng([0.05])
        A.win.garden_act({"t": "act", "op": "pollinate", "cell": 0, "i": 0})
        self.assertEqual(A.win.garden_model.plots[0]["hy"]["sp"], "starflower")
        A.win.garden_act({"t": "act", "op": "harvest", "cell": 0})
        self.assertEqual(A.win.garden_model.hseeds[-1]["sp"], "starflower")
        # 丙不在岛上:不收位置,但关窗后 A 离岛能被 B 看到
        self.assertNotIn(A.id, Cc.win.garden_p2p.positions)
        self.assertIn("self.w.garden_window_closed()", _read("miyu", "garden", "garden_window.py"))
        A.win.garden_window_closed()                            # 关窗口时 closeEvent 做的事(替身 Qt 不会触发 closeEvent)
        self.assertIsNone(A.win.garden_win)
        self.assertTrue(pu(self.hs, lambda: (A.win._tick_garden(0), A.id not in B.win.garden_p2p.online_islanders())[1]))
        st = S.build_state(B.win.garden_model, B.win.garden_p2p, me=B.id, nick="园丁乙", pet="shiba")
        bed = next(x for x in st["beds"] if x["owner"] == A.id)  # 离岛的人:花圃按最后的样子摆着
        self.assertTrue(bed["cells"])
        self.assertTrue(A.win.garden_model.to_dict()["hseeds"])


if __name__ == "__main__":
    unittest.main()
