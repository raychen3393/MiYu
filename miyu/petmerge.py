"""
密语 4.2 · 「🍉 合成大萌宠 3.0」兼容导出入口。
核心 60Hz 确定性物理引擎与渲染已拆分至 miyu/merge/ 子包，此文件保持 2.0 全部公开符号向后兼容。
"""
from __future__ import annotations

from .merge.merge_config import MERGE_CONTAINERS, MERGE_DIFF_CFG, MERGE_TIERS
from .merge.merge_sim import MergeBall as _MergeBall, MergeSim, make_merge_sim
from .merge.merge_view import MergePetDialog, _MergePetStage, _TierStrip, paint_merge_ball

__all__ = [
    "MERGE_TIERS", "MERGE_DIFF_CFG", "MERGE_CONTAINERS",
    "_MergeBall", "MergeSim", "make_merge_sim",
    "_TierStrip", "_MergePetStage", "MergePetDialog", "paint_merge_ball",
]
