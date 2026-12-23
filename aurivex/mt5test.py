"""One small REAL test trade through the bridge EA, asked for by the owner himself to see the robot work end to end.
Smallest lot, stop loss and take profit on the order, risk capped at 0.5% of the balance (refuses if it can't fit),
closes itself after N minutes. Prints only percentages, R and public prices: no balance, no account number.
Usage: python -m aurivex.mt5test <bridge dir> <symbol text e.g. BTCUSD> <minutes> [BUY|SELL]"""
from __future__ import annotations

import sys
import time

from . import config
from .mt5file import FileBridge, _f

MAX_RISK_PCT = 0.5


def run(folder: str, want: str, minutes: int, side: str = "BUY") -> int:
    if not config.live_trading():
        print("STOP: live trading is locked (AURIVEX_LIVE_TRADING is not 1)"); return 1
    b = FileBridge(folder, timeout=40)
    st = b.status()
    acc = (st or {}).get("account", {})
    bal = _f(acc.get("balance"))
    if not st or acc.get("connected") != "1" or bal <= 0:
        print("STOP: MT5 not connected"); return 1
    if acc.get("trade_allowed") != "1":
        print("STOP: algo trading not allowed in the terminal"); return 1
    names = (b.call("SYMBOLS", want).get("names") or "").split(",")
    sym = next((n for n in names if n == want), names[0] if names and names[0] else "")
    if not sym:
        print(f"STOP: no symbol like {want}"); return 1
    print(f"symbol: {sym} (from {','.join(names[:6])})", flush=True)
    s = {}
    for _ in range(24):     # a symbol just added to Market Watch has no price until its first tick arrives
        s = b.call("SPEC", sym)
        if s.get("ok") == "1" and _f(s.get("bid")) > 0 and b.status().get("account", {}).get("connected") == "1":
            break
        time.sleep(5)
    if s.get("ok") != "1":
        print(f"STOP: spec failed {s}"); return 1
    bid, ask = _f(s.get("bid")), _f(s.get("ask"))
    ts, tv, vmin = _f(s.get("tick_size")), _f(s.get("tick_value")), _f(s.get("vmin"), 0.01)
    digits = int(_f(s.get("digits"), 2))
    point = 10 ** -digits
    if bid <= 0 or ask <= 0 or ts <= 0 or tv <= 0:
        print("STOP: no live price (market closed?)"); return 1
    per_unit = vmin * tv / ts                        # account money per 1.0 price move at the smallest lot
    spread = ask - bid
    sl_dist = bal * MAX_RISK_PCT / 100 / per_unit    # the widest stop that keeps risk at 0.5%
    floor = max(3 * spread, (int(_f(s.get("stops_level"))) + 5) * point)
    if sl_dist < floor:
        print(f"STOP: even the smallest lot would risk {floor * per_unit / bal * 100:.2f}% here (cap {MAX_RISK_PCT}%). No trade.")
        return 1
    sl_dist = max(floor, min(sl_dist, 0.006 * ask))  # no wider than 0.6% of price: it is a short test
    buy = side.upper() == "BUY"
    entry = ask if buy else bid
    sl = round(entry - sl_dist if buy else entry + sl_dist, digits)
    tp = round(entry + 2 * sl_dist if buy else entry - 2 * sl_dist, digits)
    risk_pct = sl_dist * per_unit / bal * 100
    print(f"PLAN: {('BUY' if buy else 'SELL')} {sym} lot {vmin:g} | entry~{entry:.{digits}f} SL {sl:.{digits}f} TP {tp:.{digits}f} "
          f"| max risk {risk_pct:.2f}% of balance, target +{2 * risk_pct:.2f}%", flush=True)
    r = b.call("BUY" if buy else "SELL", sym, f"{vmin:g}", f"{sl:.{digits}f}", f"{tp:.{digits}f}", "aurivex-test")
    if r.get("ok") != "1":
        print(f"REFUSED by broker: retcode={r.get('retcode')} {r.get('_err', '')}"); return 1
    ticket = r.get("ticket")
    time.sleep(2)
    pos = next((p for p in b.status().get("positions", []) if p.get("comment") == "aurivex-test"), None)
    if pos:
        ticket = pos.get("pos")
    print(f"OPENED ✅ at {_f(r.get('price')) or _f((pos or {}).get('open')):.{digits}f} (retcode {r.get('retcode')})", flush=True)
    for m in range(minutes):
        time.sleep(60)
        pos = next((p for p in b.status().get("positions", []) if p.get("pos") == ticket), None)
        if not pos:
            print(f"minute {m + 1}: closed by its stop/target at the broker"); break
        moved = (_f(pos.get("price")) - _f(pos.get("open"))) * (1 if buy else -1) / sl_dist
        print(f"minute {m + 1}: price {_f(pos.get('price')):.{digits}f}  ({moved:+.2f}R)", flush=True)
    else:
        c = b.call("CLOSE", ticket)
        print(f"CLOSED by Aurivex {'✅' if c.get('ok') == '1' else '⚠️ retcode ' + str(c.get('retcode'))} at {_f(c.get('price')):.{digits}f}", flush=True)
    time.sleep(3)
    d = b.call("DEAL", ticket)
    if d.get("ok") == "1":
        print(f"RESULT: {_f(d.get('profit')) / bal * 100:+.3f}% of balance (exit {_f(d.get('price')):.{digits}f})")
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else "BUY"))
