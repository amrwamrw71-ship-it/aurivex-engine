"""What the MT5 broker really offers, and what is open right now.

The bridge EA lists every symbol of the logged-in broker (CATALOG command): its group, whether it is fully
tradable, whether its trading session is open now, how old its last tick is and its spread. This module
pages through that list and writes state/broker.json (public: symbol names only, never account data), and
tells the engine which of Aurivex's markets the broker has and which are open now.

    python -m aurivex.brokerscan <bridge_folder> <out.json> [who]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from .config import INSTRUMENTS

FRESH_TICK = 15 * 60
MAX_AGE = 20 * 60             # the engine refreshes the scan every ~10 minutes; older is not trusted          # a symbol whose last price is older than this is treated as closed


def catalog(bridge) -> list[dict]:
    out, off, total = [], 0, None
    while total is None or off < total:
        r = bridge.call("CATALOG", off)
        if r.get("ok") != "1":
            break
        total = int(r.get("total") or 0)
        items = [x for x in (r.get("items") or "").split(",") if x]
        if not items:
            break
        for it in items:
            p = it.split("|")
            if len(p) < 6:
                continue
            out.append({"symbol": p[0], "group": p[1], "tradable": p[2] == "1", "session": p[3] == "1",
                        "tick_age": int(p[4]) if p[4].lstrip("-").isdigit() else 10 ** 9,
                        "spread": int(p[5]) if p[5].isdigit() else None})
        off += len(items)
    for s in out:   # ticks only arrive for symbols in Market Watch, so the trading session decides "open"
        s["open"] = s["tradable"] and s["session"]
    return out


ALIAS = {"US500": ["US500", "SP500", "SPX500"], "NAS100": ["NASDAQ-100", "USTEC", "US100", "NDX100"],
         "US30": ["DJ30", "WS30", "US30"], "GER40": ["DE40", "DE30", "GER30", "DAX40"], "WTI": ["XTIUSD", "USOIL"]}


def broker_name(symbol: str, names: set[str], open_names: set[str] | None = None) -> str | None:
    """Aurivex symbol -> the broker's name for it: exact, alias, crypto base (XRPUSD -> XRP) or a short suffix
    (XAUUSD.m). A name that is open now wins over one that is closed (Headway has both SOL and SOLUSD)."""
    cands = ALIAS.get(symbol, [symbol])
    if symbol.endswith("USD") and len(symbol) > 6:
        cands = cands + [symbol[:-3]]
    elif symbol.endswith("USD") and symbol[:3] not in ("EUR", "GBP", "AUD", "NZD", "USD", "XAU", "XAG"):
        cands = cands + [symbol[:-3]]
    found = [c for c in cands if c in names]
    for n in sorted(names):
        for c in cands:
            if n not in found and n.upper().startswith(c.upper()) and 0 < len(n) - len(c) <= 2 and not n[len(c)].isalpha():
                found.append(n)
    if not found:
        return None
    if open_names:
        for f in found:
            if f in open_names:
                return f
    return found[0]


def summarize(items: list[dict]) -> dict:
    names = {s["symbol"] for s in items}
    opened = {s["symbol"] for s in items if s["open"]}
    by = {s["symbol"]: s for s in items}
    ours = {}
    for inst in INSTRUMENTS:
        b = broker_name(inst.symbol, names, opened)
        ours[inst.symbol] = {"broker": b, "open": bool(b and by[b]["open"])}
    groups: dict[str, list[int]] = {}
    for s in items:
        g = groups.setdefault(s["group"] or "other", [0, 0])
        g[0] += 1
        g[1] += int(s["open"])
    return {"updated": int(time.time()), "total": len(items), "open_now": sum(s["open"] for s in items),
            "groups": {k: {"symbols": v[0], "open": v[1]} for k, v in sorted(groups.items())},
            "ours": ours, "open_symbols": sorted(s["symbol"] for s in items if s["open"])}


def offered_open(state_dir: str = "state", who: str | None = None) -> dict | None:
    """{aurivex_symbol: {'broker': name|None, 'open': bool}} from the last scan, or None if never scanned.
    who = one account's public tag (mt5file.who): its own scan state/broker-<who>.json; state/broker.json is the
    main account's scan and is used for another account only when it says it belongs to it (or is an old scan)."""
    d = None
    names = [f"broker-{who}.json", "broker.json"] if who else ["broker.json"]
    for name in names:
        try:
            d = json.loads((Path(state_dir) / name).read_text(encoding="utf-8"))
        except Exception:
            d = None
            continue
        if who and name == "broker.json" and d.get("who") not in (None, who):
            d = None          # the main account's broker, not this one: no map (the live SPEC check decides)
        break
    if not d:
        return None
    if time.time() - float(d.get("updated") or 0) > MAX_AGE:
        # too old to say what is open now (sessions change at the weekly open): keep the broker's names, and let
        # the live price check decide whether the market is open
        return {k: {"broker": v.get("broker"), "open": bool(v.get("broker"))} for k, v in d["ours"].items()}
    return d["ours"]


if __name__ == "__main__":
    from .mt5file import FileBridge
    b = FileBridge(sys.argv[1])
    for _ in range(30):                       # right after login the terminal is not synced yet
        st = b.status() or {}
        if (st.get("account") or {}).get("connected") == "1":
            break
        time.sleep(3)
    time.sleep(5)
    items = catalog(b)
    if not items:
        print("broker catalog: no answer from the bridge")
        sys.exit(1)
    s = summarize(items)
    if len(sys.argv) > 3 and not sys.argv[3].startswith("--"):
        s["who"] = sys.argv[3]
    Path(sys.argv[2]).write_text(json.dumps(s, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"broker catalog: {s['total']} symbols, {s['open_now']} open now")
    for g, v in s["groups"].items():
        print(f"  {g:24s} {v['symbols']:4d} symbols, {v['open']:4d} open")
    print("  ours open now:", ", ".join(k for k, v in s["ours"].items() if v["open"]) or "none")
    print("  ours missing at broker:", ", ".join(k for k, v in s["ours"].items() if not v["broker"]) or "none")
    if "--names" in sys.argv:
        for g in ("Crypto", "Indexes", "Metals", "Energies", "Synthetics"):
            print(f"  {g}: " + ", ".join(sorted(x["symbol"] + ("*" if x["open"] else "") for x in items if x["group"] == g)))
