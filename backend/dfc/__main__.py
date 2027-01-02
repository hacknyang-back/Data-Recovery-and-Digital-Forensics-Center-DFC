"""CLI: python -m dfc serve | app | stop | status | engines | volatility | lab build <id> | lab list | academy build|check | accuracy"""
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
    vol = sub.add_parser("volatility", help="get Volatility 3, which is not part of the Windows package")
    vol.add_argument("--accept-license", action="store_true", help="I have read and accept the Volatility Software License 1.0")
    sub.add_parser("accuracy", help="recovery accuracy vs. every lab manifest")
    lab = sub.add_parser("lab")
    lab.add_argument("action", choices=["list", "build"])
    lab.add_argument("id", nargs="?")
    aca = sub.add_parser("academy", help="values the lessons show: read them from the samples again (build), or compare (check)")
    aca.add_argument("action", choices=["build", "check"])
    a = ap.parse_args()
    if sys.platform == "win32":  # Korean Windows consoles default to cp949, which cannot print every file name
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if a.cmd == "serve":
        from . import appserver
        sys.exit(appserver.serve())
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
    elif a.cmd == "volatility":
        from . import engines
        from .engines import volatility
        info = engines.detect("volatility3")
        if info["available"]:
            print(f"Volatility 3 {info['version']}: 준비됨 / ready")
        elif not a.accept_license:
            print(volatility.ABOUT)
        elif sys.platform != "win32":
            print(info["install"])
        else:
            print(f"준비됨. DFC를 껐다가 다시 켜세요 / ready, restart DFC: {volatility.fetch()}")
    elif a.cmd == "lab":
        from . import labfactory
        if a.action == "list":
            for r in labfactory.list_recipes():
                print(r["id"], r["seed"], r["title"]["ko"])
        else:
            p, m = labfactory.build(labfactory.load_recipe(a.id))
            print(p, m["image_sha256"])
    elif a.cmd == "academy":
        from . import academy, observe
        if a.action == "build":
            print(observe.build())
        wrong = observe.check() + academy.problems()
        print("\n".join(wrong) or "수업의 값과 표본이 같다 / the lessons show what the samples hold")
        sys.exit(bool(wrong))
    elif a.cmd == "accuracy":
        from .accuracy import run
        print(json.dumps(run(), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
