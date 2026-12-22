"""CLI: python -m dfc serve | app | stop | status | engines | lab build <id> | lab list | accuracy"""
import argparse
import json
import sys

from . import config


def main():
    ap = argparse.ArgumentParser(prog="dfc")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve")
    app = sub.add_parser("app", help="desktop host: single instance, port fallback, run log (see appserver.py)")
    app.add_argument("--port", type=int)
    app.add_argument("--parent-pipe", action="store_true", help="stop when stdin is closed by the owner")
    sub.add_parser("stop", help="stop the instance started with 'app'")
    sub.add_parser("status")
    sub.add_parser("engines")
    sub.add_parser("accuracy", help="recovery accuracy vs. every lab manifest")
    lab = sub.add_parser("lab")
    lab.add_argument("action", choices=["list", "build"])
    lab.add_argument("id", nargs="?")
    a = ap.parse_args()
    if sys.platform == "win32":  # Korean Windows consoles default to cp949, which cannot print every file name
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if a.cmd == "serve":
        import uvicorn
        uvicorn.run("dfc.api:app", host=config.HOST, port=config.PORT)
    elif a.cmd == "app":
        from . import appserver
        sys.exit(appserver.main(a.port, a.parent_pipe))
    elif a.cmd == "stop":
        from . import appserver
        r = appserver.stop()
        print(r)
        sys.exit(1 if r == "still-running" else 0)
    elif a.cmd == "status":
        from . import appserver
        print(json.dumps(appserver.status(), indent=1, ensure_ascii=False))
    elif a.cmd == "engines":
        from . import engines
        for e in engines.all_engines():
            print(f"{'OK ' if e['available'] else '-- '} {e['name']:<28} {e['version'] or e['install']}")
    elif a.cmd == "lab":
        from . import labfactory
        if a.action == "list":
            for r in labfactory.list_recipes():
                print(r["id"], r["seed"], r["title"]["ko"])
        else:
            p, m = labfactory.build(labfactory.load_recipe(a.id))
            print(p, m["image_sha256"])
    elif a.cmd == "accuracy":
        from .accuracy import run
        print(json.dumps(run(), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
