"""
密语 · 「🌱 萌宠小农场」子包（第 6 款 2.5D 游乐厅小游戏）
分层架构：
  - farm_config.py : 纯配置（零 Qt）
  - farm_model.py  : 纯逻辑状态机与存档（零 Qt）
  - farm_p2p.py    : 局域网偷菜/赛季/合作订单协议适配器（第二期）
  - farm_widget.py : 45° 等距 2.5D 黏土画布与交互界面（按需懒加载）
"""
from __future__ import annotations

from . import farm_config, farm_model

__all__ = ["farm_config", "farm_model"]
