"""The analysis team. Each agent is a deterministic, explainable check that votes on a candidate.

No LLM is needed for any of these: they are fast, free and reproducible. Each returns a vote
(+1 agree, 0 neutral, -1 disagree), a weight, whether it is mandatory, and an Arabic reason."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd

from . import config
from .quant.regime import REGIME_AR
from .strategies import STRATEGIES


@dataclass
class Vote:
    agent: str
    name_ar: str
    vote: int
    weight: float
    mandatory: bool
    reason: str

    def as_dict(self) -> dict:
        return asdict(self)


def _dir_word(d: int) -> str:
    return "صاعد" if d == 1 else "هابط" if d == -1 else "محايد"


def trend_agent(row, d) -> Vote:
    t = 1 if row["close"] > row["ema50"] > row["ema200"] else -1 if row["close"] < row["ema50"] < row["ema200"] else 0
    v = 1 if t == d else -1 if t == -d else 0
    return Vote("trend", "وكيل الاتجاه", v, 1.0, False,
                f"الاتجاه على هذا الإطار {_dir_word(t)} (متوسطات 50 و200).")


def htf_agent(row, d) -> Vote:
    t = int(row.get("htf_trend", 0) or 0)
    v = 1 if t == d else -1 if t == -d else 0
    return Vote("htf", "وكيل الإطار الأعلى", v, 1.5, False, f"اتجاه الإطار الزمني الأعلى {_dir_word(t)}.")


def structure_agent(row, d) -> Vote:
    s = int(row.get("trend_struct", 0) or 0)
    v = 1 if s == d else -1 if s == -d else 0
    word = {1: "قمم وقيعان صاعدة", -1: "قمم وقيعان هابطة", 0: "هيكل مختلط"}[s]
    return Vote("structure", "وكيل هيكل السوق", v, 1.0, False, f"هيكل السوق: {word}.")


def momentum_agent(row, d) -> Vote:
    r, h = row["rsi"], row["macd_hist"]
    if d == 1:
        v = 1 if (r > 45 and h > 0) else -1 if r > 75 else 0
    else:
        v = 1 if (r < 55 and h < 0) else -1 if r < 25 else 0
    return Vote("momentum", "وكيل الزخم", v, 0.8, False, f"RSI = {r:.0f}، وهستوجرام MACD {'موجب' if h > 0 else 'سالب'}.")


def volatility_agent(row, d) -> Vote:
    p = row.get("atr_pct")
    if pd.isna(p):
        return Vote("volatility", "وكيل التذبذب", 0, 0.8, False, "لا توجد بيانات تذبذب كافية.")
    if p > 0.95:
        return Vote("volatility", "وكيل التذبذب", -1, 0.8, False, f"تذبذب متطرف (أعلى من {p:.0%} من الفترات السابقة)، والانزلاق مرتفع.")
    v = 1 if 0.2 <= p <= 0.85 else 0
    return Vote("volatility", "وكيل التذبذب", v, 0.8, False, f"التذبذب عند المئين {p:.0%}.")


def regime_agent(row, strategy: str) -> Vote:
    reg = row["regime"]
    fits = reg in STRATEGIES[strategy].fits_regimes
    return Vote("regime", "وكيل حالة السوق", 1 if fits else -1, 1.2, False,
                f"حالة السوق: {REGIME_AR.get(reg, reg)}، وهي {'مناسبة' if fits else 'غير مناسبة'} لهذه الاستراتيجية.")


def risk_agent(rr: float, risk: float, spread: float, min_rr: float | None = None) -> Vote:
    cost_r = spread / risk if risk > 0 else 9
    need = config.MIN_RR if min_rr is None else min_rr   # high-accuracy book: ~1R targets that win 60-70%
    ok = rr >= need - 1e-9 and cost_r < (0.15 if need >= 2 else 0.08)
    return Vote("risk", "وكيل المخاطر", 1 if ok else -1, 1.0, True,
                f"الربح المحتمل {rr:.2f} ضعف الخسارة المحتملة، وتكلفة السبريد {cost_r:.2f}R."
                + ("" if ok else " مرفوض: الخسارة المحتملة أكبر من الربح أو التكلفة عالية."))


def stats_agent(validation: dict | None) -> Vote:
    if not validation or not validation.get("passed"):
        return Vote("stats", "وكيل التحقق الإحصائي", -1, 2.0, True, "الاستراتيجية لم تجتز اختبار walk-forward على هذا السوق.")
    s = validation["stats"]
    return Vote("stats", "وكيل التحقق الإحصائي", 1, 2.0, True,
                f"اجتازت الاختبار: {s['n']} صفقة خارج العينة، ونسبة الفوز {s['win_rate']:.0%} "
                f"(بين {s['wr_low']:.0%} و{s['wr_high']:.0%})، ومعامل الربح {s['profit_factor']:.2f}، والدرجة {validation['grade']}.")


def data_agent(quality_ok: bool, reason: str) -> Vote:
    return Vote("data", "وكيل جودة البيانات", 1 if quality_ok else -1, 1.0, True,
                "البيانات حديثة ومتسقة." if quality_ok else reason)


def session_agent(ts: pd.Timestamp, inst) -> Vote:
    if inst.trades_24_7:
        return Vote("session", "وكيل الجلسات", 0, 0.5, False, "سوق يعمل 24/7.")
    hour = ts.hour
    wd = ts.weekday()
    if wd == 4 and hour >= 19:
        return Vote("session", "وكيل الجلسات", -1, 0.5, False, "قرب إغلاق الأسبوع، وخطر فجوة السعر عند الافتتاح.")
    if inst.asset_class in ("forex", "metal") and 7 <= hour <= 16:
        return Vote("session", "وكيل الجلسات", 1, 0.5, False, "خلال جلستي لندن ونيويورك (سيولة أعلى).")
    if inst.asset_class in ("forex", "metal") and (hour >= 21 or hour < 1):
        return Vote("session", "وكيل الجلسات", -1, 0.5, False, "فترة سيولة ضعيفة بين الجلسات.")
    return Vote("session", "وكيل الجلسات", 0, 0.5, False, "جلسة عادية.")


def news_agent(risk: dict) -> Vote:
    """Economic-calendar agent. Mandatory: blocks entries around high-impact releases."""
    if risk["blocked"]:
        e = risk["blocked"][0]
        when = f"بعد {e['minutes']} دقيقة" if e["minutes"] >= 0 else f"قبل {-e['minutes']} دقيقة"
        return Vote("news", "وكيل الأخبار الاقتصادية", -1, 1.5, True,
                    f"خبر قوي: «{e['title_ar']}» ({e['currency_ar']}) {when}. ممنوع الدخول من ساعة قبل الخبر إلى 30 دقيقة بعده.")
    if risk["caution"]:
        e = risk["caution"][0]
        return Vote("news", "وكيل الأخبار الاقتصادية", -1, 0.8, False,
                    f"خبر متوسط قريب: «{e['title_ar']}» ({e['currency_ar']}). التذبذب قد يرتفع.")
    if risk["ahead"]:
        e = risk["ahead"][0]
        hours = e["minutes"] / 60
        return Vote("news", "وكيل الأخبار الاقتصادية", 0, 0.8, False,
                    f"لا أخبار قوية الآن، لكن «{e['title_ar']}» بعد {hours:.0f} ساعة تقريباً خلال مدة الصفقة.")
    return Vote("news", "وكيل الأخبار الاقتصادية", 1, 0.8, False, "لا أخبار اقتصادية مؤثرة قريبة.")


def edge_agent(validation: dict | None, tm: dict | None) -> Vote:
    """Edge agent (mandatory since v0.4): a signal is published only when the strategy clearly beats
    the market's own base rate for THIS stop/target (Time Machine) AND its out-of-sample expectancy
    after costs is solidly positive. Otherwise the potential loss is not worth the potential profit."""
    name = "وكيل الأفضلية (آلة الزمن)"
    if not tm or not validation or tm.get("p_target") is None:
        return Vote("edge", name, -1, 1.5, True, "لا تتوفر بيانات كافية لإثبات الأفضلية، فلا دخول.")
    decided = tm["p_target"] + tm["p_stop"]
    base = tm["p_target"] / decided if decided else 0.0
    st = validation["stats"]
    wr, exp = float(st["win_rate"]), float(st.get("expectancy", 0))
    edge = wr - base
    if edge >= config.MIN_EDGE and exp >= config.MIN_EXPECTANCY_LIVE:
        return Vote("edge", name, 1, 1.5, True,
                    f"الاستراتيجية فازت {wr:.0%} مقابل {base:.0%} لحركة السوق العادية (أفضلية {edge * 100:+.0f} نقطة)، "
                    f"وتربح في المتوسط {exp:+.2f}R لكل صفقة بعد التكاليف.")
    why = []
    if edge < config.MIN_EDGE:
        why.append(f"أفضليتها {edge * 100:+.0f} نقطة فقط فوق حركة السوق العادية (المطلوب {config.MIN_EDGE * 100:.0f}+)")
    if exp < config.MIN_EXPECTANCY_LIVE:
        why.append(f"متوسط ربحها {exp:+.2f}R لكل صفقة (المطلوب {config.MIN_EXPECTANCY_LIVE:+.2f}R)")
    return Vote("edge", name, -1, 1.5, True, "مرفوضة لحمايتك: " + "، و".join(why) + ".")


USD_BASE = {"USDJPY", "USDCAD", "USDCHF"}           # USD is the base: strong dollar = pair up
USD_QUOTE = {"EURUSD", "GBPUSD", "AUDUSD", "NZDUSD", "XAUUSD", "XAGUSD"}  # USD is the quote: strong dollar = down


def dollar_agent(symbol: str, d: int, dxy_trend: int | None) -> Vote:
    """US dollar index (DXY) trend vs the trade: gold and USD pairs move against/with the dollar."""
    name = "وكيل الدولار (DXY)"
    if dxy_trend is None or symbol not in USD_BASE | USD_QUOTE:
        return Vote("dollar", name, 0, 1.0, False, "لا يرتبط هذا السوق مباشرة بالدولار، أو مؤشر الدولار غير متاح.")
    implied = dxy_trend if symbol in USD_BASE else -dxy_trend
    word = {1: "صاعد", -1: "هابط", 0: "محايد"}[dxy_trend]
    if implied == 0:
        return Vote("dollar", name, 0, 1.0, False, f"اتجاه مؤشر الدولار {word}، فلا يضيف شيئاً.")
    v = 1 if implied == d else -1
    return Vote("dollar", name, v, 1.0, False, f"اتجاه مؤشر الدولار {word}، وهذا {'يدعم' if v == 1 else 'يعاكس'} الصفقة.")


def crypto_mood_agent(asset_class: str, d: int, fg: dict | None) -> Vote:
    """Crypto Fear & Greed (contrarian at the extremes): no chasing buys in extreme greed, no panic sells."""
    name = "وكيل مزاج الكريبتو"
    if asset_class not in ("crypto", "meme") or not fg:
        return Vote("mood", name, 0, 0.8, False, "غير منطبق على هذا السوق.")
    v_ = fg["value"]
    if d == 1 and v_ >= 80:
        return Vote("mood", name, -1, 0.8, False, f"طمع شديد ({v_}/100): الشراء الآن مطاردة للسعر.")
    if d == -1 and v_ <= 20:
        return Vote("mood", name, -1, 0.8, False, f"خوف شديد ({v_}/100): البيع الآن متأخر غالباً.")
    if (d == 1 and v_ <= 30) or (d == -1 and v_ >= 70):
        return Vote("mood", name, 1, 0.8, False, f"المزاج ({v_}/100) في الطرف المعاكس، وهذا يدعم الصفقة.")
    return Vote("mood", name, 0, 0.8, False, f"مزاج السوق معتدل ({v_}/100).")


def volume_agent(row, asset_class: str) -> Vote:
    """Real volume behind the move (crypto/meme/stocks; spot forex has no real volume)."""
    name = "وكيل الحجم"
    vol, ma = row.get("volume", 0) or 0, row.get("vol_ma", 0) or 0
    if asset_class in ("forex", "metal", "commodity", "index") or not ma:
        return Vote("volume", name, 0, 0.7, False, "لا يوجد حجم تداول حقيقي لهذا السوق في البيانات المجانية.")
    ratio = vol / ma
    if ratio >= 1.3:
        return Vote("volume", name, 1, 0.7, False, f"حجم الشمعة {ratio:.1f} ضعف المتوسط: حركة مدعومة بسيولة.")
    if ratio < 0.6:
        return Vote("volume", name, -1, 0.7, False, f"حجم ضعيف ({ratio:.1f} من المتوسط): الحركة بلا سيولة كافية.")
    return Vote("volume", name, 0, 0.7, False, f"حجم عادي ({ratio:.1f} من المتوسط).")


def mtf_agent(d: int, trends: dict[str, int]) -> Vote:
    """All-timeframes agreement: the trade's direction vs the trend on 15m/1h/4h/1d together."""
    name = "وكيل توافق الإطارات"
    if not trends:
        return Vote("mtf", name, 0, 1.2, False, "تعذّر قراءة الإطارات الأخرى.")
    with_ = [tf for tf, t in trends.items() if t == d]
    against = [tf for tf, t in trends.items() if t == -d]
    txt = "، ".join(f"{tf} {'↑' if t == 1 else '↓' if t == -1 else '→'}" for tf, t in trends.items())
    if len(with_) >= len(trends) - 0 and not against:
        return Vote("mtf", name, 1, 1.2, False, f"كل الإطارات في اتجاه الصفقة ({txt}).")
    if len(against) > len(with_):
        return Vote("mtf", name, -1, 1.2, False, f"أغلب الإطارات تعاكس الصفقة ({txt}).")
    return Vote("mtf", name, 0, 1.2, False, f"الإطارات منقسمة ({txt}).")


# ---------------------------------------------------------------- entry quality & exposure (v0.9)
def legs(symbol: str, asset_class: str, d: int) -> dict[str, int]:
    """What a trade really bets on, as currency/asset legs: buy EURUSD = +EUR -USD; buy gold = +XAU -USD;
    crypto majors share one 'CRYPTO' bucket, meme coins one 'MEME' bucket; indices/stocks = 'US-EQ'."""
    if asset_class == "forex":
        return {symbol[:3]: d, symbol[3:6]: -d}
    if symbol in ("XAUUSD", "XAGUSD"):
        return {symbol[:3]: d, "USD": -d}
    if asset_class == "meme":
        return {"MEME": d}      # meme coins live on Binance/paper only, never on the MT5 broker: their own bucket,
    if asset_class == "crypto":  # so paper meme signals cannot fill the slots the real account needs
        return {"CRYPTO": d}
    if asset_class in ("index", "stock", "etf"):
        return {"US-EQ": d} if symbol != "GER40" else {"EU-EQ": d}
    return {symbol: d}


MAX_ACTIVE = 5          # open signals at the same time, all markets
MAX_SAME_LEG = 2        # open signals betting the same way on the same currency/bucket


def exposure_agent(symbol: str, asset_class: str, d: int, active: list[dict], instruments: dict) -> Vote:
    """Mandatory portfolio guard: no piling up on one idea (e.g. long gold + short USDJPY + long EURUSD
    are three bets against the dollar), and a cap on simultaneous open signals."""
    name = "وكيل التعرّض (المحفظة)"
    meme = asset_class == "meme"   # meme (Binance/paper) and broker markets are two separate books
    active = [s for s in active if instruments.get(s["symbol"]) is None
              or (instruments[s["symbol"]].asset_class == "meme") == meme]
    if len(active) >= MAX_ACTIVE:
        return Vote("exposure", name, -1, 1.5, True, f"يوجد {len(active)} توصيات مفتوحة، وهذا الحد الأقصى. انتظر إغلاق بعضها.")
    mine = legs(symbol, asset_class, d)
    load: dict[str, int] = {}
    for s in active:
        inst = instruments.get(s["symbol"])
        if not inst:
            continue
        for k, v in legs(s["symbol"], inst.asset_class, s["direction"]).items():
            load[k] = load.get(k, 0) + v
    for k, v in mine.items():
        if load.get(k, 0) * v >= MAX_SAME_LEG:
            word = {"USD": "الدولار", "CRYPTO": "الكريبتو", "MEME": "عملات الميم", "US-EQ": "الأسهم الأمريكية", "XAU": "الذهب"}.get(k, k)
            return Vote("exposure", name, -1, 1.5, True,
                        f"عندك أصلاً {abs(load[k])} توصيات تراهن على {word} في الاتجاه نفسه. صفقة ثالثة تضاعف الخطر نفسه.")
    return Vote("exposure", name, 1, 1.0, True, "لا تكدّس للمخاطر: هذه الصفقة لا تكرر رهاناً مفتوحاً.")


def spike_agent(row) -> Vote:
    """Mandatory: never enter right after a violent candle (news spike, liquidation): spreads widen and
    the move often snaps back."""
    rng, a = float(row["high"] - row["low"]), float(row.get("atr") or 0)
    if a > 0 and rng > 2.5 * a:
        return Vote("spike", "حارس الشمعة العنيفة", -1, 1.0, True,
                    f"شمعة الإشارة طولها {rng / a:.1f} ضعف المتوسط: حركة عنيفة، والدخول بعدها خطر.")
    return Vote("spike", "حارس الشمعة العنيفة", 1, 0.5, True, "لا حركة عنيفة غير طبيعية على شمعة الإشارة.")


def pump_agent(asset_class: str, closes: list, bars_per_day: int) -> Vote:
    """Mandatory for crypto/meme: no entry right after a pump (+35%/day) or a dump (-30%/day)."""
    from .extras import pump_check
    name = "حارس الضخ والتفريغ"
    if asset_class not in ("crypto", "meme"):
        return Vote("pump", name, 0, 0.0, False, "لا ينطبق على هذا السوق.")
    p = pump_check(closes, bars_per_day)
    if p:
        return Vote("pump", name, -1, 1.0, True, p["text"] + ".")
    return Vote("pump", name, 1, 0.4, True, "لا ضخ ولا تفريغ حاد خلال آخر يوم.")


def candle_agent(row, d: int) -> Vote:
    """Entry candle quality: a strong close in the trade's direction (close near the extreme, real body)."""
    name = "وكيل شمعة الدخول"
    hi, lo, op, cl = float(row["high"]), float(row["low"]), float(row["open"]), float(row["close"])
    rng = hi - lo
    if rng <= 0:
        return Vote("candle", name, 0, 0.8, False, "شمعة بلا مدى.")
    pos = (cl - lo) / rng if d == 1 else (hi - cl) / rng      # 1 = closed at the best extreme
    body = abs(cl - op) / rng
    if pos >= 0.65 and body >= 0.4:
        return Vote("candle", name, 1, 0.8, False, f"إغلاق قوي في اتجاه الصفقة ({pos:.0%} من مدى الشمعة، جسم {body:.0%}).")
    if pos <= 0.35:
        return Vote("candle", name, -1, 0.8, False, f"الشمعة أغلقت بعيداً عن اتجاه الصفقة ({pos:.0%}): ضغط معاكس.")
    return Vote("candle", name, 0, 0.8, False, f"إغلاق متوسط ({pos:.0%} من مدى الشمعة).")


def crypto_regime_agent(symbol: str, asset_class: str, d: int, btc_trend: int | None) -> Vote:
    """Altcoins and meme coins follow Bitcoin: buying them while BTC falls (or selling while it rises)
    fights the tide."""
    name = "وكيل نظام الكريبتو (البيتكوين)"
    if asset_class not in ("crypto", "meme") or symbol == "BTCUSD" or btc_trend is None:
        return Vote("btc", name, 0, 1.2, False, "غير منطبق على هذا السوق.")
    if btc_trend == 0:
        return Vote("btc", name, 0, 1.2, False, "البيتكوين بلا اتجاه واضح على 4 ساعات.")
    v = 1 if btc_trend == d else -1
    return Vote("btc", name, v, 1.2, False,
                f"البيتكوين {'صاعد' if btc_trend == 1 else 'هابط'} على 4 ساعات، وهذا {'يدعم' if v == 1 else 'يعاكس'} الصفقة.")


def cooldown_agent(recent: list[dict], now: float, hours: float = 24) -> Vote:
    """Circuit breaker per strategy+market: after 3 losses in a row, pause it for a day (the market
    may have changed character; the lab re-checks it daily)."""
    name = "وكيل التبريد (بعد خسائر متتالية)"
    last3 = recent[:3]
    if len(last3) == 3 and all(r["outcome"] == "loss" for r in last3) and now - (last3[0]["closed_at"] or 0) < hours * 3600:
        left = hours - (now - last3[0]["closed_at"]) / 3600
        return Vote("cooldown", name, -1, 1.0, True,
                    f"آخر 3 إشارات لهذه الاستراتيجية على هذا السوق خسرت. متوقفة {left:.0f} ساعة أخرى حتى يهدأ السوق.")
    return Vote("cooldown", name, 1, 0.5, True, "لا سلسلة خسائر حديثة لهذه الاستراتيجية هنا.")


def decide(votes: list[Vote]) -> dict:
    """Chief Intelligence Agent: combine votes into a decision."""
    blocked = [v for v in votes if v.mandatory and v.vote < 0]
    total = sum(v.weight for v in votes)
    score = sum(v.weight * (v.vote + 1) / 2 for v in votes) / total if total else 0
    approved = not blocked and score >= config.MIN_AGENT_SCORE
    return {
        "approved": approved, "score": round(score, 3),
        "agree": [v.as_dict() for v in votes if v.vote > 0],
        "neutral": [v.as_dict() for v in votes if v.vote == 0],
        "disagree": [v.as_dict() for v in votes if v.vote < 0],
        "blocked_by": [v.name_ar for v in blocked],
    }
