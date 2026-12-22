"""Copy programs with exactly the DLLs beside them that they import, directly or indirectly.
usage: pefiles.py <source folder> <destination> <program.exe> [...]"""
import shutil
import struct
import sys
from pathlib import Path


def imports(path):
    """DLL names in the import and delay-import tables of a PE file."""
    d = Path(path).read_bytes()
    pe = struct.unpack_from("<I", d, 60)[0]
    n_sec, opt = struct.unpack_from("<H", d, pe + 6)[0], struct.unpack_from("<H", d, pe + 20)[0]
    dirs = pe + 24 + (112 if struct.unpack_from("<H", d, pe + 24)[0] == 0x20B else 96)
    secs = [struct.unpack_from("<IIII", d, pe + 24 + opt + 40 * i + 8) for i in range(n_sec)]

    def off(rva):
        return next(rva - va + raw for vs, va, rs, raw in secs if va <= rva < va + max(vs, rs))
    out = set()
    for index, step, name in ((1, 20, 12), (13, 32, 4)):
        rva = struct.unpack_from("<I", d, dirs + 8 * index)[0]
        if not rva:
            continue
        o = off(rva)
        while x := struct.unpack_from("<I", d, o + name)[0]:
            q = off(x)
            out.add(d[q:d.index(b"\0", q)].decode().lower())
            o += step
    return out


def copy(src, dst, *programs):
    src, dst = Path(src), Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    have = {f.name.lower(): f for f in src.iterdir()}
    todo, seen = [p.lower() for p in programs], set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        shutil.copy2(have[name], dst)
        todo += [i for i in imports(have[name]) if i in have]
    return sorted(seen)


if __name__ == "__main__":
    print(f"{sys.argv[3]}: {len(copy(*sys.argv[1:]))} files")
