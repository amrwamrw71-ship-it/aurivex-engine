"""Static configuration: instruments, timeframes, paths and validation thresholds."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("AURIVEX_DATA_DIR", ROOT / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = Path(os.environ.get("AURIVEX_DB", DATA_DIR / "aurivex.db"))
# A preview/test copy (AURIVEX_PREVIEW=1) never talks to the outside: no Telegram, WhatsApp, GitHub or tunnel.
PREVIEW = os.environ.get("AURIVEX_PREVIEW") == "1"
WEB_DIR = ROOT / "web"
LIVE_LOCK_MSG = "🔒 التداول الحقيقي مقفل. لا يُفتح إلا بموافقة صريحة منك."


def live_trading() -> bool:
    """Master switch for NEW real-money orders. Off unless AURIVEX_LIVE_TRADING=1 is set where the engine runs, or the
    engine's state folder holds live-trading.txt with exactly "1" (read every round, so opening or locking takes effect
    within minutes instead of at the next 5-hour run). The owner approved opening it on 2026-12-23. It overrides every per-person and
    per-account switch. Managing, following and closing positions that are already open keeps working."""
    if os.environ.get("AURIVEX_LIVE_TRADING") == "1":
        return True
    folder = os.environ.get("AURIVEX_STATE_DIR")         # set only in the cloud engine: a laptop or a test stays locked
    try:
        return bool(folder) and (Path(folder) / "live-trading.txt").read_text(encoding="utf-8").strip() == "1"
    except (OSError, UnicodeDecodeError):
        return False


TESTED_PROFILES = {"scalp", "edge"}      # data/scalp_setups.json and data/edge_pass.json: tested on many years, each market by hand
SCOPE_MSG = "هذه الطريقة تعمل على الحساب التجريبي فقط الآن. مالك الحقيقي للطرق الأفضل اختباراً."


def real_money_takes(profile: str | None) -> bool:
    """state/real-scope.txt = "tested": real accounts take only the methods in TESTED_PROFILES, the lab's methods go to the demo
    copy. Anything else, or no file: every method (as before 2026-12-24)."""
    try:
        only = (Path(os.environ.get("AURIVEX_STATE_DIR") or "state") / "real-scope.txt").read_text(encoding="utf-8").strip() == "tested"
    except (OSError, UnicodeDecodeError):
        only = False
    return not only or profile in TESTED_PROFILES


@dataclass(frozen=True)
class Instrument:
    symbol: str          # internal id
    name_ar: str
    name_en: str
    asset_class: str     # forex | metal | commodity | crypto | index | stock | etf
    provider: str        # binance | yahoo
    provider_symbol: str
    pip: float           # price increment used for display / spread
    spread: float        # typical round-trip cost in price units (estimate, for backtests)
    contract: float      # units per 1 lot (for position sizing)
    trades_24_7: bool = False


INSTRUMENTS: list[Instrument] = [
    # Metals & commodities
    Instrument("XAUUSD", "الذهب", "Gold", "metal", "yahoo", "GC=F", 0.1, 0.35, 100),
    Instrument("XAGUSD", "الفضة", "Silver", "metal", "yahoo", "SI=F", 0.001, 0.03, 5000),
    Instrument("WTI", "النفط الخام", "WTI Crude", "commodity", "yahoo", "CL=F", 0.01, 0.04, 1000),
    # Forex
    Instrument("EURUSD", "يورو/دولار", "EUR/USD", "forex", "yahoo", "EURUSD=X", 0.0001, 0.00012, 100_000),
    Instrument("GBPUSD", "باوند/دولار", "GBP/USD", "forex", "yahoo", "GBPUSD=X", 0.0001, 0.00016, 100_000),
    Instrument("USDJPY", "دولار/ين", "USD/JPY", "forex", "yahoo", "USDJPY=X", 0.01, 0.016, 100_000),
    Instrument("AUDUSD", "أسترالي/دولار", "AUD/USD", "forex", "yahoo", "AUDUSD=X", 0.0001, 0.00014, 100_000),
    Instrument("USDCAD", "دولار/كندي", "USD/CAD", "forex", "yahoo", "USDCAD=X", 0.0001, 0.00018, 100_000),
    Instrument("USDCHF", "دولار/فرنك", "USD/CHF", "forex", "yahoo", "USDCHF=X", 0.0001, 0.00016, 100_000),
    # Indices
    Instrument("US500", "إس آند بي 500", "S&P 500", "index", "yahoo", "^GSPC", 0.1, 0.6, 1),
    Instrument("NAS100", "ناسداك 100", "Nasdaq 100", "index", "yahoo", "^NDX", 0.1, 1.5, 1),
    Instrument("US30", "داو جونز", "Dow Jones", "index", "yahoo", "^DJI", 1, 3.0, 1),
    Instrument("GER40", "داكس", "DAX", "index", "yahoo", "^GDAXI", 0.1, 1.5, 1),
    # Stocks / ETF
    Instrument("NVDA", "إنفيديا", "NVIDIA", "stock", "yahoo", "NVDA", 0.01, 0.04, 1),
    Instrument("AAPL", "آبل", "Apple", "stock", "yahoo", "AAPL", 0.01, 0.03, 1),
    Instrument("TSLA", "تسلا", "Tesla", "stock", "yahoo", "TSLA", 0.01, 0.06, 1),
    Instrument("SPY", "صندوق SPY", "SPY ETF", "etf", "yahoo", "SPY", 0.01, 0.02, 1),
    # Crypto (Binance public market-data mirror)
    Instrument("BTCUSD", "بيتكوين", "Bitcoin", "crypto", "binance", "BTCUSDT", 0.01, 12.0, 1, True),
    Instrument("ETHUSD", "إيثيريوم", "Ethereum", "crypto", "binance", "ETHUSDT", 0.01, 0.9, 1, True),
    Instrument("SOLUSD", "سولانا", "Solana", "crypto", "binance", "SOLUSDT", 0.01, 0.06, 1, True),
    Instrument("BNBUSD", "بي إن بي", "BNB", "crypto", "binance", "BNBUSDT", 0.01, 0.25, 1, True),
    Instrument("XRPUSD", "ريبل", "XRP", "crypto", "binance", "XRPUSDT", 0.0001, 0.0012, 1, True),
    Instrument("ADAUSD", "كاردانو", "Cardano", "crypto", "binance", "ADAUSDT", 0.0001, 0.00015, 1, True),
    Instrument("LINKUSD", "تشين لينك", "Chainlink", "crypto", "binance", "LINKUSDT", 0.001, 0.009, 1, True),
    Instrument("AVAXUSD", "أفالانش", "Avalanche", "crypto", "binance", "AVAXUSDT", 0.001, 0.007, 1, True),
    # Meme coins (Binance public data). Spreads ~0.1% of price; the most random markets we cover.
    Instrument("DOGEUSD", "دوجكوين", "Dogecoin", "meme", "binance", "DOGEUSDT", 0.00001, 0.00006, 1, True),
    Instrument("SHIBUSD", "شيبا إينو", "Shiba Inu", "meme", "binance", "SHIBUSDT", 1e-9, 4e-9, 1, True),
    Instrument("PEPEUSD", "بيبي", "Pepe", "meme", "binance", "PEPEUSDT", 1e-9, 4.5e-9, 1, True),
    Instrument("WIFUSD", "دوج ويف هات", "dogwifhat", "meme", "binance", "WIFUSDT", 0.0001, 0.00015, 1, True),
    Instrument("BONKUSD", "بونك", "Bonk", "meme", "binance", "BONKUSDT", 1e-9, 2.5e-9, 1, True),
    Instrument("FLOKIUSD", "فلوكي", "Floki", "meme", "binance", "FLOKIUSDT", 1e-8, 1.8e-8, 1, True),
    # Forex crosses
    Instrument("EURJPY", "يورو/ين", "EUR/JPY", "forex", "yahoo", "EURJPY=X", 0.01, 0.02, 100_000),
    Instrument("GBPJPY", "باوند/ين", "GBP/JPY", "forex", "yahoo", "GBPJPY=X", 0.01, 0.03, 100_000),
    Instrument("EURGBP", "يورو/باوند", "EUR/GBP", "forex", "yahoo", "EURGBP=X", 0.0001, 0.00015, 100_000),
    Instrument("AUDJPY", "أسترالي/ين", "AUD/JPY", "forex", "yahoo", "AUDJPY=X", 0.01, 0.025, 100_000),
    Instrument("NZDUSD", "نيوزيلندي/دولار", "NZD/USD", "forex", "yahoo", "NZDUSD=X", 0.0001, 0.00018, 100_000),
    # 2026-12-14 owner: «trade everything the broker offers». Markets the owner's MT5 broker lists AND free data covers.
    Instrument("EURAUD", "يورو/أسترالي", "EUR/AUD", "forex", "yahoo", "EURAUD=X", 0.0001, 0.00025, 100_000),
    Instrument("EURCAD", "يورو/كندي", "EUR/CAD", "forex", "yahoo", "EURCAD=X", 0.0001, 0.00025, 100_000),
    Instrument("EURCHF", "يورو/فرنك", "EUR/CHF", "forex", "yahoo", "EURCHF=X", 0.0001, 0.0002, 100_000),
    Instrument("GBPAUD", "باوند/أسترالي", "GBP/AUD", "forex", "yahoo", "GBPAUD=X", 0.0001, 0.0003, 100_000),
    Instrument("GBPCAD", "باوند/كندي", "GBP/CAD", "forex", "yahoo", "GBPCAD=X", 0.0001, 0.0003, 100_000),
    Instrument("GBPCHF", "باوند/فرنك", "GBP/CHF", "forex", "yahoo", "GBPCHF=X", 0.0001, 0.0003, 100_000),
    Instrument("CADJPY", "كندي/ين", "CAD/JPY", "forex", "yahoo", "CADJPY=X", 0.01, 0.025, 100_000),
    Instrument("CHFJPY", "فرنك/ين", "CHF/JPY", "forex", "yahoo", "CHFJPY=X", 0.01, 0.03, 100_000),
    Instrument("AUDCAD", "أسترالي/كندي", "AUD/CAD", "forex", "yahoo", "AUDCAD=X", 0.0001, 0.00025, 100_000),
    Instrument("AUDNZD", "أسترالي/نيوزيلندي", "AUD/NZD", "forex", "yahoo", "AUDNZD=X", 0.0001, 0.00025, 100_000),
    Instrument("NZDJPY", "نيوزيلندي/ين", "NZD/JPY", "forex", "yahoo", "NZDJPY=X", 0.01, 0.025, 100_000),
    Instrument("XNGUSD", "الغاز الطبيعي", "Natural Gas", "commodity", "yahoo", "NG=F", 0.001, 0.006, 10_000),
    Instrument("XBRUSD", "نفط برنت", "Brent Crude", "commodity", "yahoo", "BZ=F", 0.01, 0.05, 1000),
    Instrument("UK100", "فوتسي 100", "FTSE 100", "index", "yahoo", "^FTSE", 1, 2.0, 1),
    Instrument("MSFT", "مايكروسوفت", "Microsoft", "stock", "yahoo", "MSFT", 0.01, 0.06, 1),
    Instrument("AMZN", "أمازون", "Amazon", "stock", "yahoo", "AMZN", 0.01, 0.05, 1),
    Instrument("GOOGL", "جوجل", "Alphabet", "stock", "yahoo", "GOOGL", 0.01, 0.05, 1),
    Instrument("META", "ميتا", "Meta", "stock", "yahoo", "META", 0.01, 0.1, 1),
    Instrument("AMD", "إيه إم دي", "AMD", "stock", "yahoo", "AMD", 0.01, 0.04, 1),
]
INSTRUMENT_MAP = {i.symbol: i for i in INSTRUMENTS}

def add_instrument(inst: "Instrument") -> bool:
    """Runtime market (e.g. a new coin approved by the coin monitor). Lists are shared by reference."""
    if inst.symbol in INSTRUMENT_MAP:
        return False
    INSTRUMENTS.append(inst)
    INSTRUMENT_MAP[inst.symbol] = inst
    return True


def remove_instrument(symbol: str) -> bool:
    inst = INSTRUMENT_MAP.pop(symbol, None)
    if inst is None:
        return False
    INSTRUMENTS[:] = [i for i in INSTRUMENTS if i.symbol != symbol]
    return True


# One-click watch groups ("رصد") used by the Watch screen, the CLI and the plugin skills.
WATCH_GROUPS: dict[str, dict] = {
    "gold": {"name_ar": "الذهب والمعادن", "symbols": ["XAUUSD", "XAGUSD"]},
    "forex": {"name_ar": "الفوركس", "classes": ["forex"]},
    "crypto": {"name_ar": "العملات المشفرة", "classes": ["crypto"]},
    "meme": {"name_ar": "عملات الميم", "classes": ["meme"]},
    "indices": {"name_ar": "المؤشرات والأسهم", "classes": ["index", "stock", "etf", "commodity"]},
    "all": {"name_ar": "كل الأسواق", "classes": None},
}


def group_symbols(group: str) -> list[str]:
    g = WATCH_GROUPS.get(group)
    if g is None:
        raise KeyError(group)
    if "symbols" in g:
        return list(g["symbols"])
    return [i.symbol for i in INSTRUMENTS if g["classes"] is None or i.asset_class in g["classes"]]

# Macro reference series (not traded, used by the cross-asset agent)
DXY_SYMBOL = "DX-Y.NYB"

TIMEFRAMES = ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"]          # charts: all of them
HIGHER_TF = {"1m": "5m", "5m": "15m", "15m": "1h", "30m": "4h", "1h": "4h", "4h": "1d", "1d": "1d", "1w": "1w"}

# Trading styles (the owner picks which to receive): which timeframes each style trades on.
STYLE_TFS = {"scalp": ["5m", "15m"], "day": ["15m", "1h"], "swing": ["4h", "1d"]}
STYLE_AR = {"scalp": "سكالبينج (5 و15 دقيقة)", "day": "مضاربة يومية (15 دقيقة وساعة)", "swing": "سوينج (4 ساعات ويوم)"}
# gold and the broker majors trade every style: scalp (5m/15m), day and swing. Each strategy still has to pass
# the out-of-sample gate on that timeframe before it may signal, so adding a timeframe never lowers the bar.
MULTI_STYLE = {"XAUUSD", "XAGUSD", "BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "EURUSD", "GBPUSD", "USDJPY", "GBPJPY",
               "AUDUSD", "US30", "NAS100", "US500"}
SCAN_TIMEFRAMES = ["1h", "4h"]   # live signal timeframes

# Scalping (meme coins): fast in/out on 5m and 15m bars, on top of the usual 1h/4h.
SCALP_CLASSES = {"meme"}
SCALP_TFS = ["5m", "15m"]


def timeframes_for(symbol: str, base: list[str]) -> list[str]:
    inst = INSTRUMENT_MAP[symbol]
    if symbol in MULTI_STYLE:
        return ["5m", "15m", "1h", "4h", "1d"]
    if inst.asset_class in SCALP_CLASSES:
        return SCALP_TFS + [t for t in base if t not in SCALP_TFS and t != "1d"]
    return base

# --- Validation gate (a strategy must pass ALL of these out-of-sample) ---
GATE_MIN_TRADES = 30
GATE_MIN_PROFIT_FACTOR = 1.15
GATE_MIN_EXPECTANCY_R = 0.05     # in R units, after costs

# --- Signal approval ---
MIN_AGENT_SCORE = 0.65           # weighted agreement needed to publish
MIN_RR = 3.0   # owner rule 2026-12-11: TP1 = 2R, TP2 = 3 to 4R (reward at least 3x the risk)
MIN_EDGE = 0.05                  # strategy win rate must beat the Time Machine base rate by 5+ points
MIN_EXPECTANCY_LIVE = 0.10       # and earn at least +0.10R per trade on average after costs
SIGNAL_EXPIRY_BARS = 24          # bars before an un-triggered/open signal expires

SCAN_INTERVAL_SECONDS = int(os.environ.get("AURIVEX_SCAN_SECONDS", "300"))

TELEGRAM_BOT_TOKEN = os.environ.get("AURIVEX_TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_IDS = [c for c in os.environ.get("AURIVEX_TELEGRAM_CHATS", "").split(",") if c]
