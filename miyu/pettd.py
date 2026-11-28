"""
密语 · 《🥕 萌宠保卫战 3.0》兼容入口模块。
完整实现已分层至 miyu/td/（td_config.py / td_sim.py / td_view.py / td_dialogs.py），
本文件保留所有 2.0 公开符号导出，确保 arcade.py、window/games.py 与既有单测零破坏兼容。
"""
from __future__ import annotations

from .td.td_config import (
    COLS,
    HUD_H,
    ROWS,
    TD_DIFF_CFG,
    TD_MAPS,
    TD_SYNERGIES,
    TD_SYNERGY_BY_ID,
    TD_TOWERS,
    TD_TOWER_BY_ID,
    TILE,
    build_wave as _build_wave,
    expand_path_tiles as _expand_path_tiles,
    tile_center as _tile_center,
)
from .td.td_sim import TDSim
from .td.td_view import PetTDDialog, _TDStage

__all__ = [
    "TILE", "COLS", "ROWS", "HUD_H",
    "TD_DIFF_CFG", "TD_MAPS", "TD_TOWERS", "TD_TOWER_BY_ID",
    "TD_SYNERGIES", "TD_SYNERGY_BY_ID",
    "_tile_center", "_expand_path_tiles", "_build_wave",
    "TDSim", "_TDStage", "PetTDDialog",
]
