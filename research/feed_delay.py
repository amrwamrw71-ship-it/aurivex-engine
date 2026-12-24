"""When the free futures candles stall: which other request or ticker still has fresh ones? Read only."""
import time

import httpx

hms = lambda t: time.strftime("%d %H:%M:%S", time.gmtime(t))
c = httpx.Client(timeout=20, headers={"User-Agent": "Mozilla/5.0"})
now = int(time.time())
CASES = [("range 1d", {"range": "1d"}), ("prepost", {"range": "1d", "includePrePost": "true"}), ("period", {"period1": now - 3 * 86400, "period2": now}),
         ("period+1d prepost", {"period1": now - 86400, "period2": now + 86400, "includePrePost": "true"})]
for sym in ("NQ=F", "GC=F", "MNQ=F", "MGC=F", "NQH27.CME", "GCG27.CMX", "ES=F", "CL=F", "EURUSD=X", "^GDAXI"):
    for name, q in CASES:
        try:
            r = c.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}", params={"interval": "5m", **q})
            x = r.json()["chart"]["result"][0]
            print(hms(time.time()), sym, name, "|", " ".join(hms(t) for t in x["timestamp"][-3:]), "| meta", hms(x["meta"]["regularMarketTime"]), "| period", {k: hms(v["start"]) + ">" + hms(v["end"]) for k, v in x["meta"]["currentTradingPeriod"].items()} if name == "range 1d" else "", flush=True)
        except Exception as e:
            print("fail", sym, name, type(e).__name__, r.status_code, flush=True)
