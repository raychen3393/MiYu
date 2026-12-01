"""4.4.1：表情包自动找回 / 诊断信息 / 工程拆分后的导入路径。"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fakeqt"))

from miyu import stickers as ST  # noqa: E402

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7V\x01\x1c\x00\x00\x00\x00IEND\xaeB`\x82")


def _png(n: int) -> bytes:
    return PNG + bytes([n])            # 内容不同 → id 不同；文件头仍是合法 PNG


class StickerRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = os.path.join(self.tmp, "old", "cache")      # 以前的位置（比如旧 exe 旁边的 MiYuData）
        self.new = os.path.join(self.tmp, "new", "cache")      # 现在的位置

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_empty_folder_recovers_from_other_location_copy_only(self):
        src = ST.StickerStore(self.old, search=[])
        ids = [src.add(_png(i)) for i in range(5)]
        self.assertTrue(all(ids))
        # Windows 上连续写的几个文件修改时间可能一样：给每个文件定一个明确的先后时间
        base = 1_700_000_000
        for k, sid in enumerate(ids):
            os.utime(os.path.join(self.old, sid + ".bin"), (base + k * 10, base + k * 10))
        st = ST.StickerStore(self.new, search=[self.old, self.new])
        st.load()
        self.assertEqual(len(st.items), 5)
        self.assertEqual([it["id"] for it in st.items], list(reversed(ids)))              # 先后顺序不变（最新的在前）
        self.assertEqual(st.stats["recovered"], 5)
        self.assertEqual(len(os.listdir(self.old)), 5)                                     # 原文件不动
        self.assertIn("找回 5 个", st.describe())
        # 再打开一次：当前位置已经有了，不会重复找
        st2 = ST.StickerStore(self.new, search=[self.old, self.new])
        st2.load()
        self.assertEqual((len(st2.items), st2.stats["recovered"]), (5, 0))

    def test_not_recovered_when_folder_has_stickers_or_user_cleared(self):
        ST.StickerStore(self.old, search=[]).add(_png(1))
        mine = ST.StickerStore(self.new, search=[])
        mine.add(_png(2))
        st = ST.StickerStore(self.new, search=[self.old])
        st.load()
        self.assertEqual(len(st.items), 1)                     # 已有自己的表情包：不去别处搬
        st.clear()                                             # 用户主动清空
        st3 = ST.StickerStore(self.new, search=[self.old])
        st3.load()
        self.assertEqual(st3.items, [])                        # 不会被自动找回来

    def test_unreadable_files_kept_and_reported(self):
        os.makedirs(self.new)
        with open(os.path.join(self.new, "deadbeef.bin"), "wb") as f:
            f.write(b"MIYUSTK9garbage")
        ST.StickerStore(self.new, search=[]).add(_png(3))
        st = ST.StickerStore(self.new, search=[])
        st.load()
        self.assertEqual((st.stats["loaded"], st.stats["bad"]), (1, 1))
        self.assertTrue(os.path.exists(os.path.join(self.new, "deadbeef.bin")))
        self.assertIn("读不出来", st.describe())

    def test_candidate_dirs_cover_portable_and_system(self):
        c = ST.candidate_dirs()
        norm = lambda p: os.path.normcase(os.path.abspath(p))  # noqa: E731
        self.assertIn(norm(os.path.join(ST.portable_dir(), "cache")), c)
        self.assertIn(norm(os.path.join(ST.system_dir(), "cache")), c)
        self.assertEqual(len(c), len(set(c)))
        self.assertEqual(ST.StickerStore(self.new).search, [])  # 指定文件夹时不翻别处

    def test_selfcheck_line(self):
        from miyu import selfcheck
        st = ST.StickerStore(self.new, search=[])
        st.add(_png(4))
        level, text = selfcheck._stickers(st)
        self.assertEqual(level, "info")
        self.assertIn("1 个", text)


class SplitModuleTests(unittest.TestCase):
    def test_old_import_paths_still_work(self):
        from miyu.farm.farm_canvas2d import _FarmCanvas as C2
        from miyu.farm.farm_model import FarmModel, _day_from_ts
        from miyu.farm.farm_season import SeasonMixin
        from miyu.farm.farm_social import SocialMixin
        from miyu.farm.farm_widget import _FarmCanvas
        self.assertIs(C2, _FarmCanvas)
        self.assertTrue(issubclass(FarmModel, SocialMixin) and issubclass(FarmModel, SeasonMixin))
        self.assertRegex(_day_from_ts(1_795_700_000.0), r"^\d{4}-\d\d-\d\d$")
        for name in ("handle_steal_request", "public_snapshot", "add_exhibit_normal", "claim_coop_reward", "check_achievements"):
            self.assertTrue(callable(getattr(FarmModel, name)))

    def test_packaging_lists_new_modules(self):
        with open(os.path.join(ROOT, "MiYu.spec"), encoding="utf-8") as f:
            spec = f.read()
        for m in ("farm_social", "farm_season", "farm_canvas2d"):
            self.assertIn(f'"miyu.farm.{m}"', spec)

    def test_old_3d_style_removed(self):
        src = os.path.join(ROOT, "web", "farm3d", "src")
        self.assertFalse(os.path.exists(os.path.join(src, "toon.js")))
        self.assertFalse(os.path.exists(os.path.join(src, "preview44.js")))
        with open(os.path.join(src, "look-painterly.js"), encoding="utf-8") as f:
            self.assertNotIn("Kuwahara", f.read())
        with open(os.path.join(ROOT, "build.bat"), encoding="utf-8") as f:
            self.assertIn("npm ci", f.read())


if __name__ == "__main__":
    unittest.main()
