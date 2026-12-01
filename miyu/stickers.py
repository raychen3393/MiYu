"""
密语 · 表情包收藏
表情包是本软件唯一会保存到硬盘的内容(否则关掉就没了)。
Windows 上每个文件都用系统的 DPAPI 加密(绑定当前 Windows 账号):
在资源管理器里看到的只是一堆打不开的 .bin 文件,换台电脑或换个账号也解不开。
"""
from __future__ import annotations

import hashlib
import os
import sys

from .core import IMAGE_MAGIC, valid_image

HEADER_DPAPI = b"MIYUSTK1"
HEADER_PLAIN = b"MIYUSTK0"
MAX_STICKERS = 300
NO_RECOVER_MARK = ".cleared"      # 用户主动清空过：以后不再自动从别处找回


PORTABLE_NAME = "MiYuData"


def app_dir() -> str:
    """软件所在的文件夹(打包后是 exe 的位置)。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def portable_dir() -> str:
    return os.path.join(app_dir(), PORTABLE_NAME)


def system_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "MiYu")
    return os.path.join(os.path.expanduser("~"), ".miyu")


def base_dir() -> str:
    """密语所有数据的总文件夹。软件旁边有 MiYuData 文件夹就用它(便携模式),否则用系统默认位置。"""
    p = portable_dir()
    return p if os.path.isdir(p) else system_dir()


def default_dir() -> str:
    return os.path.join(base_dir(), "cache")


def candidate_dirs() -> list[str]:
    """表情包可能放过的所有位置（去重、按优先级）。
    更新时如果新 exe 和旧 exe 不在同一个文件夹（比如自己打包后从 dist 里打开、或者拷到别处），
    原来便携模式的 MiYuData 就找不到了；这里把常见位置都列出来，打开时自动找回。"""
    app = app_dir()
    roots = [
        portable_dir(),                                       # exe 旁边的 MiYuData（便携模式）
        system_dir(),                                         # 系统默认位置
        os.path.join(app, "dist", PORTABLE_NAME),             # 从源码运行时：打包出来的 dist\MiYuData
        os.path.join(os.path.dirname(app), PORTABLE_NAME),    # 从 dist 里运行时：项目根目录的 MiYuData
    ]
    out: list[str] = []
    for r in roots:
        d = os.path.normcase(os.path.abspath(os.path.join(r, "cache")))
        if d not in out:
            out.append(d)
    return out


def sniff_mime(data: bytes) -> str | None:
    for mime, magic in IMAGE_MAGIC.items():
        if data.startswith(magic) and valid_image(data, mime):
            return mime
    return None


# ---------------------------------------------------------------- Windows DPAPI
def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = BLOB()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(BLOB), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                   wintypes.DWORD, ctypes.POINTER(BLOB)]
    fn.restype = wintypes.BOOL
    if not fn(ctypes.byref(blob_in), None, None, None, None, 0x1, ctypes.byref(blob_out)):   # UI_FORBIDDEN
        raise OSError("DPAPI 失败")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def seal(data: bytes) -> bytes:
    if sys.platform == "win32":
        try:
            return HEADER_DPAPI + _dpapi(data, True)
        except Exception:
            pass
    return HEADER_PLAIN + data


def unseal(raw: bytes) -> bytes | None:
    try:
        if raw.startswith(HEADER_DPAPI) and sys.platform == "win32":
            return _dpapi(raw[len(HEADER_DPAPI):], False)
        if raw.startswith(HEADER_PLAIN):
            return raw[len(HEADER_PLAIN):]
    except Exception:
        return None
    return None


def mark_cleared(folder: str) -> None:
    """记下「用户主动清空了表情包」，免得下次打开又从别的位置自动找回来。"""
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, NO_RECOVER_MARK), "wb") as f:
            f.write(b"1")
    except OSError:
        pass


class StickerStore:
    def __init__(self, folder: str | None = None, search: list[str] | None = None) -> None:
        self.folder = folder or default_dir()
        # 自动找回时去哪些位置找；只在用默认位置时才找（测试或指定文件夹时不乱翻别处）
        self.search = search if search is not None else (candidate_dirs() if folder is None else [])
        self.items: list[dict] = []          # {"id", "data", "mime"},最新的在前
        self.loaded = False
        self.stats = {"folder": self.folder, "files": 0, "loaded": 0, "bad": 0, "recovered": 0, "from": []}

    @staticmethod
    def _bins(folder: str) -> list[str]:
        try:
            return [n for n in os.listdir(folder) if n.endswith(".bin")]
        except OSError:
            return []

    def recover(self) -> int:
        """从其它可能的位置把表情包复制回当前文件夹：只复制、不删除原文件，已经有的不重复。"""
        here = os.path.normcase(os.path.abspath(self.folder))
        have = set(self._bins(self.folder))
        got = 0
        for d in self.search:
            if os.path.normcase(os.path.abspath(d)) == here or len(have) >= MAX_STICKERS:
                continue
            took = 0
            for n in self._bins(d):
                if n in have or len(have) >= MAX_STICKERS:
                    continue
                src = os.path.join(d, n)
                try:
                    with open(src, "rb") as f:
                        raw = f.read()
                except OSError:
                    continue
                data = unseal(raw)
                if not data or not sniff_mime(data):           # 解不开（别的账号 / 别的电脑）就不搬
                    continue
                try:
                    os.makedirs(self.folder, exist_ok=True)
                    dst = os.path.join(self.folder, n)
                    with open(dst, "wb") as f:
                        f.write(raw)
                    st = os.stat(src)
                    os.utime(dst, (st.st_atime, st.st_mtime))     # 保留原来的先后顺序
                except OSError:
                    continue
                have.add(n)
                took += 1
            if took:
                got += took
                self.stats["from"].append(d)
        self.stats["recovered"] += got
        return got

    def load(self) -> None:
        self.loaded = True
        self.items = []
        if not self._bins(self.folder) and self.search and not os.path.exists(os.path.join(self.folder, NO_RECOVER_MARK)):
            self.recover()
        names = self._bins(self.folder)
        self.stats.update(folder=self.folder, files=len(names), loaded=0, bad=0)
        paths = []
        for n in names:
            p = os.path.join(self.folder, n)
            try:
                paths.append((os.path.getmtime(p), p))
            except OSError:
                continue
        paths.sort(key=lambda x: (-x[0], x[1]))            # 修改时间一样时按文件名，顺序每次都一致
        for _mt, path in paths[:MAX_STICKERS]:
            try:
                with open(path, "rb") as f:
                    data = unseal(f.read())
            except OSError:
                data = None
            mime = sniff_mime(data) if data else None
            if mime:
                self.items.append({"id": os.path.basename(path)[:-4], "data": data, "mime": mime})
            else:
                self.stats["bad"] += 1                       # 读不出来的文件原样留着，不删
        self.stats["loaded"] = len(self.items)

    def describe(self) -> str:
        """诊断信息里显示的一行：表情包在哪、有几个、有没有读不出来的、是不是刚从别处找回。"""
        if not self.loaded:
            self.load()
        st = self.stats
        st["loaded"] = len(self.items)
        text = f"{st['loaded']} 个,放在 {self.folder}"
        if st["bad"]:
            text += f";另有 {st['bad']} 个文件读不出来(可能来自别的 Windows 账号),已原样保留"
        if st["recovered"]:
            text += f";本次从 {'、'.join(st['from'])} 找回 {st['recovered']} 个"
        return text

    def ensure(self) -> None:
        if not self.loaded:
            self.load()

    def add(self, data: bytes, mime: str | None = None) -> str | None:
        """添加一个表情包,返回 id;已经有了就挪到最前面。"""
        self.ensure()
        mime = mime or sniff_mime(data)
        if not mime or not valid_image(data, mime):
            return None
        sid = hashlib.sha256(data).hexdigest()[:24]
        existing = next((it for it in self.items if it["id"] == sid), None)
        if existing:
            self.items.remove(existing)
            self.items.insert(0, existing)
            try:
                os.utime(os.path.join(self.folder, sid + ".bin"))
            except OSError:
                pass
            return sid
        os.makedirs(self.folder, exist_ok=True)
        with open(os.path.join(self.folder, sid + ".bin"), "wb") as f:
            f.write(seal(data))
        self.items.insert(0, {"id": sid, "data": data, "mime": mime})
        while len(self.items) > MAX_STICKERS:
            self.remove(self.items[-1]["id"])
        return sid

    def remove(self, sid: str) -> None:
        self.ensure()
        self.items = [it for it in self.items if it["id"] != sid]
        try:
            os.remove(os.path.join(self.folder, sid + ".bin"))
        except OSError:
            pass

    def clear(self, mark: bool = True) -> None:
        """清空表情包。mark=True（设置里「清空表情包」）会记下不要再自动找回；
        注销账户时 mark=False：文件夹已经整个删掉，不留任何痕迹，也不再去别处找。"""
        if not mark:
            self.items, self.loaded = [], True
            for n in self._bins(self.folder):
                try:
                    os.remove(os.path.join(self.folder, n))
                except OSError:
                    pass
            return
        self.ensure()
        for it in list(self.items):
            self.remove(it["id"])
        self.items = []
        mark_cleared(self.folder)
