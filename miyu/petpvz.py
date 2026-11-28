"""
密语 4.2 · 《🌻 萌宠大战捣蛋怪 3.0》兼容导出入口。
核心逻辑与渲染已拆分至 miyu/pvz/ 子包（pvz_config / pvz_sim / pvz_view / pvz_dialogs），
此文件保留 2.0 公开符号以保证全项目零破坏兼容。
"""
from __future__ import annotations

from .pvz.pvz_config import (
    CELL_H,
    CELL_W,
    COLS,
    HUD_H,
    LANES,
    MOWER_W,
    PVZ_BY_ID,
    PVZ_DIFF_CFG,
    PVZ_PLANTS,
    PVZ_SCENES,
    PVZ_ZOMBIES,
    build_pvz_wave as _build_pvz_wave,
    cell_center as _cell_center,
)
from .pvz.pvz_sim import PvZSim, make_pvz_sim
from .pvz.pvz_view import PetPvZDialog, _PvZStage

__all__ = [
    "LANES", "COLS", "MOWER_W", "CELL_W", "CELL_H", "HUD_H",
    "PVZ_DIFF_CFG", "PVZ_PLANTS", "PVZ_BY_ID", "PVZ_SCENES", "PVZ_ZOMBIES",
    "_cell_center", "_build_pvz_wave",
    "PvZSim", "make_pvz_sim", "_PvZStage", "PetPvZDialog",
]
