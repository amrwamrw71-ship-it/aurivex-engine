"""How late are the 24h futures candles the robot can read? Prints now minus the last 1m/5m/1h candle, three times."""
import sys, time
import pandas as pd
sys.path.insert(0, ".")
from aurivex.data.providers import YahooProvider
for _ in range(3):
    for s in ("NQ=F", "GC=F", "^NDX", "ES=F"):
        for tf in ("1m", "5m", "1h"):
            try:
                d = YahooProvider().fetch_symbol(s, tf)
                print(s, tf, len(d), "last", d.index[-1], "age min", round((time.time() - d.index[-1].timestamp()) / 60, 1), "range", float(d.high.iloc[-1] - d.low.iloc[-1]), "vol", float(d.volume.iloc[-1]), flush=True)
            except Exception as e:
                print(s, tf, type(e).__name__, e)
    time.sleep(100)
