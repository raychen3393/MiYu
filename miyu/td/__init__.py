"""
密语 · 《🥕 萌宠保卫战 3.0》子包
分层架构：
  - td_config.py  : 纯数值与规则配置（零 Qt）
  - td_sim.py     : 30 tick/s 确定性模拟核心、回放与状态哈希（零 Qt）
  - td_view.py    : 纯 QPainter 2.5D 黏土渲染与爽感反馈层
  - td_dialogs.py : 炮塔分支进化选择、羁绊图鉴、信息卡等交互弹窗
"""
from __future__ import annotations

from . import td_config, td_sim

__all__ = ["td_config", "td_sim"]
