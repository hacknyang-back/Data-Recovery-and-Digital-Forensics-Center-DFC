r"""배포본 하나를 켜서 잰다(Windows): 시작 시간, 쉴 때 CPU, 프로세스마다의 메모리, 화면마다의 메모리, 작업 시간, 설치 크기.

    python scripts/bench/app.py "<압축을 푼 폴더>" data/bench/big/random1.img data/bench/many.img 결과.json

- 프로그램은 배포본의 것 그대로이다. 원격 조종 포트만 WebView2의 환경 변수로 연다(app.mjs가 붙는다).
- 이미지 파일만 다룬다. 결과를 저장하거나 증거를 등록할 때 제품은 연결된 가상 디스크를 확인하려고 이 PC의 디스크 목록을 묻는데,
  여기서는 그 물음(winplat.backing_files)에만 정해진 답(없음)을 준다. 제품의 보호는 바꾸지 않는다. 디스크 번호 확인은 그대로 돈다.
"""
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODE = next((HERE.parents[1] / "tools" / "dev").glob("node-*/node.exe"))
PORT = 9333
STUB = "import sys; sys.argv=['dfc','app','--parent-pipe']; from dfc import winplat; winplat.backing_files=lambda p: ([], True); import runpy; runpy.run_module('dfc', run_name='__main__')"


def tree(root):
    """이 프로그램이 띄운 프로세스들: [{pid, what, private, working, cpu}]"""
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "Get-CimInstance Win32_Process | Select ProcessId,ParentProcessId,Name,PrivatePageCount,WorkingSetSize,UserModeTime,KernelModeTime,CommandLine | ConvertTo-Json -Compress"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    every = json.loads(out)
    pids, grown = set(root), True
    while grown:
        more = {p["ProcessId"] for p in every if p["ParentProcessId"] in pids} - pids
        pids |= more
        grown = bool(more)
    res = []
    for p in every:
        if p["ProcessId"] in pids and p["Name"] != "conhost.exe":
            line, what = p["CommandLine"] or "", p["Name"]
            if what == "msedgewebview2.exe":
                kind = line.split("--type=")[1].split()[0] if "--type=" in line else "browser"
                sub = line.split("--utility-sub-type=")[1].split()[0].split(".")[0] if "--utility-sub-type=" in line else ""
                what = f"webview2 {kind} {sub}".strip()
            res.append({"pid": p["ProcessId"], "what": what, "private": round(p["PrivatePageCount"] / 2**20, 1), "working": round(p["WorkingSetSize"] / 2**20, 1),
                        "cpu": (p["UserModeTime"] + p["KernelModeTime"]) / 1e7})
    return res


def total(ps, name="private"):
    return {"python": round(sum(p[name] for p in ps if p["what"].startswith("python")), 1), "window": round(sum(p[name] for p in ps if p["what"].endswith("DFC.exe")), 1),
            "webview2": round(sum(p[name] for p in ps if p["what"].startswith("webview2")), 1), "all": round(sum(p[name] for p in ps), 1), "processes": len(ps)}


def page(want=lambda u: u.startswith("http://127.0.0.1")):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=1) as r:
            return next((p["url"] for p in json.load(r) if p["type"] == "page" and want(p["url"])), None)
    except OSError:
        return None


class Window:
    def __init__(self, home, data, backend=False):
        self.env = {**os.environ, "DFC_DATA_DIR": str(data), "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={PORT}"}
        self.home, self.backend = home, None
        if backend:
            self.backend = subprocess.Popen([home / "app/python/python.exe", "-B", "-X", "utf8", "-c", STUB], cwd=home / "app", stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, env={**self.env, "DFC_APP_DIR": str(home)}, creationflags=0x08000000)
            print("backend:", json.loads(self.backend.stdout.readline())["event"], flush=True)
        t = time.perf_counter()
        self.p = subprocess.Popen([home / "HackNyang DFC.exe"], env=self.env)
        while not page():
            if self.p.poll() is not None or time.perf_counter() - t > 60:
                raise SystemExit("창이 뜨지 않았다")
            time.sleep(.02)
        self.shown = time.perf_counter() - t

    def ask(self, *args):
        r = subprocess.run([NODE, HERE / "app.mjs", str(PORT), *map(str, args)], capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            raise SystemExit(r.stderr[-3000:])
        return json.loads(r.stdout.splitlines()[-1])

    def minimize(self, on=True):
        """작업 표시줄로 내렸다가 되돌린다. 이 창의 프로세스에서 핸들을 받으므로 다른 창은 건드리지 않는다."""
        subprocess.run(["powershell", "-NoProfile", "-Command", f"$h=(Get-Process -Id {self.p.pid}).MainWindowHandle; "
                        "Add-Type -Namespace W -Name U -MemberDefinition '[DllImport(\"user32.dll\")] public static extern bool ShowWindowAsync(System.IntPtr h, int n);'; "
                        f"$null=[W.U]::ShowWindowAsync($h, {6 if on else 9})"], check=True)
        time.sleep(20)

    def look(self):
        return tree([self.p.pid, *([self.backend.pid] if self.backend else [])])

    def close(self):
        subprocess.run(["taskkill", "/PID", str(self.p.pid)], capture_output=True)  # WM_CLOSE: 사용자가 창을 닫는 것과 같다
        try:
            self.p.wait(20)
        except subprocess.TimeoutExpired:
            self.p.kill()
        if self.backend:
            self.backend.stdin.close()
            self.backend.wait(20)
        while page(lambda u: True):
            time.sleep(.2)
        time.sleep(1)


def main():
    home, disk, many, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), Path(sys.argv[4])
    files = [f for f in home.rglob("*") if f.is_file()]
    res = {"install": {"files": len(files), "mb": round(sum(f.stat().st_size for f in files) / 2**20)}}
    with tempfile.TemporaryDirectory(dir=many.parent, ignore_cleanup_errors=True) as td:
        first = []
        for i in range(6):  # 첫 번째는 WebView2가 자료 폴더를 새로 만드는 때라 따로 적는다
            w = Window(home, Path(td) / "start")
            first.append(round(w.shown + w.ask("paint")["paint"] / 1000, 2))
            if i == 5:
                time.sleep(20)
                a, t = w.look(), time.perf_counter()
                time.sleep(60)
                b, sec = w.look(), time.perf_counter() - t
                was = {p["pid"]: p["cpu"] for p in a}
                used = sum(p["cpu"] - was.get(p["pid"], 0) for p in b)
                res["idle"] = {"cpu_percent_of_one_core": round(100 * used / sec, 2), "cpu_percent_of_pc": round(100 * used / sec / os.cpu_count(), 3), "private_mb": total(b),
                               "working_set_mb": total(b, "working"), "each": b}
            w.close()
        res["start_seconds"] = {"first": first[0], "median": statistics.median(first[1:]), "all": first}
        print(json.dumps({k: v for k, v in res.items()}, ensure_ascii=False)[:600], flush=True)
        w = Window(home, Path(td) / "work", backend=True)
        try:
            res["jobs"] = w.ask("prepare", disk, many)
            print(json.dumps(res["jobs"], ensure_ascii=False), flush=True)
            res["screens"] = {}
            for name in ("blank", "bench", "disk", "deleted", "timeline", "carving", "carving-end", "minimized", "restored", "after-carving", "blank-again"):
                if name in ("minimized", "restored"):
                    w.minimize(name == "minimized")
                    info = {}
                else:
                    info = w.ask("go", name, out.with_name(f"{out.stem}-{name}.png").resolve())
                ps = w.look()
                main_page = max((p for p in ps if p["what"] == "webview2 renderer"), key=lambda p: p["private"])
                res["screens"][name] = {**info, "private_mb": total(ps), "working_set_mb": total(ps, "working"), "renderer_mb": main_page["private"], "each": [[p["what"], p["private"], p["working"]] for p in ps]}
                print(name, info, total(ps), "renderer", main_page["private"], "working", total(ps, "working")["all"], flush=True)
        finally:
            w.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
