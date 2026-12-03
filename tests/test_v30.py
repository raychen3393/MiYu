"""MiYu 3.0 专项单元测试:安全与存储修复、2.5D 宠物引擎、无边框与紧凑面板、代码块与多图画廊。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

# 使用 fakeqt 测试纯逻辑与界面状态机(不弹真窗口)
FAKEQT = os.path.join(os.path.dirname(__file__), "fakeqt")
if FAKEQT not in sys.path:
    sys.path.insert(0, FAKEQT)

from PySide6.QtWidgets import QApplication  # noqa: E402

from miyu import changelog, core, crypto, fun, pet3d, storage, theme, ui, version  # noqa: E402
from miyu.widgets import Bubble, Msg  # noqa: E402
from miyu.window import pet as win_pet, records as win_records  # noqa: E402


class V30BugfixAndSecurityTests(unittest.TestCase):
    def test_version_and_changelog_synced(self):
        self.assertEqual(version.VERSION, "4.5.5")
        self.assertEqual(changelog.CHANGELOG[0][0], version.VERSION)

    def test_password_change_preserves_all_encrypted_blobs(self):
        with tempfile.TemporaryDirectory() as d:
            st = storage.AccountStore(d, os.path.join(d, "st"))
            seed = storage.b64e(os.urandom(32))
            self.assertTrue(st.save_account({"seed": seed, "nick": "阿狸", "rooms": []}))
            self.assertTrue(st.save_favs([{"mid": "m1", "text": "重要收藏"}]))
            self.assertTrue(st.save_blob(storage.BG_FILE, b"custom-wallpaper-bytes"))
            self.assertTrue(st.save_blob(storage.GAMES_FILE, b'{"matches": [1, 2, 3]}'))

            # 设置启动密码后重新打开:收藏、背景、五子棋战绩必须都在
            st.set_password("Secr3t!Pass")
            st2 = storage.AccountStore(d, os.path.join(d, "st"))
            self.assertTrue(st2.is_locked())
            self.assertTrue(st2.unlock("Secr3t!Pass"))
            self.assertTrue(st2.has_password)
            self.assertEqual(st2.load_account()["nick"], "阿狸")
            self.assertEqual(st2.load_favs()[0]["text"], "重要收藏")
            self.assertEqual(st2.load_blob(storage.BG_FILE), b"custom-wallpaper-bytes")
            self.assertEqual(st2.load_blob(storage.GAMES_FILE), b'{"matches": [1, 2, 3]}')

            # 修改密码后再去掉密码:仍然全部保留
            st2.set_password("NewPass#99")
            st2.set_password("")
            st3 = storage.AccountStore(d, os.path.join(d, "st"))
            self.assertFalse(st3.is_locked())
            self.assertEqual(st3.load_account()["nick"], "阿狸")
            self.assertEqual(st3.load_favs()[0]["mid"], "m1")
            self.assertEqual(st3.load_blob(storage.BG_FILE), b"custom-wallpaper-bytes")
            self.assertEqual(st3.load_blob(storage.GAMES_FILE), b'{"matches": [1, 2, 3]}')

    def test_level_cap_100_everywhere_and_mythic_badge(self):
        self.assertEqual(core.clean_level(48), 48)
        self.assertEqual(core.clean_level(50), 50)
        self.assertEqual(core.clean_level(100), 100)
        self.assertEqual(core.clean_level(101), 0)
        self.assertEqual(theme.level_tier(45), 4)
        self.assertEqual(theme.LEVEL_TIERS[4][1], "神话")
        cleaned = win_pet.PetMixin.clean_pet_info(
            {"species": "capy", "level": 99, "name": "豚豚", "coat": "siamese", "eyes": "hetero"}
        )
        self.assertEqual(cleaned["level"], 99)
        self.assertEqual(cleaned["species"], "capy")
        self.assertEqual((cleaned["coat"], cleaned["eyes"]), ("siamese", "hetero"))
        restored = win_records.RecordsMixin.msg_from_dict(None, {"mid": "x1", "text": "hi", "level": 100})
        self.assertEqual(restored.level, 100)

    def test_anon_first_hop_obfuscated(self):
        id_a = crypto.Identity()
        c = core.Core(identity=id_a, udp_port=0, tcp_port=0)
        captured = []
        c._group_peers = lambda scope, target: [object(), object()]

        def fake_fwd(scope, target, d, exclude=None):
            captured.append(dict(d))
            return None

        c._anon_forward = fake_fwd
        c._submit = lambda coro: True
        for _ in range(25):
            nid = c.send_anon("lobby", None, "秘密纸条")
            self.assertIsNotNone(nid)
        self.assertEqual(len(captured), 25)
        for pkt in captured:
            self.assertGreaterEqual(pkt["hop"], 1)
            self.assertLessEqual(pkt["hop"], 3)


class V30Pet3DAndUIUpgradeTests(unittest.TestCase):
    def test_pet3d_species_genetics_rooms_and_ten_pull(self):
        for sk in ("cat", "bunny", "bear", "capy", "shiba", "fox", "penguin"):
            self.assertIn(sk, fun.SPECIES)
        pose = pet3d.Pose3D()
        pose.start_pinch()
        pose.move_pinch(28.0, -14.0)
        self.assertTrue(pose.pinching)
        self.assertGreater(pose.pinch_x, 0)
        dist = pose.end_pinch()
        self.assertGreater(dist, 10.0)
        self.assertFalse(pose.pinching)

        g = fun.PetGrowth({"xp": fun.xp_for_level(42), "tickets": 12})
        self.assertTrue(g.set_coat("siamese"))
        self.assertTrue(g.set_eyes("hetero"))
        self.assertTrue(g.set_room("onsen"))
        g2 = fun.PetGrowth(g.to_dict())
        self.assertEqual((g2.coat, g2.eyes, g2.room), ("siamese", "hetero", "onsen"))

        res = g2.draw_many(10)
        self.assertEqual(len(res), 10)
        self.assertEqual(g2.tickets, 2)
        self.assertTrue(any(r["rarity"] in ("SR", "SSR") for r in res))  # 10 连保底必出 SR/SSR

    def test_markdown_code_blocks_and_xss_safety(self):
        app = QApplication()
        theme.apply(app, "terminal")
        self.assertEqual(theme.T["name"], "terminal")

        raw = "看看这段代码:\n```python\ndef hi(x):\n    return '<script>alert(1)</script>'\n```\n再试试 `rm -rf <img onerror=1>` 命令"
        blocks = ui.parse_markdown_blocks(raw)
        self.assertEqual([b[0] for b in blocks], ["text", "code", "text"])
        self.assertEqual(blocks[1][1], "python")
        code_html = ui.highlight_code_html(blocks[1][2], "python")
        self.assertNotIn("<script>", code_html)
        self.assertIn("&lt;script&gt;", code_html)
        inline_html = ui.inline_code_html(blocks[2][2])
        self.assertNotIn("<img", inline_html)
        self.assertIn("&lt;img", inline_html)

        m = Msg(raw, mine=True)
        bub = Bubble(m, False, False, 520)
        self.assertEqual(len(bub.code_cards), 1)
        self.assertIsNotNone(bub.body)
        bub.set_search("看看", True)
        self.assertTrue(bub.property("searchHit"))
        bub.set_search("", False)
        self.assertFalse(bub.property("searchHit"))

    def test_v31_xp_rebalance_dye_checkin_pass_and_snack_game(self):
        from miyu import petpass
        # Lv2 仍严格为 300,但高等级曲线大幅降低难度
        self.assertEqual(fun.xp_for_level(2), 300)
        self.assertLess(fun.xp_for_level(20), 25000)
        self.assertLess(fun.xp_for_level(50), 95000)
        # Lv1 新手立刻能穿多件装扮
        lv1 = fun.PetGrowth()
        lv1_accs = [a[0] for a in fun.ACCESSORIES if a[2] == 1]
        self.assertGreaterEqual(len(lv1_accs), 5)
        self.assertTrue(lv1.is_unlocked("beret"))
        self.assertTrue(lv1.is_unlocked("sweater"))
        # 装扮自由染色与持久化
        self.assertTrue(lv1.set_dye("body", "#339AF0"))
        self.assertEqual(fun.PetGrowth(lv1.to_dict()).dye["body"], "#339AF0")
        # 7 日循环签到 + 特殊动作解锁
        res1 = petpass.do_checkin(lv1, today="2026-11-25")
        self.assertIsNotNone(res1)
        self.assertEqual(res1[0], 1)
        self.assertIsNone(petpass.do_checkin(lv1, today="2026-11-25"))  # 同一天不能重复签
        petpass.do_checkin(lv1, today="2026-11-26")
        petpass.do_checkin(lv1, today="2026-11-27")                     # 第 3 天解锁「后空翻」
        self.assertTrue(lv1.has_trick("backflip"))
        # 通行证积分领取 + 接零食小游戏结算
        gain, _ups = lv1.record_snack_score(160, today="2026-11-27")
        self.assertGreaterEqual(gain, 60)
        self.assertEqual(lv1.snack_best, 160)
        lv1.pass_pts = 1050
        got, _ = petpass.claim_all_pass(lv1)
        self.assertGreaterEqual(len(got), 10)
        self.assertTrue(lv1.has_trick("rainbow"))
        self.assertTrue(lv1.is_unlocked("king_robe"))
        # 序列化恢复完整性
        restored = fun.PetGrowth(lv1.to_dict())
        self.assertEqual(restored.snack_best, 160)
        self.assertIn(15, restored.pass_claimed)

    def test_v32_lv100_anti_hold_outfits_gacha_and_cloud_game(self):
        from miyu import petcare
        # 1. 满级 100 级 + 阶段形态完整
        self.assertEqual(fun.PET_MAX_LEVEL, 100)
        self.assertEqual(fun.ANTI_HOLD_LEVEL, 30)
        self.assertEqual(petcare.form_of(60)[1], "星辰期")
        self.assertEqual(petcare.form_of(80)[1], "苍穹期")
        self.assertEqual(petcare.form_of(100)[1], "至臻期")
        g100 = fun.PetGrowth({"xp": fun.xp_for_level(100)})
        self.assertEqual(g100.level, 100)
        self.assertTrue(g100.is_unlocked("eternal_crown"))
        self.assertTrue(g100.has_trick("coronation"))
        # 2. 打字防长按分级:30 级以下允许长按,30 级及以上拦截长按连发
        g29 = fun.PetGrowth({"xp": fun.xp_for_level(29)})
        g29.tap(is_repeat=True)
        self.assertEqual(g29.taps, 1)
        g30 = fun.PetGrowth({"xp": fun.xp_for_level(30)})
        xp_before_30 = g30.xp
        g30.tap(is_repeat=True)
        self.assertEqual(g30.taps, 0)
        self.assertEqual(g30.xp, xp_before_30)
        g30.tap(is_repeat=False)
        self.assertEqual(g30.taps, 1)
        # 3. 扭蛋限定套装不卡等级(Lv1 抽到即可穿),高阶与扭蛋套装全注册在 OUTFITS
        self.assertIn("frog", fun.OUTFIT_BY_ID)
        self.assertIn("eternal", fun.OUTFIT_BY_ID)
        gacha_ids = {it[2] for it in fun.GACHA_POOL if it[1] == "acc"}
        self.assertIn("frog_hood", gacha_ids)
        self.assertIn("honey_jar", gacha_ids)
        g1 = fun.PetGrowth()
        self.assertFalse(g1.is_unlocked("frog_hood"))
        g1.owned.add("acc:frog_hood")
        self.assertTrue(g1.is_unlocked("frog_hood"))
        # 4. 云端跳跳乐计分与持久化
        gain, _ups = g1.record_cloud_score(200, today="2026-11-25")
        self.assertGreaterEqual(gain, 80)
        self.assertEqual(g1.cloud_best, 200)
        self.assertEqual(fun.PetGrowth(g1.to_dict()).cloud_best, 200)
        # 5. 12 款动态边缘气泡特效 + 签到/扭蛋/升级解锁 + 自定义台词/下班倒计时
        self.assertEqual(len(fun.BUBBLE_AURAS), 12)
        self.assertTrue(g100.has_aura("flame"))
        self.assertTrue(g100.has_aura("eternal"))
        self.assertFalse(g1.has_aura("neon"))
        g1.owned.add("aura:neon")
        self.assertTrue(g1.set_aura("neon"))
        g1.custom_lines = ["快下班啦!"]
        g1.off_work = "18:00"
        restored2 = fun.PetGrowth(g1.to_dict())
        self.assertEqual(restored2.aura, "neon")
        self.assertEqual(restored2.custom_lines, ["快下班啦!"])
        self.assertEqual(restored2.off_work, "18:00")
        # 6. 宠物排行榜支持接零食与跳跳乐高分榜
        from miyu import petrank as PR
        c_card = PR.make_card("a" * 64, "测试", "cat", "团团", 500, "2026-W48", 0, [], snack_best=320, cloud_best=450)
        self.assertEqual(PR.standings({"a" * 64: c_card}, None, "snack")[0]["sb"], 320)
        self.assertEqual(PR.standings({"a" * 64: c_card}, None, "cloud")[0]["cb"], 450)

    def test_v351_audit_fixes(self):
        # 1. SQLite 历史筛选搜索支持 img / file / mine
        self.assertTrue(win_records.dict_matches({"img": "abc", "text": ""}, "", "img"))
        self.assertFalse(win_records.dict_matches({"text": "纯文字"}, "", "img"))
        self.assertTrue(win_records.dict_matches({"file": {"name": "report.pdf"}, "text": ""}, "report", "file"))
        self.assertFalse(win_records.dict_matches({"text": "report"}, "report", "file"))
        self.assertTrue(win_records.dict_matches({"mine": True, "text": "hi"}, "", "mine"))
        self.assertFalse(win_records.dict_matches({"mine": False, "text": "hi"}, "", "mine"))
        # 2. Bubble 动态边缘粒子视口暂停与连续分组不裁剪顶部边距
        from miyu.widgets import AURA_BUBBLES
        m = Msg("火焰测试", mine=True, aura="flame")
        b = Bubble(m, False, False, 400, grp="single")
        self.assertIn(b, AURA_BUBBLES)
        self.assertEqual(b._aura_pad_v, 13)
        b.set_group("first")
        self.assertEqual(b.grp, "first")
        b.set_aura_active(False)
        self.assertFalse(b._aura_active)
        # 3. motion.animate 回调参数名为 on_done
        import inspect
        from miyu import motion, petpass
        self.assertIn("on_done", inspect.signature(motion.animate).parameters)
        # 4. 云端跳跳乐物理可达性:普通/雷云弹跳最高点均严格大于云层最大间距(66px)
        max_h = (petpass._CloudJumpStage.JUMP_VY ** 2) / (2 * petpass._CloudJumpStage.GRAVITY)
        storm_h = (petpass._CloudJumpStage.STORM_VY ** 2) / (2 * petpass._CloudJumpStage.GRAVITY)
        self.assertGreater(max_h, 120.0)
        self.assertGreater(storm_h, 90.0)
        # 5. 3.6 真 3D 盲盒引擎材质、开关持久化与 128 件新装扮/29 套套装
        self.assertGreaterEqual(len(fun.ACCESSORIES), 128)
        self.assertGreaterEqual(len(fun.OUTFITS), 29)
        g3 = fun.PetGrowth()
        self.assertEqual(g3.material, "clay")
        self.assertTrue(g3.render3d)
        self.assertTrue(g3.set_material("jelly"))
        g3.set_render3d(False)
        g3_r = fun.PetGrowth(g3.to_dict())
        self.assertEqual(g3_r.material, "jelly")
        self.assertFalse(g3_r.render3d)
        self.assertTrue(g3.is_unlocked("bunny_hood"))
        self.assertTrue(g3.is_unlocked("duck_float"))
        self.assertTrue(g3.is_unlocked("plush_duck"))
        # 每个新套装 3 件装扮分属不同部位,可一键穿全套
        for oid in ("spa_duck", "star_voyager", "crystal_angel", "cyber_pilot", "sakura_night", "moon_mage"):
            parts = fun.OUTFIT_BY_ID[oid][2]
            slots = [fun.ACC_BY_ID[a][3] for a in parts]
            self.assertEqual(len(slots), len(set(slots)), f"Slot collision in outfit {oid}")

    def test_v370_upgrades(self):
        # 1. 穿搭预设方案保存、序列化与一键套用
        g = fun.PetGrowth({"xp": fun.xp_for_level(25)})
        g.toggle("beret")
        g.set_dye("head", "#FF6B8A")
        g.set_coat("siamese")
        g.set_eyes("hetero")
        g.set_room("onsen")
        self.assertTrue(g.save_preset("1", "温泉小猫", "cat"))
        g2 = fun.PetGrowth(g.to_dict())
        self.assertIn("1", g2.presets)
        g2.wear.clear()
        g2.dye.clear()
        g2.set_coat("classic")
        sp = g2.apply_preset("1")
        self.assertEqual(sp, "cat")
        self.assertIn("beret", g2.wear)
        self.assertEqual(g2.dye.get("head"), "#FF6B8A")
        self.assertEqual(g2.coat, "siamese")
        self.assertTrue(g2.delete_preset("1"))
        self.assertNotIn("1", g2.presets)
        # 2. 合成大萌宠计分、排行榜名片与排名
        from miyu import petmerge, petrank as PR
        self.assertEqual(len(petmerge.MERGE_TIERS), 8)
        gain, _ups = g.record_merge_score(360, today="2026-11-26")
        self.assertGreaterEqual(gain, 80)
        self.assertEqual(g.merge_best, 360)
        self.assertEqual(fun.PetGrowth(g.to_dict()).merge_best, 360)
        card = PR.make_card("b" * 64, "玩家", "capy", "豚豚", 800, "2026-W48", 0, [], merge_best=520)
        self.assertEqual(PR.standings({"b" * 64: card}, None, "merge")[0]["mb"], 520)
        # 3. 壁纸模糊度 0~24px 滑块与旧版 bool 兼容
        c1 = theme.clean_custom({"bg_blur_px": 18, "bg_dim": 42})
        self.assertEqual((c1["bg_blur_px"], c1["bg_blur"], c1["bg_dim"]), (18, True, 42))
        c2 = theme.clean_custom({"bg_blur": False})
        self.assertEqual((c2["bg_blur_px"], c2["bg_blur"]), (0, False))
        # 4. 冗余实验文件 petgl.py 已清理
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(__file__), "..", "miyu", "petgl.py")))

    def test_v380_games(self):
        from miyu import arcade, cards, core, petmerge, petpvz, petrank as PR, pettd, sound
        from miyu.widgets import Msg
        # 1. 双塔防成长记录、每日首胜双倍与持久化
        g = fun.PetGrowth()
        g_td, _ = g.record_td_score(1800, 10, today="2026-11-26")
        g_pvz, _ = g.record_pvz_score(1500, 8, today="2026-11-26")
        self.assertGreater(g_td, 0)
        self.assertGreater(g_pvz, 0)
        self.assertEqual((g.td_best, g.td_waves, g.pvz_best, g.pvz_waves), (1800, 10, 1500, 8))
        pts_before = g.pass_pts
        self.assertTrue(g.claim_daily_game_bonus(today="2026-11-26"))
        self.assertFalse(g.claim_daily_game_bonus(today="2026-11-26"))
        self.assertEqual(g.pass_pts, pts_before + 30)
        g2 = fun.PetGrowth(g.to_dict())
        self.assertEqual((g2.td_best, g2.td_waves, g2.pvz_best, g2.pvz_waves, g2.game_first_day),
                         (1800, 10, 1500, 8, "2026-11-26"))
        # 2. 排行榜名片新增保卫萌宠(td)与萌宠大战(pvz)签名榜单
        c = PR.make_card("c" * 64, "塔防王", "fox", "小狐", 900, "2026-W48", 0, [], td_best=3200, pvz_best=2900)
        self.assertEqual(PR.standings({"c" * 64: c}, None, "td")[0]["tb"], 3200)
        self.assertEqual(PR.standings({"c" * 64: c}, None, "pvz")[0]["pb"], 2900)
        # 3. 战绩挑战卡校验与渲染
        raw_card = {"type": "score", "g": "td", "s": 3200, "d": "金萝卜通关", "pn": "小狐", "sp": "fox", "lv": 12, "wear": []}
        self.assertIsNotNone(core.clean_card(raw_card))
        sc_w = cards.make_card(Msg("战绩", card=raw_card), {})
        self.assertIsInstance(sc_w, cards.GameScoreCard)
        # 4. 程序合成小游戏音效无外部依赖且可生成 PCM
        for k in ("pop", "merge", "combo", "coin", "shoot", "freeze", "boom", "jump", "boost", "hurt", "build", "win", "lose"):
            pcm = sound.game_sfx_pcm(k)
            self.assertGreater(len(pcm), 500)
        # 5. 双塔防与游乐厅核心数据结构 & 建塔/种植物逻辑
        self.assertEqual(len(pettd.TD_MAPS), 3)
        self.assertEqual(len(pettd.TD_TOWERS), 8)
        self.assertEqual(len(petpvz.PVZ_PLANTS), 14)
        self.assertEqual(len(arcade.ARCADE_GAMES), 6)
        td_stage = pettd._TDStage(None, g, "cat")
        td_stage.stop()
        td_stage.running = True
        self.assertTrue(td_stage.build_at((3, 2), "cat"))
        self.assertTrue(td_stage.upgrade_selected())
        self.assertEqual(td_stage.towers[(3, 2)]["lv"], 2)
        self.assertTrue(td_stage.sell_selected())
        self.assertNotIn((3, 2), td_stage.towers)
        pvz_stage = petpvz._PvZStage(None)
        pvz_stage.stop()
        pvz_stage.running = True
        self.assertTrue(pvz_stage.plant_at(0, 0, "sun"))
        self.assertIn((0, 0), pvz_stage.plants)
        # 6. 合成大萌宠 3 道具可用
        mg_stage = petmerge._MergePetStage(None)
        mg_stage.stop()
        mg_stage.running = True
        mg_stage.balls.append(petmerge._MergeBall(200, 420, 0))
        self.assertTrue(mg_stage.use_shake())
        self.assertEqual(mg_stage.shake_left, 0)
        self.assertTrue(mg_stage.use_swap())
        self.assertEqual(mg_stage.swap_left, 1)

    def test_v382_single_instance_and_recovery(self):
        import sqlite3
        import tempfile
        import threading
        from unittest import mock
        from miyu import app as app_mod, storage
        from miyu.window import records as rec_mod

        with tempfile.TemporaryDirectory() as tmp:
            # 1. 单实例互斥锁:第 2 个实例被拦截并触发唤醒回调,释放后可重新获取(供更新/注销重启)
            woke = threading.Event()
            g1 = app_mod.SingleInstance(tmp)
            self.assertTrue(g1.acquire())
            g1.set_wake_handler(woke.set)
            g2 = app_mod.SingleInstance(tmp)
            self.assertFalse(g2.acquire())
            self.assertTrue(g2.wake_existing())
            self.assertTrue(woke.wait(2.0))
            g1.release()
            g3 = app_mod.SingleInstance(tmp)
            self.assertTrue(g3.acquire())
            g3.release()

            # 2. p.bin 自动热备份 p.bin.bak 与损坏自动兜底恢复
            st = storage.AccountStore(tmp, os.path.join(tmp, "stk"))
            seed = storage.b64e(b"\x11" * 32)
            self.assertTrue(st.save_account({"seed": seed, "nick": "旧号", "dbkey": storage.b64e(b"\x22" * 32)}))
            self.assertTrue(st.save_account({"seed": seed, "nick": "新版", "dbkey": storage.b64e(b"\x22" * 32)}))
            self.assertTrue(os.path.exists(os.path.join(tmp, storage.ACCOUNT_BACKUP)))
            # 模拟主文件意外损坏:仍能从 p.bin.bak 自动恢复身份与 dbkey
            with open(os.path.join(tmp, storage.ACCOUNT_FILE), "wb") as f:
                f.write(b"corrupted")
            loaded = st.load_account()
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["seed"], seed)
            self.assertEqual(loaded["dbkey"], storage.b64e(b"\x22" * 32))
            st.wipe()
            self.assertFalse(os.path.exists(os.path.join(tmp, storage.ACCOUNT_BACKUP)))

            # 3. m.db 遇到 database is locked 时绝不改名成 .broken 建空库
            os.makedirs(tmp, exist_ok=True)
            db_path = os.path.join(tmp, "m.db")
            with open(db_path, "wb") as f:
                f.write(b"dummy-db")

            class _FakeRec(rec_mod.RecordsMixin):
                def __init__(self):
                    self.store = st
                    self.db = None
                    self._db_key = None
                    self.account = {"dbkey": storage.b64e(b"\x33" * 32)}

            fr = _FakeRec()
            with mock.patch.object(rec_mod, "MsgDB", side_effect=sqlite3.OperationalError("database is locked")):
                with mock.patch.object(rec_mod.time, "sleep"):
                    self.assertFalse(fr.open_history())
            self.assertTrue(os.path.exists(db_path))
            self.assertFalse(any(".broken-" in fn for fn in os.listdir(tmp)))

    def test_v395_frameless_resize_math(self):
        from miyu import app as app_mod
        from miyu.gui import MainWindow
        # 右下角自由拉伸
        self.assertEqual(
            MainWindow._compute_resize_box(100, 100, 1000, 500, 120, 80, "rb", 860, 520, keep_ratio=False),
            (100, 100, 1120, 580),
        )
        # 左上角向内压缩严格受最小尺寸保护，右下角锚点不动
        self.assertEqual(
            MainWindow._compute_resize_box(100, 100, 1000, 500, 500, 500, "lt", 860, 520, keep_ratio=False),
            (240, 80, 860, 520),
        )
        # 按住 Shift 拖右下角锁定 2:1 等比例缩放
        self.assertEqual(
            MainWindow._compute_resize_box(100, 100, 1000, 500, 200, 10, "rb", 400, 200, keep_ratio=True),
            (100, 100, 1200, 600),
        )
        # 内置 Uninstall.exe 自动释放验证
        with tempfile.TemporaryDirectory() as tmp2:
            if app_mod.bundled_asset("Uninstall.exe"):
                u_dst = app_mod.sync_uninstaller(tmp2)
                self.assertTrue(u_dst and os.path.isfile(u_dst))
                self.assertEqual(app_mod.sync_uninstaller(tmp2), u_dst)
        # 双端同时建连丢包后定时补发 ver 版本通告
        from miyu.window import system as sys_mod

        class _FakeSys(sys_mod.SystemMixin):
            def __init__(self):
                self._own_checked = None
                self.own_release = {"fid": "a" * 32, "size": 1024}
                self.peers = {"p1": {"online": True}, "p2": {"online": True}, "p3": {"online": False}}
                self.peer_versions = {"p2": "3.9.0"}
                self.update = {"state": "none"}
                self.update_mode = "auto"
                self._save_tick = 12
                self.sent = []

            def _send_ver(self, pid: str) -> None:
                self.sent.append(pid)

        fs = _FakeSys()
        fs._tick_system(0.0)
        self.assertEqual(fs.sent, ["p1"])
        fs.sent.clear()
        fs._save_tick = 60
        fs._tick_system(0.0)
        self.assertEqual(sorted(fs.sent), ["p1", "p2"])

    def test_v400_arcade_2(self):
        """4.0.0 萌宠游乐厅 2.0：3档难度 / 每日同种 / 独立静音 / 4限定装扮 / 5款小游戏新机制。"""
        from miyu import arcade, petmerge, petpass, petpvz, pettd, sound

        # 1. 每日同种确定性种子 & 独立静音
        s1 = arcade.daily_seed_int("td", "2026-11-27")
        s2 = arcade.daily_seed_int("td", "2026-11-27")
        s3 = arcade.daily_seed_int("pvz", "2026-11-27")
        self.assertEqual(s1, s2)
        self.assertNotEqual(s1, s3)

        class _FakeWin:
            sound_on = True
            game_muted = False
            fun = {"game_muted": False, "pet": "cat"}

            class _KS:
                def __init__(self):
                    self.cnt = 0

                def play_pcm(self, _pcm, _gain):
                    self.cnt += 1
                    return True

            def __init__(self):
                self.keysound = self._KS()

        fw = _FakeWin()
        self.assertTrue(sound.play_game_sfx(fw, "shatter", 0.7))
        self.assertEqual(fw.keysound.cnt, 1)
        self.assertTrue(arcade.toggle_game_mute(fw))
        self.assertFalse(sound.play_game_sfx(fw, "dash", 0.7))
        self.assertEqual(fw.keysound.cnt, 1)
        self.assertFalse(arcade.toggle_game_mute(fw))
        self.assertTrue(sound.play_game_sfx(fw, "fever", 0.7))
        self.assertEqual(fw.keysound.cnt, 2)

        # 2. 4 款游乐厅限定装扮 + 难度倍率 + 无尽存档持久化
        g = fun.PetGrowth()
        for aid in ("carrot_hat", "sun_shades", "capy_crown", "cloud_wings"):
            self.assertIn(aid, fun.ACC_BY_ID)
            self.assertFalse(g.is_unlocked(aid))
            name = g.unlock_arcade_acc(aid)
            self.assertTrue(bool(name))
            self.assertTrue(g.is_unlocked(aid))
            self.assertEqual(g.unlock_arcade_acc(aid), "")  # 幂等
        g_norm = fun.PetGrowth()
        g_nm = fun.PetGrowth()
        xp_n, _ = g_norm.record_td_score(360, 5, today="2026-11-27", diff_mul=1.0)
        xp_nm, _ = g_nm.record_td_score(360, 5, today="2026-11-27", diff_mul=2.0)
        self.assertGreater(xp_nm, xp_n)
        self.assertGreater(g_nm.pass_pts, g_norm.pass_pts)

        # 3. 萌宠保卫战 2.0：3档难度 / 羁绊 / 冰封Boss点击破冰 / 无尽存档读档
        st_td = pettd._TDStage(None, g, "cat", win=fw)
        st_td.load_map(0, endless=True, diff="nightmare", daily_mode=True)
        self.assertEqual(st_td.hearts, 3)
        self.assertEqual(st_td.gold, 200)
        st_td.gold = 999
        # 找两格相邻空地建造 🐧冰霜企鹅 + 🐕雷电柴犬 验证超导连锁羁绊
        free = [(c, r) for r in range(pettd.ROWS) for c in range(pettd.COLS)
                if (c, r) not in st_td.path_tiles and (c, r) not in st_td.obstacles]
        pair = next(((a, b) for a in free for b in free if a != b and max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= 1))
        self.assertTrue(st_td.build_at(pair[0], "penguin"))
        self.assertTrue(st_td.build_at(pair[1], "shiba"))
        self.assertIn("superconduct", st_td.towers[pair[0]]["synergies"])
        self.assertIn("superconduct", st_td.towers[pair[1]]["synergies"])
        # Boss 冰封炮塔 → 点击破冰
        st_td.towers[pair[0]]["frozen_t"] = 8.0
        self.assertTrue(st_td.unfreeze_tower(pair[0]))
        self.assertEqual(st_td.towers[pair[0]]["frozen_t"], 0.0)
        # 无尽存档 → PetGrowth 序列化 → 读档恢复
        st_td.wave = 7
        st_td.score = 4321
        snap = st_td.export_endless_state()
        self.assertIsNotNone(snap)
        g.td_save = snap
        g2 = fun.PetGrowth(g.to_dict())
        self.assertIsNotNone(g2.td_save)
        st_td2 = pettd._TDStage(None, g2, "cat", win=fw)
        self.assertTrue(st_td2.load_endless_state(g2.td_save))
        self.assertEqual(st_td2.score, 4321)
        self.assertEqual(len(st_td2.towers), 2)
        st_td.stop()
        st_td2.stop()
        # 精英怪波次校验
        w5 = pettd._build_wave(5, "nightmare")
        kinds_w5 = {e["kind"] for e in w5}
        self.assertTrue({"ghost", "turtle", "boss"}.issubset(kinds_w5))

        # 4. 萌宠大战捣蛋怪 2.0：8植物 / 0推车噩梦 / 辣椒猫清整行 / 磁力小熊吸盔 / 新怪
        self.assertIn("chili", petpvz.PVZ_BY_ID)
        self.assertIn("magnet", petpvz.PVZ_BY_ID)
        st_pvz = petpvz._PvZStage(None, win=fw)
        st_pvz.reset(endless=False, diff="nightmare", daily_mode=True)
        self.assertTrue(all(m["used"] for m in st_pvz.mowers))  # 噩梦 0 台推车
        st_pvz.sun = 500
        self.assertTrue(st_pvz.plant_at(2, 2, "magnet"))
        mx, my = petpvz._cell_center(3, 2)
        z_fb = {"kind": "football", "hp": 300, "max_hp": 300, "spd": 31.0, "pts": 70,
                "vaulted": False, "has_metal": True, "summoned": False,
                "lane": 2, "x": mx, "y": my, "slow_t": 0.0, "eat_cd": 0.0, "wob": 0.0, "vault_t": 0.0}
        st_pvz.zombies.append(z_fb)
        self.assertTrue(st_pvz._trigger_magnet(st_pvz.plants[(2, 2)]))
        self.assertFalse(z_fb["has_metal"])
        self.assertLess(z_fb["hp"], 300)
        st_pvz._trigger_chili({"lane": 2})
        self.assertLessEqual(z_fb["hp"], 0)
        w5_pvz = petpvz._build_pvz_wave(5, "hard")
        self.assertTrue(any(z["kind"] in ("football", "magician", "boss") for z in w5_pvz))
        st_pvz.stop()

        # 5. 合成大萌宠 2.0：精准落点 / 未来2球 / 狂热微缩8% / 冰冻球解冻
        st_mg = petmerge._MergePetStage(None, win=fw)
        st_mg.reset(diff="hard", daily_mode=True)
        self.assertGreater(st_mg._danger_y(), 88.0)
        self.assertIsInstance(st_mg.next2_tier, int)
        b_floor = petmerge._MergeBall(200.0, st_mg.BOTTOM - 30.0, 2, frozen=True)
        st_mg.balls.append(b_floor)
        ly = st_mg.compute_landing_y(200.0, 20.0)
        self.assertLess(ly, st_mg.BOTTOM - 20.0)
        self.assertEqual(st_mg.thaw_nearby(200.0, b_floor.y, 25.0), 1)
        self.assertFalse(b_floor.frozen)
        st_mg.fever_s = 5.0
        self.assertAlmostEqual(st_mg._shrink_factor(), 0.92)
        st_mg.stop()

        # 6. 接零食 2.0（滑步冲刺 + 臭鱼骨）& 云端跳跳乐 2.0（左右穿屏 + 磁铁/干扰鸟）
        st_sn = petpass._SnackStage(None, g, "cat", lambda _s: None, win=fw)
        st_sn.start_game(diff="hard", daily_mode=True)
        x0 = st_sn.px
        self.assertTrue(st_sn.trigger_dash(x0 + 180.0))
        self.assertGreater(st_sn.px, x0)
        self.assertTrue(any(it[3] == "bone" for it in st_sn.ITEMS))
        st_sn.running = False
        st_sn.timer.stop()

        st_cl = petpass._CloudJumpStage(None, g, "cat", lambda _s: None, win=fw)
        st_cl.start_game(diff="nightmare", daily_mode=True)
        st_cl.px = -5.0
        st_cl._wrap_x()
        self.assertGreater(st_cl.px, st_cl.W - 20.0)
        st_cl.running = False
        st_cl.timer.stop()

        # 7. v4.0.1: 进群特效冷却 2 分钟 & 彻底清理跨网联机残留
        from miyu.window import enter as win_enter
        self.assertEqual(win_enter.SHOW_EVERY, 120.0)
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for dead in ("miyu/easytier.py", "miyu/etguard.py", "miyu/_etpin.py", "assets/easytier_bundle.zip"):
            self.assertFalse(os.path.exists(os.path.join(root_dir, dead)), f"should be removed: {dead}")
        self.assertFalse(hasattr(core.Core(), "mesh_targets"))


if __name__ == "__main__":
    unittest.main()
