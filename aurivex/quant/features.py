"""One call to build the full feature frame used everywhere (strategies, agents, UI)."""
from __future__ import annotations

import pandas as pd

from .indicators import enrich
from .regime import regime_series, trend_series
from .structure import structure

TF_SECONDS = {"1m": 60, "30m": 1800, "1w": 604800, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}


def htf_columns(htf: pd.DataFrame, htf_tf: str, index: pd.DatetimeIndex) -> pd.DataFrame:
    """Higher-timeframe context aligned to lower-timeframe bars WITHOUT look-ahead:
    an HTF bar's values become visible only once that HTF bar has closed."""
    h = enrich(htf)
    ctx = pd.DataFrame(index=h.index)
    ctx["htf_trend"] = trend_series(h)
    ctx["htf_rsi"] = h["rsi"]
    ctx["htf_adx"] = h["adx"]
    ctx.index = ctx.index + pd.Timedelta(seconds=TF_SECONDS[htf_tf])  # available at close
    out = ctx.reindex(ctx.index.union(index)).ffill().reindex(index)
    out["htf_trend"] = out["htf_trend"].fillna(0).astype(int)
    return out


def build(df: pd.DataFrame, htf: pd.DataFrame | None = None, htf_tf: str | None = None) -> pd.DataFrame:
    f = enrich(df)
    st = structure(df)
    for col in ("last_sh", "last_sl", "trend_struct", "bos"):
        f[col] = st[col]
    f["regime"] = regime_series(f)
    if htf is not None and htf_tf and len(htf) > 210:
        ctx = htf_columns(htf, htf_tf, f.index)
        for col in ctx.columns:
            f[col] = ctx[col]
    else:
        f["htf_trend"] = 0
        f["htf_rsi"] = 50.0
        f["htf_adx"] = 0.0
    return f
