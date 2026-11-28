"""
游乐厅 3.0 统一「特效强度」与「屏幕微震」配置（零 Qt 依赖）。
所有游乐厅小游戏统一通过本模块读取玩家偏好，默认「完整特效 + 轻度微震」。
"""
from __future__ import annotations

VFX_LEVELS: tuple[tuple[str, str], ...] = (
    ("full", "完整特效"),
    ("simple", "简洁模式"),
    ("off", "关闭特效"),
)
VFX_IDS: set[str] = {k for k, _ in VFX_LEVELS}


def get_vfx_level(win) -> str:
    if win is None:
        return "full"
    fun_cfg = getattr(win, "fun", None)
    if isinstance(fun_cfg, dict):
        v = str(fun_cfg.get("arcade_vfx") or "full")
        if v in VFX_IDS:
            return v
    v2 = str(getattr(win, "arcade_vfx", "full") or "full")
    return v2 if v2 in VFX_IDS else "full"


def set_vfx_level(win, level: str) -> str:
    lv = level if level in VFX_IDS else "full"
    if win is not None:
        win.arcade_vfx = lv
        fun_cfg = getattr(win, "fun", None)
        if isinstance(fun_cfg, dict):
            fun_cfg["arcade_vfx"] = lv
    return lv


def is_shake_enabled(win) -> bool:
    if win is None:
        return True
    fun_cfg = getattr(win, "fun", None)
    if isinstance(fun_cfg, dict) and "arcade_shake" in fun_cfg:
        return bool(fun_cfg["arcade_shake"])
    return bool(getattr(win, "arcade_shake", True))


def set_shake_enabled(win, on: bool) -> bool:
    flag = bool(on)
    if win is not None:
        win.arcade_shake = flag
        fun_cfg = getattr(win, "fun", None)
        if isinstance(fun_cfg, dict):
            fun_cfg["arcade_shake"] = flag
    return flag


def vfx_budget(win) -> dict[str, object]:
    """返回各渲染子系统的统一开关与缩放参数，供所有游乐厅画布直接使用。"""
    lv = get_vfx_level(win)
    shake = is_shake_enabled(win) and lv != "off"
    if lv == "off":
        return {
            "level": "off",
            "particles": 0.0,
            "damage_nums": False,
            "hit_flash": False,
            "slowmo": False,
            "confetti": False,
            "coin_fly": False,
            "shake": False,
        }
    if lv == "simple":
        return {
            "level": "simple",
            "particles": 0.4,
            "damage_nums": True,
            "hit_flash": True,
            "slowmo": False,
            "confetti": False,
            "coin_fly": False,
            "shake": shake,
        }
    return {
        "level": "full",
        "particles": 1.0,
        "damage_nums": True,
        "hit_flash": True,
        "slowmo": True,
        "confetti": True,
        "coin_fly": True,
        "shake": shake,
    }
