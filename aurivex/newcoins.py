"""New & meme coin monitor (مراقب العملات الجديدة).

Every few hours: scan all Binance spot USDT markets, pick the busiest coins Aurivex does not follow yet
(plus CoinGecko's trending and meme lists), and grade each one 0-100 on things that can be measured:
  trading volume, time since listing, bid/ask spread, market-cap rank, stability (drop from the
  30-day high), wildness (daily volatility), and a pump check.
Verdict: موثوقة (70+), تحت المراقبة (45-69), خطرة (<45), with plain Arabic reasons.
Trusted coins are added to the system automatically (up to MAX_DYNAMIC): the lab tests them like any
market, and they get signals ONLY if a strategy passes the lab on them. Removing one is one click.
Free public data only (Binance public market data, CoinGecko free API). Never raises.
"""
from __future__ import annotations

import logging
import math
import threading

import httpx
import numpy as np

from . import clock, db, notify
from .config import INSTRUMENT_MAP, Instrument, add_instrument, remove_instrument

log = logging.getLogger("aurivex.newcoins")
BIN = "https://data-api.binance.vision/api/v3"
CG = "https://api.coingecko.com/api/v3"
UA = {"User-Agent": "Mozilla/5.0 AurivexPrivate/1.0"}
KEY_DYNAMIC = "dynamic_coins"
KEY_SCAN = "newcoins_scan"
MAX_DYNAMIC = 8
MIN_QUOTE_VOL = 10_000_000          # USD traded in 24h to be considered at all
SKIP_BASES = {"USDC", "FDUSD", "TUSD", "USDP", "DAI", "EUR", "BUSD", "AEUR", "USDE", "PAXG", "WBTC", "WBETH", "BFUSD", "XUSD",
              "USD1", "RLUSD", "U", "XAUT", "USDS", "PYUSD", "EURI", "USDT", "BNSOL", "STETH"}
_state = {"running": False}


def _get(client: httpx.Client, url: str, **params):
    r = client.get(url, params=params or None)
    r.raise_for_status()
    return r.json()


def _coingecko_sets(client: httpx.Client) -> tuple[set[str], set[str], dict[str, int]]:
    """(meme symbols, trending symbols, market-cap rank by symbol). Best effort."""
    memes, trending, ranks = set(), set(), {}
    try:
        for c in _get(client, f"{CG}/coins/markets", vs_currency="usd", category="meme-token", per_page=250, page=1):
            memes.add(c["symbol"].upper())
            if c.get("market_cap_rank"):
                ranks[c["symbol"].upper()] = c["market_cap_rank"]
    except Exception as e:
        log.info("coingecko memes unavailable: %s", type(e).__name__)
    try:
        for c in _get(client, f"{CG}/coins/markets", vs_currency="usd", order="market_cap_desc", per_page=250, page=1):
            ranks.setdefault(c["symbol"].upper(), c.get("market_cap_rank") or 9999)
    except Exception:
        pass
    try:
        for it in _get(client, f"{CG}/search/trending").get("coins", []):
            trending.add(it["item"]["symbol"].upper())
    except Exception:
        pass
    return memes, trending, ranks


def grade(c: dict) -> dict:
    """Pure scoring (unit-tested). c: vol, age_days, spread_pct, rank, dd30, vol_daily, chg30."""
    score, good, bad = 0, [], []
    v = c["vol"]
    pts = 30 if v >= 500e6 else 25 if v >= 100e6 else 18 if v >= 40e6 else 10 if v >= MIN_QUOTE_VOL else 0
    score += pts
    (good if pts >= 18 else bad).append(f"حجم التداول اليومي ${v / 1e6:,.0f} مليون" + ("" if pts >= 18 else " (سيولة محدودة)"))
    a = c["age_days"]
    pts = 25 if a >= 180 else 20 if a >= 90 else 12 if a >= 30 else 5 if a >= 14 else 0
    score += pts
    (good if a >= 90 else bad).append(f"مُدرجة منذ {a} يوماً" + ("" if a >= 90 else " (حديثة، تاريخها قصير)"))
    sp = c["spread_pct"]
    pts = 15 if sp <= 0.05 else 10 if sp <= 0.1 else 5 if sp <= 0.25 else 0
    score += pts
    (good if pts >= 10 else bad).append(f"فرق الشراء والبيع {sp:.3f}%" + ("" if pts >= 10 else " (تكلفة دخول عالية)"))
    rk = c.get("rank")
    pts = 15 if rk and rk <= 100 else 10 if rk and rk <= 300 else 5 if rk and rk <= 1000 else 0
    score += pts
    if rk:
        (good if rk <= 300 else bad).append(f"ترتيبها بالقيمة السوقية #{rk}")
    else:
        bad.append("غير موجودة في أكبر العملات بالقيمة السوقية")
    dd = c["dd30"]
    pts = 15 if dd < 0.35 else 8 if dd < 0.6 else 0
    score += pts
    (good if pts >= 8 else bad).append(f"نزلت {dd:.0%} من أعلى سعر في 30 يوماً" + ("" if pts >= 8 else " (انهيار كبير)"))
    vd = c["vol_daily"]
    if vd > 0.15:
        score -= 10
        bad.append(f"تقلب يومي عنيف ({vd:.0%})")
    if c["chg30"] > 3.0:
        score -= 10
        bad.append(f"صعدت {c['chg30']:.0%} في 30 يوماً: احتمال ضخ وتصريف")
    score = int(max(0, min(100, score)))
    verdict = "trusted" if score >= 70 else "watch" if score >= 45 else "risky"
    if verdict == "trusted" and not rk:
        verdict = "watch"   # unknown to CoinGecko's top lists: watch it before trusting it
        bad.append("لم تثبت بعد في قوائم العملات الكبرى، فتبقى تحت المراقبة")
    return {"score": score, "verdict": verdict, "verdict_ar": {"trusted": "موثوقة", "watch": "تحت المراقبة", "risky": "خطرة"}[verdict],
            "good": good, "bad": bad}


def _inst_from(d: dict) -> Instrument:
    return Instrument(d["symbol"], d["name_ar"], d["name_en"], d["cls"], "binance", d["psym"], d["pip"], d["spread"], 1, True)


def load_dynamic() -> int:
    """At startup: bring back the coins added earlier."""
    n = 0
    for d in db.kv_get(KEY_DYNAMIC, []) or []:
        n += add_instrument(_inst_from(d))
    return n


def remove(symbol: str) -> bool:
    lst = [d for d in (db.kv_get(KEY_DYNAMIC, []) or []) if d["symbol"] != symbol]
    db.kv_set(KEY_DYNAMIC, lst)
    return remove_instrument(symbol)


def add(row: dict) -> bool:
    lst = db.kv_get(KEY_DYNAMIC, []) or []
    if any(d["symbol"] == row["symbol"] for d in lst) or row["symbol"] in INSTRUMENT_MAP:
        return False
    d = {k: row[k] for k in ("symbol", "name_ar", "name_en", "cls", "psym", "pip", "spread")}
    lst.append(d)
    db.kv_set(KEY_DYNAMIC, lst)
    return add_instrument(_inst_from(d))


def scan(auto_add: bool = True) -> dict:
    if _state["running"]:
        return db.kv_get(KEY_SCAN, {}) or {}
    _state["running"] = True
    try:
        with httpx.Client(timeout=25, headers=UA) as client:
            tickers = _get(client, f"{BIN}/ticker/24hr")
            info = _get(client, f"{BIN}/exchangeInfo", permissions="SPOT")
            tick_size, status = {}, {}
            for s in info.get("symbols", []):
                status[s["symbol"]] = s.get("status")
                for f in s.get("filters", []):
                    if f.get("filterType") == "PRICE_FILTER":
                        tick_size[s["symbol"]] = float(f["tickSize"])
            dyn_psyms = {d["psym"] for d in (db.kv_get(KEY_DYNAMIC, []) or [])}
            # coins we added ourselves are graded again every time: one that stops being trustworthy leaves
            followed = {i.provider_symbol for i in INSTRUMENT_MAP.values() if i.provider == "binance"} - dyn_psyms
            memes, trending, ranks = _coingecko_sets(client)
            cands = []
            for t in tickers:
                sym = t["symbol"]
                if not sym.endswith("USDT") or status.get(sym) != "TRADING" or sym in followed:
                    continue
                base = sym[:-4]
                if base in SKIP_BASES or base.endswith(("UP", "DOWN", "BULL", "BEAR")):
                    continue
                qv = float(t["quoteVolume"])
                if qv < MIN_QUOTE_VOL and base not in trending and sym not in dyn_psyms:
                    continue
                cands.append((qv + (5e8 if base in trending else 0) + (2e8 if base in memes else 0) + (1e12 if sym in dyn_psyms else 0), base, sym, t))
            cands.sort(reverse=True)
            rows = []
            for _, base, sym, t in cands[:24]:
                try:
                    kl = _get(client, f"{BIN}/klines", symbol=sym, interval="1d", limit=400)
                    closes = np.array([float(k[4]) for k in kl])
                    highs = np.array([float(k[2]) for k in kl])
                    book = _get(client, f"{BIN}/ticker/bookTicker", symbol=sym)
                    bid, ask = float(book["bidPrice"]), float(book["askPrice"])
                    mid = (bid + ask) / 2 or float(t["lastPrice"])
                    rets = np.diff(np.log(closes[-31:])) if len(closes) > 31 else np.diff(np.log(closes))
                    c = {"vol": float(t["quoteVolume"]), "age_days": len(kl) if len(kl) < 400 else 400,
                         "spread_pct": (ask - bid) / mid * 100 if mid else 1.0, "rank": ranks.get(base),
                         "dd30": float(1 - closes[-1] / highs[-30:].max()) if len(highs) >= 2 else 0.0,
                         "vol_daily": float(np.std(rets)) if len(rets) > 2 else 0.0,
                         "chg30": float(closes[-1] / closes[-31] - 1) if len(closes) > 31 else 0.0}
                    if c["vol_daily"] < 0.012:
                        if sym in dyn_psyms:
                            rows.append({"symbol": f"{base}USD", "base": base, "psym": sym, "verdict": "risky", "score": 0, "stable": True})
                        continue  # a stablecoin or a tokenized stock/gold: not a crypto market for signals
                    g = grade(c)
                    tick = tick_size.get(sym, 1e-8)
                    pip = 10 ** math.floor(math.log10(tick)) if tick > 0 else 1e-8
                    rows.append({"symbol": f"{base}USD", "base": base, "psym": sym, "name_ar": base, "name_en": base,
                                 "cls": "meme" if base in memes else "crypto", "price": float(t["lastPrice"]),
                                 "chg24": float(t["priceChangePercent"]), "trending": base in trending,
                                 "pip": pip, "spread": max(2 * tick, (ask - bid) * 1.5), **c, **g})
                except Exception as e:
                    log.info("coin %s skipped: %s", sym, type(e).__name__)
            rows.sort(key=lambda r: -r["score"])
            dropped = []
            for r in rows:
                if r["psym"] in dyn_psyms and r["verdict"] != "trusted":
                    busy = db.q1("SELECT COUNT(*) AS n FROM signals WHERE symbol=? AND status='ACTIVE'", (r["symbol"],))
                    if not busy or not busy["n"]:
                        remove(r["symbol"])
                        dropped.append(r["symbol"])
            rows = [r for r in rows if not r.get("stable")]
            added = []
            if auto_add:
                current = len(db.kv_get(KEY_DYNAMIC, []) or [])
                for r in rows:
                    if r["verdict"] == "trusted" and current < MAX_DYNAMIC and add(r):
                        added.append(r["symbol"])
                        current += 1
            for r in rows:
                r["added"] = r["symbol"] in INSTRUMENT_MAP
            res = {"ts": clock.now(), "rows": rows, "added_now": added, "dropped_now": dropped}
            db.kv_set(KEY_SCAN, res)
            if dropped:
                notify.push("system", "🪙 عملات خرجت من المراقبة",
                            "لم تعد تجتاز فحص الموثوقية: " + "، ".join(a.replace("USD", "") for a in dropped) + ".", telegram=False)
            if added:
                notify.push("system", "🪙 عملات جديدة دخلت المراقبة",
                            "اجتازت فحص الموثوقية: " + "، ".join(a.replace("USD", "") for a in added) +
                            ".\nسيختبرها المختبر الآن، ولن تصدر لها إشارات إلا إذا نجحت استراتيجية عليها.", telegram=True)
            return res
    except Exception as e:
        log.warning("coin monitor failed: %s", e)
        return {"ts": clock.now(), "rows": [], "error": type(e).__name__}
    finally:
        _state["running"] = False


def last() -> dict:
    return db.kv_get(KEY_SCAN, {}) or {}


def _loop(stop: threading.Event) -> None:
    stop.wait(60)
    while not stop.is_set():
        scan()
        stop.wait(6 * 3600)


def start(stop: threading.Event) -> None:
    threading.Thread(target=_loop, args=(stop,), name="aurivex-newcoins", daemon=True).start()
