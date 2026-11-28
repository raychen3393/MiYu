"""「🌱 萌宠小农场 2.0」全量单元测试（覆盖 6 档时长、进度与40%下限、动态+离线保护、偷菜/帮浇一致性、跨进程确定性与UI防裁切）。"""
from __future__ import annotations

import datetime as _dt
import os
import random
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from miyu import storage  # noqa: E402
from miyu.farm import farm_config as CFG  # noqa: E402
from miyu.farm.farm_model import FarmModel, mastery_level_of  # noqa: E402
from miyu.farm.farm_p2p import (  # noqa: E402
    EV_COOP_PUSH, EV_NEWS, EV_PRES, EV_SNAP_REQ, EV_SNAP_RESP, EV_STEAL_REQ, EV_STEAL_RESP,
    EV_WATER_REQ, EV_WATER_RESP, FarmNetworkAdapter, FarmP2PService,
)


class FarmCoreTests(unittest.TestCase):
    def test_no_qt_imported_by_logic_modules(self):
        """工程硬约束：farm_config / farm_model / farm_p2p 绝不依赖 PySide6。"""
        for fname in ("farm_config.py", "farm_model.py", "farm_p2p.py"):
            with open(os.path.join(ROOT, "miyu", "farm", fname), encoding="utf-8") as f:
                self.assertNotIn("PySide6", f.read(), f"{fname} must not import PySide6")

    def test_config_integrity_tiers_festivals_and_ev_math(self):
        self.assertGreaterEqual(len(CFG.BASE_CROPS), 16)
        self.assertEqual(len(CFG.OVERNIGHT_CROPS), 2)
        self.assertGreaterEqual(len(CFG.WEEKLY_POOL_CROPS), 6)
        self.assertEqual(CFG.plots_for_level(1), 9)
        self.assertEqual(CFG.plots_for_level(40), 16)
        # Lv.1 两款均为快熟（≤ 2 分钟），其他 7 个等级段每段至少 1 款 ≤20m 和 1 款 ≥25m
        by_lv: dict[int, list[CFG.CropSpec]] = {}
        for c in CFG.BASE_CROPS:
            by_lv.setdefault(c.unlock_lv, []).append(c)
        self.assertTrue(all(c.grow_secs <= 120 for c in by_lv[1]))
        for lv, items in by_lv.items():
            if lv == 1:
                continue
            self.assertTrue(any(c.grow_secs <= 20 * 60 for c in items), f"Lv.{lv} missing short/std crop")
            self.assertTrue(any(c.grow_secs >= 25 * 60 for c in items), f"Lv.{lv} missing long/idle crop")
        # 所有作物普通收获 10 份 = 2 × 种子价
        for c in CFG.ALL_CROPS:
            self.assertEqual(c.unit_price * CFG.NORMAL_HARVEST_QTY, c.seed_price * 2)
        # 验证 5 种土地理论期望利润（单位：种子价）
        c0 = CFG.BASE_CROPS[0]
        for sid, mult in (("normal", 0.50), ("fertile", 1.05), ("black", 1.48), ("gold", 1.876), ("starlight", 2.524)):
            self.assertAlmostEqual(CFG.expected_profit_per_plot(c0.id, sid) / c0.seed_price, mult, places=3)
        # 2026~2035 农历节日精准公历表 + 圣诞
        self.assertIn("kumquat", CFG.active_festival_crop_ids("2026-02-17"))   # 2026 春节
        self.assertIn("tangyuan", CFG.active_festival_crop_ids("2026-03-03"))  # 2026 元宵
        self.assertIn("zongzi", CFG.active_festival_crop_ids("2026-06-19"))    # 2026 端午
        self.assertIn("moonmelon", CFG.active_festival_crop_ids("2026-09-25")) # 2026 中秋
        self.assertIn("pinecone", CFG.active_festival_crop_ids("2026-12-25"))  # 圣诞

    def test_cross_process_determinism_with_different_hashseed(self):
        """共享内容确定性：不同 PYTHONHASHSEED 的两个独立进程结果完全一致。"""
        code = (
            "import json; from miyu.farm import farm_config as C; "
            "print(json.dumps([C.daily_forecast('2026-11-28'), C.weekly_coop_order('2026-11-28')], sort_keys=True))"
        )
        outs = []
        for hseed in ("101", "987654321"):
            env = dict(os.environ, PYTHONHASHSEED=hseed)
            p = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
            outs.append(p.stdout.strip())
        self.assertEqual(outs[0], outs[1])

    def test_progress_acceleration_and_40_percent_floor(self):
        """任意叠加星辉土(-20%) + 熟练度(-10%) + 艳阳天(-15%) + 3次浇水 + 2次帮浇 + 高级化肥(-50%)，成熟绝不早于 40% 基础时长。"""
        t0 = 1_795_700_000.0
        fm = FarmModel(now=t0)
        fm.level = 40
        fm.gold = 100_000
        fm.mastery_counts["starfruit"] = 500  # 满熟练 Lv.10 (-10%)
        ok, _, _ = fm.plant(0, "starfruit", "starlight", now=t0)
        self.assertTrue(ok)
        pl = fm.plots[0]
        base_s = CFG.CROP_BY_ID["starfruit"].grow_secs
        floor_at = t0 + base_s * CFG.MIN_DURATION_FLOOR_RATIO

        # 叠满浇水 + 2 次好友帮浇 + 高级化肥
        ok_w, _, _ = fm.water_plot(0, now=t0 + 5.0)
        self.assertTrue(ok_w)
        r_fw1 = fm.handle_water_request("peer_a", "同事A", 0, now=t0 + 10.0)
        r_fw2 = fm.handle_water_request("peer_b", "同事B", 0, now=t0 + 12.0)
        self.assertTrue(r_fw1["ok"] and r_fw2["ok"])
        ok_f, _, _ = fm.fertilize_plot(0, "super", now=t0 + 15.0)
        self.assertTrue(ok_f)
        # 严格检验 40% 总下限
        self.assertGreaterEqual(pl.matured_at(), floor_at - 1e-6)
        self.assertFalse(pl.is_mature(floor_at - 2.0))
        self.assertTrue(pl.is_mature(floor_at + 1.0))
        # 每茬限 1 次化肥
        ok_f2, _, _ = fm.fertilize_plot(0, "normal", now=t0 + 20.0)
        self.assertFalse(ok_f2)

    def test_dynamic_protection_and_offline_maturation_extension(self):
        """动态保护期（基础时长 10%，限 15s~120s）+ 离线成熟从主人上线时刻起算保护期。"""
        self.assertEqual(CFG.protect_secs_for("radish"), 15.0)     # 30s * 10% = 3s -> clamp 15s
        self.assertEqual(CFG.protect_secs_for("tomato"), 90.0)     # 900s * 10% = 90s
        self.assertEqual(CFG.protect_secs_for("moonbean"), 120.0)  # 28800s * 10% -> clamp 120s

        t0 = 1_795_700_000.0
        fm = FarmModel(now=t0)
        fm.level = 15
        fm.gold = 50_000
        ok, _, _ = fm.plant(0, "moonbean", "fertile", now=t0)
        self.assertTrue(ok)
        fm.plots[0].outcome = "normal"
        # 主人种完 10 秒就下线，10 小时后（作物已离线成熟 2 小时）主人重新上线
        saved = fm.to_dict(now=t0 + 10.0)
        t_online = t0 + 10 * 3600.0
        fm2 = FarmModel(saved, now=t_online)
        # 刚上线 60 秒仍在保护期内（从上线时刻起算 120 秒）
        r_prot = fm2.handle_steal_request("thief_1", "同事", 0, guard_pet={"level": 1}, now=t_online + 60.0)
        self.assertEqual(r_prot["code"], "protected")
        # 上线 125 秒后过保护期，可偷
        fm2.rng = random.Random(10)
        fm2.rng.random = lambda: 0.99  # type: ignore[method-assign]
        r_ok = fm2.handle_steal_request("thief_1", "同事", 0, guard_pet={"level": 1}, now=t_online + 125.0)
        self.assertTrue(r_ok["ok"])

    def test_giant_dew_deduction_mastery_codex_and_saved_rng(self):
        t0 = 1_795_700_000.0
        fm = FarmModel(now=t0)
        fm.level = 30
        fm.gold = 50_000
        ok, _, _ = fm.plant(0, "radish", "normal", now=t0)
        self.assertTrue(ok)
        fm.plots[0].outcome = "giant"
        fm.rng = random.Random(1)
        fm.rng.random = lambda: 0.99  # type: ignore[method-assign]
        t_open = fm.plots[0].matured_at() + 40.0
        # 同一访客连采 3 次巨型露珠：前 2 次成功，第 3 次被拒
        r1 = fm.handle_steal_request("p1", "同事1", 0, guard_pet={"level": 1}, now=t_open)
        r2 = fm.handle_steal_request("p1", "同事1", 0, guard_pet={"level": 1}, now=t_open)
        r3 = fm.handle_steal_request("p1", "同事1", 0, guard_pet={"level": 1}, now=t_open)
        self.assertTrue(r1["ok"] and r2["ok"] and r1["kind"] == "dew" and r2["kind"] == "dew")
        self.assertEqual(r3["code"], "already_stolen")
        # 其他访客继续采到满 5 滴，第 6 次被拒；巨型本体始终不可偷
        self.assertTrue(fm.handle_steal_request("p2", "同事2", 0, guard_pet={"level": 1}, now=t_open)["ok"])
        self.assertTrue(fm.handle_steal_request("p2", "同事2", 0, guard_pet={"level": 1}, now=t_open)["ok"])
        self.assertTrue(fm.handle_steal_request("p3", "同事3", 0, guard_pet={"level": 1}, now=t_open)["ok"])
        r6 = fm.handle_steal_request("p4", "同事4", 0, guard_pet={"level": 1}, now=t_open)
        self.assertEqual(r6["code"], "plot_limit")
        self.assertEqual(fm.plots[0].outcome, "giant")
        # 收获巨型：本体完整归主人，售价精确扣减 5 滴露珠价值
        ok_h, _, hinfo = fm.harvest(0, now=t_open + 1.0)
        self.assertTrue(ok_h and hinfo["outcome"] == "giant")
        cr = CFG.CROP_BY_ID["radish"]
        expected_val = cr.unit_price * 10 * CFG.GIANT_VALUE_MULT - 5 * cr.unit_price
        self.assertEqual(hinfo["item"]["base_value"], expected_val)

    def test_bankruptcy_relief_clock_tamper_and_encrypted_storage(self):
        t0 = 1_795_700_000.0
        with tempfile.TemporaryDirectory() as tmp:
            st = storage.AccountStore(tmp, os.path.join(tmp, "st"))
            self.assertTrue(st.save_account({"seed": storage.b64e(os.urandom(32)), "nick": "农夫"}))
            fm = FarmModel(now=t0)
            fm.gold = 5
            self.assertTrue(fm.is_bankrupt())
            ok, _, info = fm.plant(0, "radish", "normal", now=t0)
            self.assertTrue(ok and info["free_relief"])
            # 运行中时钟向前猛跳被拦截
            fm._wall_ref = t0
            fm._mono_ref = 100.0
            self.assertTrue(fm.check_runtime_clock(now=t0 + 3600.0, mono=105.0))
            self.assertFalse(fm.plots[0].is_mature(t0 + 3600.0))
            # 加密保存 + 启动密码重加密
            self.assertTrue(st.save_farm(fm.to_dict(now=t0)))
            st.set_password("FarmPass#1")
            st2 = storage.AccountStore(tmp, os.path.join(tmp, "st"))
            self.assertTrue(st2.unlock("FarmPass#1"))
            st2.set_password("FarmPass#2")
            st3 = storage.AccountStore(tmp, os.path.join(tmp, "st"))
            self.assertTrue(st3.unlock("FarmPass#2"))
            fm2 = FarmModel(st3.load_farm(), now=t0 + 10.0)
            self.assertEqual(fm2.plots[0].crop_id, "radish")
            self.assertEqual(fm2.rng_seed, fm.rng_seed)


class _MemBus:
    def __init__(self) -> None:
        self.nodes: dict[str, FarmP2PService] = {}
        self.online: set[str] = set()
        self.chat_logs: dict[str, list[tuple[str, str]]] = {}


class _MockAdapter(FarmNetworkAdapter):
    def __init__(self, bus: _MemBus, pid: str, nick: str, pet_lv: int = 10) -> None:
        self.bus = bus
        self._pid = pid
        self._nick = nick
        self._pet_lv = pet_lv
        self.saved = 0
        self.ui_events: list[tuple[str, dict]] = []

    def my_id(self) -> str:
        return self._pid

    def my_nick(self) -> str:
        return self._nick

    def my_pet_info(self) -> dict:
        return {"species": "shiba", "name": f"{self._nick}的狗", "level": self._pet_lv, "wear": []}

    def online_peers(self) -> dict[str, dict]:
        return {p: {"nick": s.adapter.my_nick(), "online": True}
                for p, s in self.bus.nodes.items() if p in self.bus.online and p != self._pid}

    def send_to_peer(self, peer_id: str, msg_type: str, payload: dict) -> bool:
        if peer_id not in self.bus.online or peer_id not in self.bus.nodes:
            return False
        self.bus.nodes[peer_id].on_message(self._pid, msg_type, dict(payload))
        return True

    def notify_chat(self, category: str, text: str) -> None:
        self.bus.chat_logs.setdefault(self._pid, []).append((category, text))

    def save_farm_debounced(self) -> None:
        self.saved += 1

    def on_ui_event(self, event_kind: str, payload: dict) -> None:
        self.ui_events.append((event_kind, payload))


class FarmSocialAndConsistencyTests(unittest.TestCase):
    def test_steal_consistency_nickname_change_restart_and_concurrency(self):
        t0 = 1_795_700_000.0
        host = FarmModel(now=t0)
        host.plant(0, "radish", "normal", now=t0)
        host.plots[0].outcome = "normal"
        host.rng = random.Random(1)
        host.rng.random = lambda: 0.99  # type: ignore[method-assign]
        t_open = host.plots[0].matured_at() + 40.0

        # 同一访客连偷 3 次（含改昵称）：前 2 次成功，第 3 次被拒
        r1 = host.handle_steal_request("node_A", "小王", 0, guard_pet={"level": 1}, now=t_open)
        r2 = host.handle_steal_request("node_A", "小王改名了", 0, guard_pet={"level": 1}, now=t_open)
        r3_dup = host.handle_steal_request("node_A", "小王又改名", 0, guard_pet={"level": 1}, now=t_open)
        self.assertTrue(r1["ok"] and r2["ok"])
        self.assertEqual(r3_dup["code"], "already_stolen")

        # 主人重启后被偷记录与每日计数均不丢失
        host2 = FarmModel(host.to_dict(now=t_open), now=t_open + 1.0)
        host2.rng = random.Random(1)
        host2.rng.random = lambda: 0.99  # type: ignore[method-assign]
        self.assertEqual(host2.daily_thief_counts.get("node_A"), 2)
        self.assertEqual(host2.handle_steal_request("node_A", "小王", 0, guard_pet={"level": 1}, now=t_open + 2.0)["code"], "already_stolen")
        self.assertTrue(host2.handle_steal_request("node_B", "小李", 0, guard_pet={"level": 1}, now=t_open + 2.0)["ok"])
        self.assertTrue(host2.handle_steal_request("node_B", "小李", 0, guard_pet={"level": 1}, now=t_open + 2.0)["ok"])
        self.assertTrue(host2.handle_steal_request("node_C", "小张", 0, guard_pet={"level": 1}, now=t_open + 2.0)["ok"])
        # 累计到 5 份后，第 6 次被拒
        r6 = host2.handle_steal_request("node_D", "小赵", 0, guard_pet={"level": 1}, now=t_open + 2.0)
        self.assertEqual(r6["code"], "plot_limit")
        # 主人收获精确剩余 5 份，消息含「被偷 5 份」
        ok_h, msg_h, hinfo = host2.harvest(0, now=t_open + 3.0)
        self.assertTrue(ok_h and hinfo["qty"] == 5 and "被偷 5 份" in msg_h)
        # 已收获的地块拒绝偷菜与帮浇
        self.assertEqual(host2.handle_steal_request("node_E", "小孙", 0, now=t_open + 4.0)["code"], "empty")
        self.assertEqual(host2.handle_water_request("node_E", "小孙", 0, now=t_open + 4.0)["code"], "empty")
        # 重新播种清空本茬记录
        host2.plant(0, "radish", "normal", now=t_open + 5.0)
        self.assertEqual(host2.plots[0].stolen_by, [])
        self.assertEqual(host2.plots[0].watered_by, [])

    def test_daily_host_limit_20_daily_total_40_midnight_reset_and_old_save(self):
        """单主人每日 20 次上限 + 全天总计 40 次上限 + 本地 0 点重置 + 旧存档默认值兼容。"""
        # 1) 旧存档缺少 steal_total / steal_total_day 时安全取默认值 0
        t0 = _dt.datetime(2026, 11, 28, 10, 0).timestamp()
        old_save = {"v": 2, "level": 5, "gold": 500, "last_ts": t0}
        thief = FarmModel(old_save, now=t0)
        self.assertEqual(thief.daily_steal_total, 0)
        self.assertEqual(thief.remaining_daily_steal_total(now=t0), CFG.MAX_STEAL_DAILY_TOTAL)

        # 2) 同一访客偷同一主人第 21 次被拒，偷另一位主人仍成功
        def _ready_host(ts: float) -> FarmModel:
            h = FarmModel(now=ts)
            h.level = 35
            h.gold = 50_000
            for i in range(12):
                h.plant(i, "radish", "normal", now=ts)
                h.plots[i].outcome = "normal"
            h.rng = random.Random(7)
            h.rng.random = lambda: 0.99  # type: ignore[method-assign]
            return h

        h1, h2, h3 = _ready_host(t0), _ready_host(t0), _ready_host(t0)
        t_open = h1.plots[0].matured_at() + 40.0
        for i in range(10):
            self.assertTrue(thief.reserve_request("steal", "host_1", i, now=t_open)[0])
            self.assertTrue(thief.reserve_request("steal", "host_1", i, now=t_open)[0])
            r_a = h1.handle_steal_request("thief_x", "侠客", i, guard_pet={"level": 1}, now=t_open)
            r_b = h1.handle_steal_request("thief_x", "侠客", i, guard_pet={"level": 1}, now=t_open)
            self.assertTrue(r_a["ok"] and r_b["ok"])
            thief.apply_steal_response("host_1", "主人1", r_a, now=t_open)
            thief.apply_steal_response("host_1", "主人1", r_b, now=t_open)
        # 对主人 1 第 21 次被拒
        r21 = h1.handle_steal_request("thief_x", "侠客", 10, guard_pet={"level": 1}, now=t_open)
        self.assertEqual(r21["code"], "daily_limit")
        # 重启主人 1 后每日计数仍保留，第 21 次依旧被拒
        h1_re = FarmModel(h1.to_dict(now=t_open), now=t_open + 1.0)
        h1_re.rng = random.Random(7)
        h1_re.rng.random = lambda: 0.99  # type: ignore[method-assign]
        self.assertEqual(h1_re.handle_steal_request("thief_x", "侠客", 10, guard_pet={"level": 1}, now=t_open + 2.0)["code"], "daily_limit")

        # 偷主人 2 再拿 20 次（总计达 40 次）
        for i in range(10):
            self.assertTrue(thief.reserve_request("steal", "host_2", i, now=t_open)[0])
            self.assertTrue(thief.reserve_request("steal", "host_2", i, now=t_open)[0])
            r_a = h2.handle_steal_request("thief_x", "侠客", i, guard_pet={"level": 1}, now=t_open)
            r_b = h2.handle_steal_request("thief_x", "侠客", i, guard_pet={"level": 1}, now=t_open)
            self.assertTrue(r_a["ok"] and r_b["ok"])
            thief.apply_steal_response("host_2", "主人2", r_a, now=t_open)
            thief.apply_steal_response("host_2", "主人2", r_b, now=t_open)
        self.assertEqual(thief.daily_steal_total, CFG.MAX_STEAL_DAILY_TOTAL)
        ok_41, msg_41 = thief.can_attempt_steal(now=t_open)
        self.assertFalse(ok_41)
        self.assertIn("偷满", msg_41)

        # P2P 层拦截第 41 次请求，不发出网络包
        bus = _MemBus()
        ad_t = _MockAdapter(bus, "thief_x", "侠客")
        ad_3 = _MockAdapter(bus, "host_3", "主人3")
        bus.nodes["thief_x"] = FarmP2PService(thief, ad_t)
        bus.nodes["host_3"] = FarmP2PService(h3, ad_3)
        bus.online = {"thief_x", "host_3"}
        self.assertFalse(bus.nodes["thief_x"].request_steal("host_3", 0, now=t_open))
        self.assertEqual(h3.plots[0].stolen_qty, 0)

        # 跨过本地 0 点后计数自动重置，次日可继续偷
        t_next_day = _dt.datetime(2026, 11, 29, 0, 5).timestamp()
        self.assertEqual(thief.remaining_daily_steal_total(now=t_next_day), CFG.MAX_STEAL_DAILY_TOTAL)
        self.assertTrue(thief.can_attempt_steal(now=t_next_day)[0])
        self.assertTrue(h1_re.handle_steal_request("thief_x", "侠客", 10, guard_pet={"level": 1}, now=t_next_day)["ok"])

    def test_concurrent_steal_and_harvest_atomic(self):
        t0 = 1_795_700_000.0
        host = FarmModel(now=t0)
        host.plant(0, "radish", "normal", now=t0)
        host.plots[0].outcome = "normal"
        host.rng = random.Random(1)
        host.rng.random = lambda: 0.99  # type: ignore[method-assign]
        t_open = host.plots[0].matured_at() + 40.0

        results = []
        bar = threading.Barrier(12)

        def w(i: int) -> None:
            bar.wait()
            results.append(host.handle_steal_request(f"p_{i}", f"P{i}", 0, guard_pet={"level": 1}, now=t_open))

        ths = [threading.Thread(target=w, args=(i,)) for i in range(12)]
        for th in ths:
            th.start()
        for th in ths:
            th.join()
        self.assertEqual(sum(1 for r in results if r.get("ok")), CFG.MAX_STOLEN_PER_PLOT)

    def test_friend_watering_p2p_roundtrip_and_limits(self):
        t0 = time.time()
        bus = _MemBus()
        m_host, m_f1, m_f2, m_f3 = FarmModel(now=t0), FarmModel(now=t0), FarmModel(now=t0), FarmModel(now=t0)
        m_host.level = 15
        m_host.gold = 5000
        a_h = _MockAdapter(bus, "host", "主人")
        a_1 = _MockAdapter(bus, "f1", "帮手1")
        a_2 = _MockAdapter(bus, "f2", "帮手2")
        a_3 = _MockAdapter(bus, "f3", "帮手3")
        for pid, m, ad in (("host", m_host, a_h), ("f1", m_f1, a_1), ("f2", m_f2, a_2), ("f3", m_f3, a_3)):
            bus.nodes[pid] = FarmP2PService(m, ad)
        bus.online = {"host", "f1", "f2", "f3"}

        ok_p, _, _ = m_host.plant(0, "strawberry", "fertile", now=t0)
        self.assertTrue(ok_p)
        rem0 = m_host.plots[0].remaining_secs(t0)

        # 好友 1 帮浇成功，同一好友再次帮浇被拒
        self.assertTrue(bus.nodes["f1"].request_water("host", 0))
        self.assertLess(m_host.plots[0].remaining_secs(t0), rem0)
        self.assertEqual(m_f1.stats["water_help_ok"], 1)
        self.assertEqual(m_f1.season["water"], 1)
        self.assertTrue(any(cat == "watered" for cat, _ in bus.chat_logs.get("host", [])))
        self.assertTrue(bus.nodes["f1"].request_water("host", 0))
        self.assertEqual(m_f1.stats["water_help_ok"], 1)  # 同一好友限 1 次

        # 好友 2 帮浇成功，好友 3 超出每茬 2 次上限被拒
        self.assertTrue(bus.nodes["f2"].request_water("host", 0))
        self.assertEqual(len(m_host.plots[0].watered_by), 2)
        self.assertTrue(bus.nodes["f3"].request_water("host", 0))
        self.assertEqual(m_f3.stats["water_help_ok"], 0)

    def test_protocol_version_rate_limit_and_coop_top3(self):
        bus = _MemBus()
        fm = FarmModel()
        ad = _MockAdapter(bus, "me", "我")
        svc = FarmP2PService(fm, ad)
        self.assertIsNone(svc.on_message("p2", EV_WATER_REQ, {"pv": 999}))
        dropped = 0
        for i in range(CFG.RATE_LIMIT_MAX_WATER + 3):
            r = svc.on_message("p2", EV_WATER_REQ, {"pv": CFG.P2P_PROTOCOL_VERSION, "plot": 0}, mono=50.0 + i * 0.1)
            if isinstance(r, dict) and r.get("dropped") == "rate_limit":
                dropped += 1
        self.assertEqual(dropped, 3)

        # 合作订单贡献前 3 名额外 +5000 金币
        t0 = 1_795_700_000.0
        st0 = fm.coop_status("me", now=t0)
        c0 = st0["rows"][0]["crop"]
        fm.normal_inv[c0] = 30
        ok_s, _, _ = fm.contribute_coop("me", c0, 20, now=t0)
        self.assertTrue(ok_s)
        fm.merge_coop_contrib("peer_b", st0["week"], {r["crop"]: r["target"] for r in st0["rows"]}, now=t0)
        ok_c, _, info_c = fm.claim_coop_reward("me", now=t0)
        self.assertTrue(ok_c)
        self.assertEqual(info_c["top3_bonus"], CFG.COOP_TOP3_BONUS_GOLD)


class FarmUiAndWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        fakeqt = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fakeqt")
        if fakeqt not in sys.path:
            sys.path.insert(0, fakeqt)

    def test_arcade_events_and_farm_dialog_boss_pause_scale_opacity(self):
        from miyu import arcade, cards, fun
        from miyu.farm.farm_widget import FarmDialog
        from miyu.window import events

        for aid in ("straw_hat", "wheat_pin", "sun_wreath", "farm_basket", "bee_pack", "lucky_clover", "harvest_ribbon"):
            self.assertIn(aid, fun.ACC_BY_ID)
        for ev in (EV_PRES, EV_SNAP_REQ, EV_SNAP_RESP, EV_STEAL_REQ, EV_STEAL_RESP,
                   EV_WATER_REQ, EV_WATER_RESP, EV_NEWS, EV_COOP_PUSH):
            self.assertIn(ev, events.EVENTS)
        self.assertIn("farm", [g["key"] for g in arcade.ARCADE_GAMES])
        self.assertIn("farm", cards.GameScoreCard.GAME_META)

        with tempfile.TemporaryDirectory() as tmp:
            st = storage.AccountStore(tmp, os.path.join(tmp, "st"))

            class _FakeWin:
                def __init__(self) -> None:
                    self.store = st
                    self.pet_growth = fun.PetGrowth()
                    self.game_muted = False
                    self.fun = {"game_muted": False, "game_scale": 1.0, "game_opacity": 100}

            win = _FakeWin()
            dlg = FarmDialog(win)
            self.assertTrue(dlg.canvas._idle_timer.isActive())
            # 缩放与透明度工具联动
            dlg._arcade_tools["apply_scale"](1.2, resize_win=False)
            self.assertAlmostEqual(dlg.canvas._scale, 1.2)
            self.assertAlmostEqual(win.fun["game_scale"], 1.2)
            dlg._arcade_tools["apply_opacity"](75)
            self.assertEqual(win.fun["game_opacity"], 75)
            # 播种 -> 免费浇水 -> 老板键停表刷盘
            dlg._on_plot_click(0)
            self.assertEqual(dlg.model.plots[0].crop_id, "radish")
            dlg._water_all()
            self.assertIn(0, dlg.model.plots[0].watered_stages)
            dlg.boss_pause()
            self.assertFalse(dlg.canvas._idle_timer.isActive())
            self.assertFalse(dlg.canvas._fx_timer.isActive())
            self.assertEqual(FarmModel(st.load_farm()).plots[0].crop_id, "radish")


class FarmForgedReceiptTests(unittest.TestCase):
    """4.2.5：访客端只接受对得上自己请求的回执，罚款 / 露珠价值 / 数量按本机标准封顶。"""

    T0 = _dt.datetime(2026, 11, 28, 10, 0).timestamp()

    def test_forged_caught_receipt_cannot_drain_gold_or_burn_daily_quota(self):
        m = FarmModel(now=self.T0)
        m.gold = 50_000
        # 从没发过请求：伪造「被抓、罚 10 亿」的回执被忽略
        r = m.apply_steal_response("evil", "坏人", {"pv": 1, "caught": True, "plot": 0, "fine": 10 ** 9}, now=self.T0)
        self.assertTrue(r.get("ignored"))
        self.assertEqual(m.gold, 50_000)
        self.assertEqual(m.daily_steal_total, 0)
        # 连发 40 条也不会占掉每日名额
        for _ in range(40):
            m.apply_steal_response("evil", "坏人", {"pv": 1, "caught": True, "plot": 0, "fine": 0}, now=self.T0)
        self.assertTrue(m.can_attempt_steal(now=self.T0)[0])
        # 不带地块号的伪造回执同样被忽略
        self.assertTrue(m.apply_steal_response("evil", "坏人", {"caught": True, "fine": 99}, now=self.T0).get("ignored"))
        # 帮浇回执同理：不加经验、不涨园丁榜
        xp0, water0 = m.xp, m.season["water"]
        self.assertTrue(m.apply_water_response("evil", "坏人", {"ok": True, "plot": 0}, now=self.T0).get("ignored"))
        self.assertEqual((m.xp, m.season["water"]), (xp0, water0))

    def test_matched_receipt_is_clamped_and_consumed_once(self):
        m = FarmModel(now=self.T0)
        m.gold = 50_000
        cap = CFG.guard_fine_amount("radish")
        self.assertTrue(m.reserve_request("steal", "host", 3, now=self.T0)[0])
        # 地块号对不上：忽略，登记仍保留
        self.assertTrue(m.apply_steal_response("host", "主人", {"caught": True, "plot": 4, "crop": "radish", "fine": 10 ** 9},
                                               now=self.T0).get("ignored"))
        # 对得上：罚款被封顶到本机标准
        r = m.apply_steal_response("host", "主人", {"caught": True, "plot": 3, "crop": "radish", "fine": 10 ** 9},
                                   now=self.T0)
        self.assertTrue(r["caught"])
        self.assertEqual(r["paid"], cap)
        self.assertEqual(m.gold, 50_000 - cap)
        # 同一条登记只能用一次：重放同一条回执被忽略
        self.assertTrue(m.apply_steal_response("host", "主人", {"caught": True, "plot": 3, "crop": "radish", "fine": 1},
                                               now=self.T0).get("ignored"))
        self.assertEqual(m.gold, 50_000 - cap)
        # 成功回执：数量固定 1 份，露珠价值封顶 1 份果实
        unit = CFG.CROP_BY_ID["radish"].unit_price
        m.reserve_request("steal", "host", 5, now=self.T0)
        r_ok = m.apply_steal_response("host", "主人", {"ok": True, "plot": 5, "crop": "radish", "kind": "crop", "qty": 999},
                                      now=self.T0)
        self.assertEqual(r_ok["qty"], 1)
        self.assertEqual(m.normal_inv.get("radish", 0), 1)
        gold_before = m.gold
        m.reserve_request("steal", "host", 6, now=self.T0)
        m.apply_steal_response("host", "主人", {"ok": True, "plot": 6, "crop": "radish", "kind": "dew", "value": 10 ** 9},
                               now=self.T0)
        self.assertEqual(m.gold - gold_before, unit)

    def test_pending_timeout_and_quota_reserved_at_send_time(self):
        m = FarmModel(now=self.T0)
        # 超时的回执被忽略，名额也随之释放
        m.reserve_request("steal", "host", 0, now=self.T0)
        self.assertEqual(m.remaining_daily_steal_total(now=self.T0), CFG.MAX_STEAL_DAILY_TOTAL - 1)
        late = self.T0 + CFG.PENDING_REQ_TIMEOUT_S + 1
        self.assertTrue(m.apply_steal_response("host", "主人", {"ok": True, "plot": 0, "crop": "radish"}, now=late).get("ignored"))
        self.assertEqual(m.remaining_daily_steal_total(now=late), CFG.MAX_STEAL_DAILY_TOTAL)
        # 回执还没回来时连发：第 41 个登记被拒
        for i in range(CFG.MAX_STEAL_DAILY_TOTAL):
            self.assertTrue(m.reserve_request("steal", f"h{i % 5}", i, now=late)[0])
        ok, msg = m.reserve_request("steal", "h9", 99, now=late)
        self.assertFalse(ok)
        self.assertIn("偷满", msg)
        # 退回一个登记后又能发
        m.release_request("steal", "h0", 0)
        self.assertTrue(m.reserve_request("steal", "h9", 99, now=late)[0])

    def test_p2p_ignores_unsolicited_receipt_and_releases_on_send_failure(self):
        bus = _MemBus()
        thief = FarmModel(now=self.T0)
        thief.gold = 9_999
        ad = _MockAdapter(bus, "me", "我")
        svc = FarmP2PService(thief, ad)
        bus.nodes["me"] = svc
        bus.online = {"me", "evil"}
        out = svc.on_message("evil", EV_STEAL_RESP, {"pv": CFG.P2P_PROTOCOL_VERSION, "caught": True, "plot": 0,
                                                     "fine": 10 ** 9, "msg": "伪造弹窗"})
        self.assertTrue(out.get("ignored"))
        self.assertEqual(thief.gold, 9_999)
        self.assertEqual(ad.ui_events, [])  # 不弹任何提示
        self.assertEqual(ad.saved, 0)
        # 对方在线但发包失败：登记自动退回，不占名额
        ad.is_peer_online = lambda pid: True  # type: ignore[method-assign]
        ad.send_to_peer = lambda pid, t, payload: False  # type: ignore[method-assign]
        self.assertFalse(svc.request_steal("evil", 0, now=self.T0))
        self.assertFalse(svc.request_water("evil", 1))
        self.assertEqual(thief.pending_count("water", now=self.T0), 0)
        self.assertEqual(thief.pending_count("steal", now=self.T0), 0)
        self.assertEqual(thief.remaining_daily_steal_total(now=self.T0), CFG.MAX_STEAL_DAILY_TOTAL)


if __name__ == "__main__":
    unittest.main()
