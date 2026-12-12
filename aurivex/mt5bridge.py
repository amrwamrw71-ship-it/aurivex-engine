"""MT5 bridge on a free GitHub Windows runner: the official MetaTrader 5 terminal + the official MetaTrader5 Python
package (both free). Logs in to every 'mt5' account with the owner's own login/password/server and reports ONLY a
short status (never a secret, never a balance in public logs). Probe mode: python -m aurivex.mt5bridge probe <state dir>"""
from __future__ import annotations

import json
import os
import sys
import time


def _accounts(db_path: str) -> list[dict]:
    os.environ["AURIVEX_DB"] = db_path
    from aurivex import accounts, db
    db.init()
    accounts.init()
    out = []
    for r in db.q("SELECT id, broker, secret FROM broker_accounts WHERE broker IN ('mt5_cloud','mt5')"):
        s = accounts._open(r["secret"])
        if s.get("login") and s.get("password") and s.get("server"):
            out.append({"id": r["id"], **s})
    return out


def probe(db_path: str, terminal: str) -> int:
    import MetaTrader5 as mt5
    accs = _accounts(db_path)
    print(f"accounts to try: {len(accs)}", flush=True)
    for a in accs:
        ok = mt5.initialize(path=terminal, portable=True, timeout=180000)
        if ok:   # attach to the running terminal first, then log in (a fresh terminal needs this order)
            ok = mt5.login(int(a["login"]), password=a["password"], server=a["server"], timeout=120000)
        if not ok:
            code, msg = mt5.last_error()
            print(f"account {a['id']}: LOGIN FAILED code={code} {msg}", flush=True)
            mt5.shutdown()
            continue
        info = mt5.account_info()
        sym = mt5.symbol_info("XAUUSD") or mt5.symbol_info("XAUUSD.") or mt5.symbol_info("GOLD")
        print(f"account {a['id']}: CONNECTED trade_allowed={bool(info and info.trade_allowed)} "
              f"currency={info.currency if info else '?'} gold_symbol={'yes' if sym else 'no'}", flush=True)
        mt5.shutdown()
    return 0


def write_ini(db_path: str, out: str) -> int:
    """Startup file so the terminal logs in by itself (written on the runner's disk only, never printed)."""
    accs = _accounts(db_path)
    if not accs:
        return 1
    a = accs[0]
    with open(out, "w", encoding="utf-16") as fh:
        fh.write("[Common]\n" f"Login={a['login']}\n" f"Password={a['password']}\n" f"Server={a['server']}\n"
                 "KeepPrivate=1\nNewsEnable=0\nCertInstall=1\n[Experts]\nAllowLiveTrading=1\nAllowDllImport=0\nEnabled=1\nAccount=0\nProfile=0\n"
                 "[StartUp]\nExpert=AurivexBridge\nSymbol=EURUSD\nPeriod=H1\n")
    return 0


def attach(terminal: str) -> int:
    """Attach to the already logged-in terminal (no credentials through the Python bridge)."""
    import MetaTrader5 as mt5
    for attempt in range(3):
        if mt5.initialize(path=terminal, timeout=180000):
            info = mt5.account_info()
            print(f"CONNECTED (try {attempt + 1}) trade_allowed={bool(info and info.trade_allowed)} currency={info.currency if info else '?'}", flush=True)
            mt5.shutdown()
            return 0
        print(f"attach try {attempt + 1}: {mt5.last_error()}", flush=True)
        time.sleep(20)
    return 1


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "ini":
        sys.exit(write_ini(sys.argv[2], sys.argv[3]))
    if len(sys.argv) >= 3 and sys.argv[1] == "attach":
        sys.exit(attach(sys.argv[2]))
    if len(sys.argv) >= 4 and sys.argv[1] == "probe":
        sys.exit(probe(sys.argv[2], sys.argv[3]))
    print("usage: python -m aurivex.mt5bridge probe <db> <terminal64.exe>")
