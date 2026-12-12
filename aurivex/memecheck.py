"""Meme-coin / DEX token safety check (READ ONLY: Aurivex never swaps on a DEX and never holds a wallet key).

Free public sources, no key:
  DexScreener  https://api.dexscreener.com/latest/dex/search?q=...   pairs: network, contract, liquidity, volume, age
  GoPlus       https://api.gopluslabs.io/api/v1/token_security/{chain_id}   honeypot, taxes, mint, owner powers
A token is only "passable" when its network, contract and liquidity are known and nothing dangerous is found.
Look-alikes (other contracts using the same ticker) are listed, because scammers copy famous names.
"""
from __future__ import annotations

import logging

import httpx

log = logging.getLogger("aurivex.memecheck")
DEX = "https://api.dexscreener.com/latest/dex/search"
GOPLUS = "https://api.gopluslabs.io/api/v1/token_security/{chain}"
GOPLUS_SOL = "https://api.gopluslabs.io/api/v1/solana/token_security"
CHAIN_IDS = {"ethereum": "1", "bsc": "56", "base": "8453", "arbitrum": "42161", "polygon": "137", "avalanche": "43114",
             "optimism": "10"}
CHAIN_AR = {"ethereum": "إيثيريوم", "bsc": "BNB Chain", "base": "Base", "arbitrum": "Arbitrum", "polygon": "Polygon",
            "solana": "سولانا", "avalanche": "Avalanche", "optimism": "Optimism"}
MIN_LIQ = 50_000      # USD
MAX_TAX = 0.10


def _get(url: str, params: dict | None = None, http=None) -> dict | None:
    try:
        r = (http or httpx).get(url, params=params, timeout=15)
        return r.json() if r.status_code == 200 else None
    except Exception as e:
        log.info("memecheck source failed: %s", type(e).__name__)
        return None


def _flag(d: dict, k: str) -> bool:
    return str(d.get(k, "0")) == "1"


def _security(chain: str, address: str, http=None) -> dict | None:
    if chain == "solana":
        j = _get(GOPLUS_SOL, {"contract_addresses": address}, http)
    elif chain in CHAIN_IDS:
        j = _get(GOPLUS.format(chain=CHAIN_IDS[chain]), {"contract_addresses": address}, http)
    else:
        return None
    res = (j or {}).get("result") or {}
    return res.get(address) or res.get(address.lower()) or (next(iter(res.values())) if res else None)


def check(query: str, http=None) -> dict:
    q = (query or "").strip()
    if len(q) < 2:
        return {"error": "اكتب اسم العملة أو رمزها أو عنوان العقد"}
    j = _get(DEX, {"q": q}, http)
    pairs = (j or {}).get("pairs") or []
    if j is None:
        return {"error": "مصدر بيانات DEX لا يرد الآن. حاول بعد قليل."}
    if not pairs:
        return {"error": "لم أجد هذه العملة في أي منصة لامركزية."}
    tokens: dict[tuple, dict] = {}
    for p in pairs:
        b = p.get("baseToken") or {}
        key = (p.get("chainId"), (b.get("address") or "").lower())
        t = tokens.setdefault(key, {"chain": p.get("chainId"), "address": b.get("address"), "symbol": b.get("symbol"),
                                    "name": b.get("name"), "liquidity": 0.0, "volume24": 0.0, "price": p.get("priceUsd"),
                                    "pairs": 0, "created": p.get("pairCreatedAt"), "url": p.get("url")})
        t["liquidity"] += float((p.get("liquidity") or {}).get("usd") or 0)
        t["volume24"] += float((p.get("volume") or {}).get("h24") or 0)
        t["pairs"] += 1
    ranked = sorted(tokens.values(), key=lambda t: -t["liquidity"])
    exact = [t for t in ranked if (t["address"] or "").lower() == q.lower()]
    best = exact[0] if exact else ranked[0]
    ranked = [best] + [t for t in ranked if t is not best]
    sym = (best["symbol"] or "").upper()
    lookalikes = [t for t in ranked[1:] if (t["symbol"] or "").upper() == sym][:8]
    reasons, danger = [], False
    if best["liquidity"] < MIN_LIQ:
        danger = True
        reasons.append(f"السيولة ضعيفة (${best['liquidity']:,.0f}، والحد الأدنى ${MIN_LIQ:,}). الخروج قد يكون صعباً.")
    sec = _security(best["chain"], best["address"] or "", http)
    if sec is None:
        danger = True
        reasons.append("لم أستطع فحص العقد أمنياً على هذه الشبكة، فلا يُعتبر آمناً.")
    else:
        if best["chain"] != "solana" and "is_honeypot" not in sec:
            reasons.append("⚠️ لم تصل نتيجة فحص الفخ (Honeypot) لهذا العقد، فلا تعتبره آمناً.")
        if _flag(sec, "cannot_buy") or _flag(sec, "slippage_modifiable") or _flag(sec, "can_take_back_ownership"):
            reasons.append("⚠️ المالك يملك صلاحيات خطرة (منع الشراء/تغيير الانزلاق/استعادة الملكية).")
        if best["chain"] == "solana" and (isinstance(sec.get("freezable"), dict) and str(sec["freezable"].get("status")) == "1"):
            danger = True
            reasons.append("⛔ العملة قابلة للتجميد من المالك.")
        if _flag(sec, "is_honeypot") or _flag(sec, "cannot_sell_all"):
            danger = True
            reasons.append("⛔ فخ (Honeypot): قد تشتري ولا تستطيع البيع.")
        for k, label in (("buy_tax", "ضريبة الشراء"), ("sell_tax", "ضريبة البيع")):
            try:
                v = float(sec.get(k) or 0)
            except (TypeError, ValueError):
                v = 0.0
            if v > MAX_TAX:
                danger = True
                reasons.append(f"{label} عالية: {v * 100:.0f}%.")
        if best["chain"] != "solana" and str(sec.get("is_open_source", "1")) == "0":
            danger = True
            reasons.append("كود العقد غير منشور (غير موثّق).")
        for k, label in (("is_mintable", "المالك يستطيع طباعة عملات جديدة"), ("hidden_owner", "مالك مخفي"),
                         ("owner_change_balance", "المالك يستطيع تغيير الأرصدة"), ("transfer_pausable", "التحويل يمكن إيقافه"),
                         ("is_blacklisted", "فيه قائمة حظر"), ("mintable", "قابل للطباعة")):
            if isinstance(sec.get(k), dict):
                if str(sec[k].get("status", "0")) == "1":
                    reasons.append("⚠️ " + label + ".")
            elif _flag(sec, k):
                reasons.append("⚠️ " + label + ".")
    if lookalikes:
        reasons.append(f"⚠️ يوجد {len(lookalikes)} عملة أخرى بنفس الرمز {sym} على شبكات/عقود مختلفة. تأكد من العقد قبل أي شيء.")
    verdict = "danger" if danger else ("caution" if reasons else "ok")
    return {"query": q, "verdict": verdict,
            "verdict_ar": {"danger": "⛔ خطر: لا تقترب", "caution": "⚠️ حذر: افحص بنفسك", "ok": "✅ لم تظهر مشاكل واضحة"}[verdict],
            "token": {**best, "chain_ar": CHAIN_AR.get(best["chain"], best["chain"])},
            "reasons": reasons, "lookalikes": [{k: t[k] for k in ("chain", "address", "name", "liquidity")} for t in lookalikes],
            "note": "فحص للقراءة فقط. Aurivex لا يشتري عبر DEX ولا يحفظ مفاتيح محافظ. لا يوجد فحص يضمن الأمان."}
