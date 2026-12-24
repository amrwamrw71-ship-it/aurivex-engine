import time, pandas as pd
from aurivex.data.providers import YahooProvider
from aurivex.data import market
y = YahooProvider(); t = lambda s: time.strftime("%m-%d %H:%M:%S", time.gmtime(s))
print("now", t(time.time()))
for s in ("^NDX", "EURUSD=X", "GBPAUD=X", "GC=F", "CL=F", "NVDA", "SPY"):
    for tf in ("5m", "15m", "1h", "4h", "1d"):
        try:
            df = y.fetch_symbol(s, tf); iv, rng = y.TF[tf]; r = y._raw[(s, iv)][1]["chart"]["result"][0]
            print(f"{s:9s}{tf:4s} raw {[t(x)[6 if tf!='1d' else 0:] for x in r['timestamp'][-3:]]} traded {t(r['meta']['regularMarketTime'])} -> last closed {df.index[-1]:%m-%d %H:%M} next {df.attrs['next_since'] and t(df.attrs['next_since'])} late {market.lateness(df, tf, df.index[-1])/60:.0f} min (max {market.LATE[tf]//60})")
        except Exception as e:
            print(s, tf, type(e).__name__, e)
