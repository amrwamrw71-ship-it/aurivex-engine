"""Long-term investing desk (read only): big, durable assets, where each one stands now, and a plain DCA plan
that buys more as the asset falls from its high. Real daily data only; nothing is bought automatically."""
from __future__ import annotations

import logging

import numpy as np

from . import clock
from .config import INSTRUMENT_MAP

log = logging.getLogger("aurivex.invest")

# asset, why it is here, how to buy it with the platforms the owner uses
ASSETS = [
    ("SPY", "صندوق يتبع أكبر 500 شركة أمريكية: أوسع تنويع بأقل مجهود.", "سهم/صندوق عند وسيط أسهم، أو US500 كعقد عند MT5 (العقد للمضاربة لا للادخار)."),
    ("NAS100", "أكبر شركات التقنية الأمريكية: نمو أعلى وتقلب أعلى.", "عقد NAS100 عند MT5، أو صندوق QQQ عند وسيط أسهم."),
    ("XAUUSD", "الذهب: مخزن قيمة يحمي من التضخم والأزمات.", "XAUUSD عند MT5، أو ذهب فعلي/صندوق ذهب."),
    ("XAGUSD", "الفضة: معدن ثمين وصناعي، أكثر تقلباً من الذهب.", "XAGUSD عند MT5."),
    ("BTCUSD", "بيتكوين: أكبر عملة رقمية، تقلب عالٍ جداً.", "Binance أو Bybit (Spot)، بمبلغ صغير من محفظتك."),
    ("ETHUSD", "إيثيريوم: ثاني أكبر عملة رقمية.", "Binance أو Bybit (Spot)."),
]
TIERS = [(0.10, "اشترِ دفعة إضافية صغيرة"), (0.20, "اشترِ دفعة إضافية متوسطة"), (0.30, "فرصة كبيرة: دفعة أكبر (بحدود خطتك)")]


def _row(symbol: str, why: str, how: str) -> dict | None:
    from .data.market import get_bars
    inst = INSTRUMENT_MAP.get(symbol)
    if not inst:
        return None
    try:
        d = get_bars(symbol, "1d")
    except Exception as e:
        log.info("invest data %s failed: %s", symbol, type(e).__name__)
        return {"symbol": symbol, "name_ar": inst.name_ar, "why": why, "how": how, "error": "البيانات غير متاحة الآن"}
    c = d["close"].dropna()
    if len(c) < 260:
        return {"symbol": symbol, "name_ar": inst.name_ar, "why": why, "how": how, "error": "بيانات تاريخية غير كافية"}
    price, hi = float(c.iloc[-1]), float(c.iloc[-252:].max())
    dd = 1 - price / hi
    ma200 = float(c.iloc[-200:].mean())
    ret1y = price / float(c.iloc[-252]) - 1
    vol = float(np.log(c).diff().iloc[-252:].std() * np.sqrt(252))
    tier = next((t for t in reversed(TIERS) if dd >= t[0]), None)
    zone = ("هبوط كبير من القمة" if dd >= 0.30 else "هبوط متوسط" if dd >= 0.20 else "تراجع" if dd >= 0.10 else "قرب القمة")
    return {"symbol": symbol, "name_ar": inst.name_ar, "class": inst.asset_class, "why": why, "how": how,
            "price": price, "high_52w": hi, "drawdown": round(dd, 4), "above_ma200": price > ma200, "ma200": ma200,
            "return_1y": round(ret1y, 4), "volatility": round(vol, 4), "zone": zone,
            "action": tier[1] if tier else "استمر بالشراء الشهري المعتاد فقط",
            "as_of": str(c.index[-1])[:10]}


def desk() -> dict:
    rows = [r for r in (_row(*a) for a in ASSETS) if r]
    return {"updated": clock.now(), "assets": rows,
            "plan": ["حدّد مبلغاً شهرياً ثابتاً لا تحتاجه 5 سنوات على الأقل، واشترِ به كل شهر في نفس اليوم (DCA).",
                     "وزّع: مثلاً 50% صندوق الأسهم الواسع، 20% تقنية، 20% ذهب وفضة، 10% كريبتو كحد أقصى.",
                     "عندما يهبط الأصل 10% أو 20% أو 30% عن قمته في السنة، أضف دفعة إضافية من احتياطي مخصص لذلك.",
                     "لا تبع بسبب هبوط مؤقت، ولا تستثمر بالرافعة أو بمال القروض.",
                     "راجع التوزيع مرة كل 6 أشهر وأعده للنسب التي اخترتها."],
            "note": "قراءة تعليمية بأسعار حقيقية يومية، وليست نصيحة استثمارية. الاستثمار لا يُنفَّذ تلقائياً."}
