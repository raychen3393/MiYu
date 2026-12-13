"""4.6.5 桌宠背部装扮崩溃修复回归测试：
  · 只穿「星云披风」、不戴翅膀时 _paint_back_wear 不能再 UnboundLocalError（flap）
  · 每件背部装扮分支用到的局部变量都必须在自己分支里先赋值
"""
from __future__ import annotations

import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts: str) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class V465PetWearTests(unittest.TestCase):
    def test_back_wear_blocks_define_their_own_locals(self):
        """背部装扮每个 if "xxx" in wear 分支用到的局部变量（如 flap）必须在本分支里先赋值，
        否则单穿一件（例如只穿星云披风、不戴翅膀）会 UnboundLocalError。"""
        import ast
        tree = ast.parse(_read("miyu", "fun.py"))
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_paint_back_wear")
        shared = {a.arg for a in fn.args.args} | {"t"}
        checked = 0
        for node in fn.body:
            if not (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
                    and isinstance(node.test.left, ast.Constant) and isinstance(node.test.ops[0], ast.In)):
                continue
            stored = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            loaded = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
            for name in ("flap", "col", "lift"):
                if name in loaded and name not in shared:
                    self.assertIn(name, stored, f"{node.test.left.value} 分支用到 {name} 却没有自己赋值")
            checked += 1
        self.assertGreaterEqual(checked, 3)


if __name__ == "__main__":
    unittest.main()
