"""How late are the free 5m candles, and does the asked range change it? Prints the last rows and cache headers. Read only."""
import time

import httpx

UA = {"User-Agent": "Mozilla/5.0"}
hms = lambda t: time.strftime("%H:%M:%S", time.gmtime(t))
c = httpx.Client(timeout=25, headers=UA)
for k in range(4):
    for sym in ("NQ=F", "GC=F"):
        for host in ("query1", "query2"):
            for iv, rng in (("5m", "1d"), ("5m", "5d"), ("5m", "59d"), ("1m", "1d"), ("60m", "200d")):
                try:
                    r = c.get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}", params={"interval": iv, "range": rng, "includePrePost": "false"})
                    x = r.json()["chart"]["result"][0]
                    cl = x["indicators"]["quote"][0]["close"]
                    tail = " ".join(hms(t) + ("" if v is not None else "(null)") for t, v in list(zip(x["timestamp"], cl))[-4:])
                    print(hms(time.time()), sym, host, iv, rng, "|", tail, "| meta", hms(x["meta"]["regularMarketTime"]), "| age", r.headers.get("age"), r.headers.get("cache-control"), flush=True)
                except Exception as e:
                    print(sym, host, iv, rng, type(e).__name__, r.status_code if "r" in dir() else "", flush=True)
    time.sleep(45)
