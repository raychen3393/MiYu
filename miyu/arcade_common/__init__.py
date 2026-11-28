"""
密语 · 游乐厅 3.0 通用基础设施（严格零 Qt 依赖）。
供《萌宠保卫战 3.0》《萌宠大战捣蛋怪 3.0》《合成大萌宠 3.0》《云端跳跳乐 3.0》直接复用：
  - determinism.py : sha256 种子派生、独立 DeterministicRNG、固定步长 FixedTickRunner、精度量化与状态哈希
  - replay.py      : 操作序列录制、RLE/紧凑序列化、倍速回放器、确定性重放验证 verify_replay
  - mutators.py    : 每日(YYYY-MM-DD)/每周(ISO 周)确定性词条抽选（带互斥冲突检查）
  - leaderboard.py : 多榜局域网排行榜模型、协议 pv=1 同步载荷、延迟/后台回放验证队列
  - vfx.py         : 统一「特效强度」(full / simple / off) 与「屏幕微震」开关配置
"""
from __future__ import annotations

from . import determinism, leaderboard, mutators, replay, vfx

__all__ = ["determinism", "replay", "mutators", "leaderboard", "vfx"]
