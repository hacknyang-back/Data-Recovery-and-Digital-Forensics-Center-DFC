"""The Rust module of `native/` for the search in blocks. It finds the same places as the Python in `carve.py`, which also decides what they
mean. Absent or of another version: `load()` is None and Python does the work. A failure inside a running search is an error, never a silent change of engine."""
import ctypes
import functools
import os
import sys
import threading
from array import array
from pathlib import Path


INTERFACE = 1
NAME = {"win32": "dfc_scan.dll", "darwin": "libdfc_scan.dylib"}.get(sys.platform, "libdfc_scan.so")


@functools.lru_cache(1)
def load():
    path = Path(os.environ.get("DFC_SCAN_LIB") or Path(__file__).parent / NAME)
    try:
        lib = ctypes.CDLL(str(path))
        lib.dfc_scan_version.restype = ctypes.c_uint32
        if lib.dfc_scan_version() != INTERFACE:
            return None
        size, ptr, num = ctypes.c_size_t, ctypes.c_void_p, ctypes.c_uint64
        for name, args in (("dfc_find_file", (ptr, ctypes.c_ssize_t, num, size, size, ptr, size)), ("dfc_find_bytes", (ptr, ctypes.c_char_p, size, size, ptr, size)),
                           ("dfc_sectors_file", (ctypes.c_ssize_t, num, size, ptr, size)), ("dfc_sectors_bytes", (ctypes.c_char_p, size, ptr, size))):
            getattr(lib, name).argtypes, getattr(lib, name).restype = args, ctypes.c_int64
        lib.dfc_finder_new.argtypes, lib.dfc_finder_new.restype = (ctypes.c_char_p, ptr, size, size, ctypes.c_char_p, size), ptr
        lib.dfc_finder_free.argtypes, lib.dfc_finder_free.restype = (ptr,), None
        return lib
    except (OSError, AttributeError):
        return None


class Search:
    """Calls one of the functions, first on the file itself, then on bytes that Python has read (a block that cannot be read, an E01)."""
    ROOM = 4096

    def __init__(self, src, chunk):
        self.lib, self.src, self.chunk, self.mine = load(), src, chunk, threading.local()
        self.handle = None
        if f := getattr(src, "second", None):  # its own: reading at a place moves the pointer of a handle in Windows
            self.handle = f.fileno()
            if os.name == "nt":
                import msvcrt
                self.handle = msvcrt.get_osfhandle(self.handle)

    def _call(self, fn, *args):
        out = getattr(self.mine, "out", None) or array("Q", bytes(8 * self.ROOM))
        while True:
            n = fn(*args, out.buffer_info()[0], len(out))
            if n < -1:
                raise RuntimeError("the search module failed / 찾기 모듈이 실패했습니다")
            if n <= len(out):
                self.mine.out = out if len(out) == self.ROOM else None
                return None if n < 0 else out[:n]
            out = array("Q", bytes(8 * n))

    def __call__(self, off, n):
        n = min(n, self.src.size - off)
        if self.handle is not None and (r := self.on_file(off, n)) is not None:
            return r
        return self.on_bytes(self.src(off, n))


class Finder(Search):
    def __init__(self, src, marks, chunk, jpeg, following):
        super().__init__(src, chunk)
        lens = array("I", map(len, marks))
        self.f = self.lib.dfc_finder_new(b"".join(marks), lens.buffer_info()[0], len(marks), marks.index(jpeg) if jpeg in marks else ctypes.c_size_t(-1).value,
                                         following, len(following))
        if not self.f:
            raise RuntimeError("the search module could not be prepared / 찾기 모듈을 준비하지 못했습니다")

    def __del__(self):
        if getattr(self, "f", None):
            self.lib.dfc_finder_free(self.f)

    def on_file(self, off, n):
        return self._call(self.lib.dfc_find_file, self.f, self.handle, off, n, self.chunk)

    def on_bytes(self, b):
        return self._call(self.lib.dfc_find_bytes, self.f, b, len(b), self.chunk)


class Sectors(Search):
    def on_file(self, off, n):
        return self._call(self.lib.dfc_sectors_file, self.handle, off, n)

    def on_bytes(self, b):
        return self._call(self.lib.dfc_sectors_bytes, b, len(b))
