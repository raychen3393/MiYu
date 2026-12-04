"""
4.5.6 回归测试：
  一、「萌宠保卫战」「萌宠大战捣蛋怪」及其排行榜下线（旧排行卡仍能验签、旧存档字段透传、旧聊天卡片只读）
  二、偷菜被抓罚款按全额扣，没钱变成欠款（最低 -450），欠款期间不能偷菜
  三、农场展台点一下出全息投影
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAKEQT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fakeqt")
for p in (ROOT, FAKEQT):
    if p not in sys.path:
        sys.path.insert(0, p)

from miyu import crypto as C  # noqa: E402
from miyu import fun  # noqa: E402
from miyu import petrank as PR  # noqa: E402
from miyu.farm import farm_config as CFG  # noqa: E402
from miyu.farm.farm_model import FarmModel  # noqa: E402


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


RETIRED_ACCS = ("carrot_hat", "td_crown", "syn_halo", "owl_goggles", "sun_shades", "owl_lantern", "pvz_helmet",
                "trouble_crown")


class RetiredGamesTests(unittest.TestCase):
    NOW = 1_790_000_100_000

    def _old_card(self, ident, wear=("bow",)):
        """模拟 4.5.5 及以前的好友：卡上带 tb / pb，并且连这两项一起签名。"""
        c = PR.make_card(ident.pub.hex(), "老版本好友", "cat", "团团", 5000, PR.week_key(), 4000, list(wear),
                         1_790_000_000_000)
        c["tb"], c["pb"] = 3200, 2900
        return PR.sign_card(c, ident)

    def test_old_signed_cards_with_tb_pb_still_verify_and_rank(self):
        a = C.Identity()
        raw = self._old_card(a)
        card = PR.clean_card(raw, now_ms=self.NOW)
        self.assertIsNotNone(card, "带 tb/pb 的旧版排行卡必须照常通过验签")
        cards = {card["id"]: card}
        self.assertEqual(PR.standings(cards, None, "level")[0]["id"], card["id"])
        self.assertEqual(PR.standings(cards, None, "week")[0]["id"], card["id"])
        # 排行行里不再有 td / pvz 分数
        row = PR.standings(cards, None, "level")[0]
        self.assertNotIn("tb", row)
        self.assertNotIn("pb", row)
        # 伪造：改了 tb 签名就对不上
        self.assertIsNone(PR.clean_card(dict(raw, tb=999_999), now_ms=self.NOW))
        # 本机新卡不再写 tb / pb
        mine = PR.make_card(a.pub.hex(), "我", "cat", "团团", 100, PR.week_key(), 0, [])
        self.assertNotIn("tb", mine)
        self.assertNotIn("pb", mine)

    def test_cards_wearing_retired_accessories_still_verify(self):
        a = C.Identity()
        for aid in RETIRED_ACCS:
            self.assertIn(aid, fun.ACC_BY_ID, f"{aid} 定义必须保留")
        card = PR.clean_card(self._old_card(a, wear=("td_crown", "pvz_helmet")), now_ms=self.NOW)
        self.assertIsNotNone(card)
        self.assertEqual(card["wear"], ["td_crown", "pvz_helmet"])

    def test_rank_ui_and_lobby_have_no_td_pvz(self):
        from miyu import arcade
        src = _read("miyu", "window", "petrank.py")
        self.assertNotIn('("td", "保卫萌宠")', src)
        self.assertNotIn('("pvz", "萌宠大战")', src)
        self.assertNotRegex(src, r"td_best|pvz_best")
        self.assertEqual([g["key"] for g in arcade.ARCADE_GAMES], ["merge", "snack", "cloud", "farm"])
        # 8 件装扮变绝版：说明不再给获取方式
        hints = {a[0]: a[3] for a in arcade.ARCADE_EXCLUSIVE_ACCS}
        for aid in RETIRED_ACCS:
            self.assertEqual(hints[aid], arcade.RETIRED_ACC_HINT)
        self.assertEqual(set(RETIRED_ACCS), set(arcade.RETIRED_ACCS))

    def test_legacy_save_fields_pass_through(self):
        legacy = {
            "td_best": 4321, "td_waves": 17, "pvz_best": 3456, "pvz_waves": 12,
            "td_save": {"wave": 7, "score": 900, "towers": [[3, 2, "cat", 2]]},
            "pvz_save": {"wave": 3, "sun": 150},
            "td_synergies": ["superconduct"], "td_monsters": ["slime"], "td_achievements": ["first_clear"],
            "td_challenges_done": 3, "pvz_monsters": ["football"], "pvz_achievements": ["first_clear"],
            "pvz_nm_scenes": ["day"], "pvz_challenges_done": 2, "pvz_defends_won": 5,
        }
        d = dict(legacy, xp=777, name="团团", merge_best=1500)
        g = fun.PetGrowth(d)
        self.assertFalse(hasattr(g, "td_best"))
        out = g.to_dict()
        for k, v in legacy.items():
            self.assertEqual(out[k], v, k)
        self.assertEqual((out["xp"], out["name"], out["merge_best"]), (777, "团团", 1500))
        # 读写两轮仍保持；改动 to_dict 的结果不影响内部副本
        out["td_save"]["wave"] = 99
        self.assertEqual(fun.PetGrowth(g.to_dict()).to_dict()["td_save"]["wave"], 7)
        # 新存档没有这些字段
        self.assertFalse(any(k.startswith(("td_", "pvz_")) for k in fun.PetGrowth().to_dict()))

    def test_retired_chat_cards_render_without_buttons(self):
        from miyu import cards
        from miyu.widgets import Msg
        made = []
        orig = cards.button
        cards.button = lambda *a, **k: made.append(a[0] if a else "") or orig(*a, **k)
        try:
            for card in (
                {"type": "score", "g": "td", "s": 3200, "pn": "小狐", "sp": "fox", "lv": 12, "wear": [], "rep": "x"},
                {"type": "score", "g": "pvz", "s": 2900, "pn": "小狐", "sp": "fox", "lv": 12, "wear": []},
                {"type": "td_map", "pv": 1, "author": "甲", "map": {"name": "图", "theme": "lawn", "path_len": 20}},
                {"type": "pvz_def", "pv": 1, "author": "乙", "def": {"name": "阵", "plants": [], "spent": 0}},
            ):
                made.clear()
                w = cards.make_card(Msg("旧卡片", card=card), {})
                self.assertIsNotNone(w, card["type"])
                self.assertEqual(made, [], f"{card['type']}/{card.get('g')} 不应再画按钮")
            made.clear()
            cards.make_card(Msg("合成", card={"type": "score", "g": "merge", "s": 10, "pn": "a", "sp": "cat",
                                              "lv": 1, "wear": []}), {})
            self.assertTrue(made, "正常游戏的战绩卡照常有按钮")
        finally:
            cards.button = orig

    def test_retired_card_actions_only_show_offline_tip(self):
        from miyu.widgets import Msg
        from miyu.window import games as G
        tips = []
        orig_info = G.info
        G.info = lambda _p, title, text: tips.append((title, text))
        launched = []

        class _W:
            launch_arcade_game = lambda self, *a, **k: launched.append(a)            # noqa: E731
            _watch_score_card_replay = G.GamesMixin._watch_score_card_replay

        try:
            w = _W()
            for card, action in (
                ({"type": "td_map", "map": {}}, "play_td_map"), ({"type": "td_map", "map": {}}, "td_map_lb"),
                ({"type": "pvz_def", "def": {}}, "play_pvz_def"), ({"type": "pvz_def", "def": {}}, "pvz_def_lb"),
                ({"type": "score", "g": "td"}, "challenge"), ({"type": "score", "g": "pvz"}, "challenge_seed"),
                ({"type": "score", "g": "td", "rep": "x"}, "watch_replay"),
            ):
                tips.clear()
                G.GamesMixin.on_card_action(w, Msg("x", card=card), action, card)
                self.assertEqual(len(tips), 1, (card, action))
                self.assertIn("已下线", tips[0][1])
            self.assertEqual(launched, [])
        finally:
            G.info = orig_info

    def test_no_code_imports_removed_games(self):
        for p in ("td", "pvz"):                         # 本机旧的 __pycache__ 残留不算，只看源码
            d = os.path.join(ROOT, "miyu", p)
            left = [f for _b, _d, fs in os.walk(d) for f in fs if f.endswith(".py")] if os.path.isdir(d) else []
            self.assertEqual(left, [], d)
        for f in ("pettd.py", "petpvz.py"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, "miyu", f)))
        pat = re.compile(r"miyu\.(td|pvz)\b|from \.+(td|pvz)\b|\bpettd\b|\bpetpvz\b|show_td_game|show_pvz_game")
        for base, _dirs, files in os.walk(os.path.join(ROOT, "miyu")):
            for f in files:
                if f.endswith(".py") and f != "changelog.py":
                    self.assertIsNone(pat.search(_read(base, f)), os.path.join(base, f))
        self.assertIsNone(pat.search(_read("MiYu.spec")))
        bat = _read("test.bat")
        self.assertNotIn("test_td30", bat)
        self.assertNotIn("test_pvz30", bat)
        self.assertIn("tests.test_arcade_common", bat)
        self.assertIn("tests.test_v456", bat)
        # 鸭鸭杀里同名的 tb（任务进度）不受影响
        self.assertIn("tb", _read("miyu", "duck", "rules.py"))


class FarmDebtTests(unittest.TestCase):
    T0 = _dt.datetime(2026, 12, 4, 10, 0).timestamp()

    def _caught(self, m: FarmModel, plot: int = 3, crop: str = "radish"):
        self.assertTrue(m.reserve_request("steal", "host", plot, now=self.T0)[0])
        return m.apply_steal_response("host", "主人", {"caught": True, "plot": plot, "crop": crop, "fine": 10 ** 9},
                                      now=self.T0)

    def _big_crop(self) -> str:
        return max(CFG.CROP_BY_ID, key=CFG.guard_fine_amount)

    def test_fine_goes_negative(self):
        crop = self._big_crop()
        fine = CFG.guard_fine_amount(crop)
        self.assertEqual(CFG.MAX_DEBT, 450)
        self.assertLessEqual(fine, CFG.MAX_DEBT)
        m = FarmModel(now=self.T0)
        m.gold = 0
        r = self._caught(m, crop=crop)
        self.assertEqual((r["paid"], m.gold), (fine, -fine))
        m2 = FarmModel(now=self.T0)
        m2.gold = 100
        self._caught(m2, crop=crop)
        self.assertEqual(m2.gold, 100 - fine)
        self.assertIn(f"欠款 {fine - 100}💰", m2.activity_log[-1]["t"])
        self.assertEqual(CFG.gold_text(-350), "欠款 350💰")
        self.assertEqual(CFG.gold_text(1234), "💰 1,234")

    def test_debt_blocks_stealing(self):
        m = FarmModel(now=self.T0)
        m.gold = -1
        ok, msg = m.can_attempt_steal(now=self.T0)
        self.assertFalse(ok)
        self.assertIn("先还清欠款", msg)
        ok, msg = m.reserve_request("steal", "host", 2, now=self.T0)
        self.assertFalse(ok)
        self.assertEqual(m.pending_count("steal", now=self.T0), 0)
        # 帮浇水不受影响
        self.assertTrue(m.reserve_request("water", "host", 2, now=self.T0)[0])
        m.gold = 0
        self.assertTrue(m.can_attempt_steal(now=self.T0)[0])

    def test_debt_never_below_floor_even_with_several_pending(self):
        crop = self._big_crop()
        m = FarmModel(now=self.T0)
        m.gold = 0
        for p in (3, 4):
            self.assertTrue(m.reserve_request("steal", "host", p, now=self.T0)[0])
        for p in (3, 4):
            m.apply_steal_response("host", "主人", {"caught": True, "plot": p, "crop": crop, "fine": 10 ** 9},
                                   now=self.T0)
        self.assertEqual(m.gold, -CFG.MAX_DEBT)

    def test_debt_save_roundtrip_and_clamp(self):
        m = FarmModel(now=self.T0)
        m.gold = -300
        self.assertEqual(FarmModel(m.to_dict(now=self.T0), now=self.T0).gold, -300)
        d = m.to_dict(now=self.T0)
        d["gold"] = -99999
        self.assertEqual(FarmModel(d, now=self.T0).gold, -450)

    def test_debt_relief_planting_and_purchases(self):
        m = FarmModel(now=self.T0)
        m.gold = -450
        for k in list(m.normal_inv):
            m.normal_inv.pop(k)
        self.assertTrue(m.is_bankrupt())
        ok, msg, info = m.plant(0, "radish", "normal", now=self.T0)
        self.assertTrue(ok, msg)
        self.assertTrue(info["free_relief"])
        self.assertEqual(m.gold, -450)
        # 收获卖出后余额回升
        pl = m.plots[0]
        pl.outcome = "normal"
        t_ripe = self.T0 + pl.duration_s + 5
        ok, msg, _ = m.harvest(0, now=t_ripe)
        self.assertTrue(ok, msg)
        before = m.gold
        gained = m.sell_all()["total_gold"]
        self.assertGreater(gained, 0)
        self.assertEqual(m.gold, before + gained)
        # 欠款时花钱的都被拒绝，不报错
        m.gold = -10
        decor = next(iter(CFG.FARM_DECOR_BY_ID))
        self.assertFalse(m.buy_decor(decor, now=self.T0)[0])
        self.assertFalse(m.buy_mystery_seed("me", now=self.T0)[0])
        self.assertFalse(m.can_plant(1, "radish", "fertile")[0])
        self.assertEqual(m.gold, -10)


class ShowcaseHologramTests(unittest.TestCase):
    def test_hologram_wired_in_3d_sources(self):
        holo = _read("web", "farm3d", "src", "hologram.js")
        world = _read("web", "farm3d", "src", "world.js")
        embed = _read("web", "farm3d", "src", "embed.js")
        cam = _read("web", "farm3d", "src", "fixedcam.js")
        self.assertIn("export function createHologram", holo)
        self.assertIn("import { createHologram } from './hologram.js'", world)
        for k in ("toggleHolo", "closeHolo", "holo.active"):
            self.assertIn(k, world)
        self.assertIn("fcam.focus(", embed)
        self.assertIn("fcam.unfocus()", embed)
        self.assertIn("send({ t: 'showcase_click', i: h.slot })", embed)   # 点信息卡才打开详情卡
        self.assertIn("focus(target", cam)
        self.assertIn("unfocus()", cam)
        # 3D 规矩：不加真实灯光、不用 pow、不引入 OrbitControls、不联网
        for bad in ("PointLight", "SpotLight", "DirectionalLight", "pow(", "OrbitControls"):
            self.assertNotIn(bad, holo)
        self.assertNotRegex(holo, r"https?://")
        # 4.5.7 全息特效升级守卫：深度预通防穿插、柔光星尘、品质与变异色板、姿态同步、信息卡边界保护
        for feat in ("DEPTH_VS", "polygonOffset", "syncPose", "RARITY_THEME", "TRAIT_OVERRIDE",
                     "makeSparkleTexture", "makeOuterRingTexture", "scanRing", "orbitGroup", "emitterFlare"):
            self.assertIn(feat, holo)
        self.assertIn("isGold ? 1 : 0", embed)
        self.assertIn("isRainbow ? 'rainbow' : ''", embed)

    def test_showcase_state_carries_rarity(self):
        from miyu.farm import farm_scene3d as S3

        class _M:
            def showcase_exhibits(self):
                return [{"crop": "galaxy_fruit", "size": "normal", "traits": ["rainbow"], "mystery": False},
                        {"crop": "radish", "size": "giant", "traits": [], "mystery": False}]

        st = S3.showcase_state(_M(), None)
        self.assertEqual([x["rarity"] for x in st], ["mythic", CFG.CROP_BY_ID["radish"].rarity])
        snap = {"showcase": [{"c": "firework_cactus", "z": "g", "t": [], "ms": True}]}
        self.assertEqual(S3.showcase_state(_M(), snap)[0]["rarity"], "mythic")


if __name__ == "__main__":
    unittest.main()
