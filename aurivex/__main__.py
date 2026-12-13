"""Command line:
  python -m aurivex serve [--host 127.0.0.1] [--port 8800]
  python -m aurivex create-user <username> [--display NAME]
  python -m aurivex set-password <username>
  python -m aurivex validate [--symbols A,B]   (run the walk-forward validation now)
  python -m aurivex watch <gold|forex|crypto|meme|indices|all> [--json] [--top N]
  python -m aurivex report [--json]
"""
from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys


def _load_env():
    from .config import ROOT
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def main(argv=None):
    _load_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="aurivex")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8800)
    c = sub.add_parser("create-user")
    c.add_argument("username")
    c.add_argument("--display")
    sp = sub.add_parser("set-password")
    sp.add_argument("username")
    v = sub.add_parser("validate")
    v.add_argument("--symbols", help="comma-separated, default all")
    w = sub.add_parser("watch")
    w.add_argument("group", nargs="?", default="gold")
    w.add_argument("--json", action="store_true")
    w.add_argument("--top", type=int, default=10)
    cs = sub.add_parser("cloud-scan")
    cs.add_argument("dir", nargs="?", default="cloud")
    sub.add_parser("cloud-release")
    cv = sub.add_parser("cloud-validate")
    cv.add_argument("state", nargs="?", default="state")
    cv.add_argument("--symbols", default="")
    cv.add_argument("--tfs", default="")
    r = sub.add_parser("report")
    r.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    if a.cmd in ("watch", "report"):
        logging.getLogger().setLevel(logging.WARNING)
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass

    from . import auth, db
    db.init()
    if a.cmd == "serve":
        import uvicorn
        os.environ["AURIVEX_PORT"] = str(a.port)
        uvicorn.run("aurivex.api:app", host=a.host, port=a.port, log_level="info")
    elif a.cmd in ("create-user", "set-password"):
        pw = getpass.getpass("كلمة المرور (8 أحرف على الأقل): ")
        if pw != getpass.getpass("أعد كتابة كلمة المرور: "):
            sys.exit("كلمتا المرور غير متطابقتين")
        if a.cmd == "create-user":
            auth.create_user(a.username, pw, a.display)
            print(f"تم إنشاء المستخدم {a.username}")
        else:
            auth.set_password(a.username, pw)
            print("تم تغيير كلمة المرور")
    elif a.cmd == "validate":
        from . import clock, engine
        clock.sync()
        engine.run_validation(symbols=a.symbols.split(",") if a.symbols else None)
        print(engine.state["validation"])
    elif a.cmd == "watch":
        import json as _json
        from . import clock, config, watch
        if a.group not in config.WATCH_GROUPS:
            sys.exit("المجموعات المتاحة: " + ", ".join(config.WATCH_GROUPS))
        clock.sync()
        res = watch.watch(a.group, fresh=True)
        if a.json:
            from .api import clean
            print(_json.dumps(clean(res), ensure_ascii=False, indent=1, default=str))
        else:
            print(watch.format_watch(res, a.top))
    elif a.cmd == "cloud-scan":
        from . import cloud
        sys.exit(cloud.run(a.dir))
    elif a.cmd == "cloud-validate":
        from . import cloud
        cloud.validate(a.state, [x for x in a.symbols.split(",") if x] or None, [x for x in a.tfs.split(",") if x] or None)
    elif a.cmd == "cloud-release":
        from . import cloudsync
        cloudsync.stop_and_release()
    elif a.cmd == "report":
        import json as _json
        from . import ledger, watch
        if a.json:
            print(_json.dumps({"track_record": watch.track_record(), "ledger": ledger.verify(),
                               "active": watch.signal_rows("WHERE status='ACTIVE'")}, ensure_ascii=False, default=str))
        else:
            print(watch.report_text())


if __name__ == "__main__":
    main()
