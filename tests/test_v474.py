"""4.7.4 专项测试:
  · 版本号与更新日志同步(4.7.4)
  · 恶魔牌多人连开枪 startAt 调度不提前抢断上一枪(保证每枪都能走到 fireAt)
  · 换局清零 lastDrinkSig / lastRevSig / lastPlaySig / funnyUntil，且 dSig / rSig 包含 gid
  · characters.js 每帧归零 head.rotation.z 防永久歪头、空弹后放枪、物种嘴长/帽镜元数据
  · fx.js 8 种淘汰动作与 4 种空枪庆祝关键修复(白旗挂右手、礼花慢放步长 dt*rate、擦汗/比耶隐藏手牌、零真光源)
  · index.html 零 backdrop-filter / drop-shadow、#lwSub 避开 .banner、窄窗顶栏不换行、观战收起式互动按钮、slowmo 层级不盖顶栏
  · tavern.js 钢琴酒瓶与小橘猫 z 坐标分离不穿模、新氛围块零真光源
"""
from __future__ import annotations

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from miyu import changelog, version           # noqa: E402
from miyu.liar import rules as R              # noqa: E402


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class V474LiarVisualAndLogicTests(unittest.TestCase):
    def test_version_and_changelog_474(self):
        self.assertGreaterEqual(tuple(int(x) for x in version.VERSION.split(".")), (4, 7, 4))
        entry = next(e for e in changelog.CHANGELOG if e[0] == "4.7.4")
        notes = "\n".join(entry[2])
        self.assertIn("恶魔牌", notes)
        self.assertIn("举白旗", notes)
        self.assertIn("小橘猫", notes)

    def test_devil_multishot_schedule_never_preempts_previous_fire(self):
        """数学复现 embed.js 4.7.4 多枪调度：每一枪的 startAt 必须严格大于前一枪 fireAt，确保每枪完整响枪。"""
        shot_at = R.SHOT_AT
        shot_gap = R.SHOT_GAP
        shots = []
        for i in range(5):
            fire_at = shot_at + i * shot_gap
            start_at = 0.0 if i == 0 else min(fire_at - 0.55, shots[i - 1]["fireAt"] + 0.65)
            aim_dur = max(0.55, fire_at - start_at)
            shots.append({"fireAt": fire_at, "startAt": start_at, "aimDur": aim_dur})
        for i in range(len(shots)):
            self.assertGreaterEqual(shots[i]["aimDur"], 0.55)
            if i > 0:
                # 第 i 枪开始时必须晚于第 i-1 枪响枪时间至少 0.6s，彻底修复 4.7.3 提前 0.3s 跳过前面所有人的 bug
                self.assertGreaterEqual(shots[i]["startAt"] - shots[i - 1]["fireAt"], 0.6)
        js = _read("web", "farm3d", "src", "liar3d", "embed.js")
        self.assertIn("const startAt = i === 0 ? 0 : Math.min(fireAt - 0.55, shots[i - 1].fireAt + 0.65);", js)
        self.assertIn("if (el >= x.startAt) { cur = x; curIdx = i; }", js)
        self.assertNotIn("el >= x.fireAt - ra.shotAt", js)

    def test_embed_new_game_reset_and_slowmo_sync(self):
        js = _read("web", "farm3d", "src", "liar3d", "embed.js")
        self.assertIn("lastPlaySig = '';", js)
        self.assertIn("lastRevSig = '';", js)
        self.assertIn("lastDrinkSig = '';", js)
        self.assertIn("e.funnyUntil = 0;", js)
        self.assertIn("const dSig = `${st.gid || ''}|${st.round}|", js)
        self.assertIn("const rSig = `${st.gid || ''}|${st.round}|", js)
        # 慢动作 0.55s @ 0.45x + 按动作真实进度 dth.el 判定变幽灵
        self.assertIn("t < closeup.t0 + 0.55) ? 0.45 : 1", js)
        self.assertIn("dth.el >= deathDuration(dth.style)", js)
        self.assertIn("watchEmoBtn", js)

    def test_characters_head_reset_and_metadata(self):
        ch = _read("web", "farm3d", "src", "liar3d", "characters.js")
        self.assertIn("ud.head.rotation.z = 0;", ch)
        self.assertNotIn("ud.head.rotation.z +=", ch)
        self.assertIn("snoutLen, hasHat, hasShades", ch)
        self.assertIn("(!rouletteState.bang && el > fireAt + 0.1)", ch)

    def test_fx_fixes_and_hard_constraints(self):
        fx = _read("web", "farm3d", "src", "liar3d", "fx.js")
        self.assertIn("ud.rightFore.add(flag);", fx)                    # 白旗绑在手上，绝不悬空
        self.assertNotIn("fx.flag.position.y = 0.9", fx)                # 不再永久污染白旗高度
        self.assertIn("const step = dt * (ud.death.rate || 1);", fx)    # 礼花重力/阻尼同步乘慢放倍率
        self.assertIn("ud.handCards.visible = false;", fx)              # 擦汗/比耶时隐藏手牌防穿模
        self.assertIn("ud.handCards.visible = true;", fx)               # 结束与重置恢复手牌
        self.assertIn("makeGhostBodyGeo", fx)                           # 一体光滑小幽灵无接缝
        self.assertIn("ud.hasShades ? 0.248 : 0.236", fx)               # 墨镜不遮蚊香眼
        self.assertIn("makeFlameGeo", fx)                               # 流线多层喷火
        for bad in ("PointLight", "SpotLight", "DirectionalLight", "OrbitControls", "http://", "https://", "pow("):
            self.assertNotIn(bad, fx)

    def test_html_anti_overlap_and_zero_backdrop_filter(self):
        html = _read("assets", "liar3d", "index.html")
        self.assertNotIn("backdrop-filter", html)
        self.assertNotIn("drop-shadow", html)
        self.assertIn('id="watchEmoBtn"', html)
        self.assertIn("#fpDeath.v-slowmo{z-index:9}", html)             # 终局黑边不压顶栏和横幅
        # 遗言字幕 top 必须大于结果横幅 top:72px + 高度，绝不撞车
        m_ban = re.search(r"\.banner\{[^}]*top:(\d+)px", html)
        m_lw = re.search(r"#lwSub\{[^}]*top:(\d+)px", html)
        self.assertIsNotNone(m_ban)
        self.assertIsNotNone(m_lw)
        self.assertGreaterEqual(int(m_lw.group(1)) - int(m_ban.group(1)), 48)

    def test_tavern_cat_clears_bottles_and_zero_new_lights(self):
        tv = _read("web", "farm3d", "src", "liar3d", "tavern.js")
        m_bot = re.search(r"b\.position\.set\([^,]+,\s*1\.44,\s*(-?\d+(?:\.\d+)?)\)", tv)
        m_cat = re.search(r"cat\.position\.set\([^,]+,\s*1\.32,\s*(-?\d+(?:\.\d+)?)\)", tv)
        self.assertIsNotNone(m_bot)
        self.assertIsNotNone(m_cat)
        # 钢琴酒瓶与小橘猫 z 间距 >= 0.30m，彻底告别穿模
        self.assertGreaterEqual(abs(float(m_cat.group(1)) - float(m_bot.group(1))), 0.30)
        block = tv.split("4.7.0 酒馆氛围")[1].split("3. 核心")[0]
        for light in ("PointLight(", "SpotLight(", "DirectionalLight("):
            self.assertNotIn(light, block)


if __name__ == "__main__":
    unittest.main()
