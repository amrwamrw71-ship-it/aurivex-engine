"""Broker connectors. Each one answers verify() / place() / close() / sync() and NEVER raises.

Only what was checked against the official docs is here:
  PaperConnector          internal simulation (always works)
  BinanceConnector        Binance Spot REST, signed with HMAC-SHA256
                          testnet: https://testnet.binance.vision (fake money, orders allowed)
                          live:    https://api.binance.com (read only unless that person switched real trading on)
  BybitConnector          Bybit V5 TESTNET (fake money), spot buy with stop/target on the order
Planned (not built, see accounts.BROKERS): FxPro cTrader Open API, MT5 on Windows.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import math
import time
from urllib.parse import urlencode

import httpx

from . import clock
from .config import INSTRUMENT_MAP

log = logging.getLogger("aurivex.brokers")


class PaperConnector:
    def __init__(self, a: dict, secret: dict):
        self.a = a

    def verify(self) -> dict:
        return {"ok": True, "balance": self.a.get("balance") or 10_000.0, "info": {"type": "paper"}}

    def place(self, sig: dict, size: dict, cid: str) -> dict:
        return {"ok": True, "price": sig["entry"], "qty": size["units"], "ref": cid}

    def close(self, p: dict) -> dict:
        try:
            from .data.providers import last_price
            px = last_price(INSTRUMENT_MAP[p["symbol"]])
        except Exception:
            px = None
        return {"ok": True, "price": px} if px else {"error": "لا يوجد سعر حالي، حاول بعد قليل"}

    def sync(self, positions: list[dict]) -> list[dict]:
        return []


def _round_down(x: float, step: float) -> float:
    """Floor x to a multiple of the exchange step, exactly (0.75 with step 0.25 stays 0.75)."""
    from decimal import ROUND_FLOOR, Decimal
    if not step or step <= 0:
        return x
    d, s = Decimal(str(x)), Decimal(str(step))
    return float((d / s).to_integral_value(rounding=ROUND_FLOOR) * s)


def _fmt(x: float) -> str:
    from decimal import Decimal
    t = format(Decimal(str(x)), "f")
    return t.rstrip("0").rstrip(".") if "." in t else t


class BinanceConnector:
    TESTNET = "https://testnet.binance.vision"
    LIVE = "https://api.binance.com"

    def __init__(self, a: dict, secret: dict, http=None):
        self.a = a
        self.live = a["mode"] == "live"
        self.base = self.LIVE if self.live else self.TESTNET
        self.key = secret.get("api_key", "")
        self.sec = secret.get("api_secret", "")
        self.http = http or httpx

    # ---------------------------------------------------------------- transport
    def _req(self, method: str, path: str, params: dict | None = None, signed: bool = False) -> dict:
        params = dict(params or {})
        headers = {}
        if signed:
            if not self.key or not self.sec:
                return {"_err": "الحساب غير مربوط (لا مفاتيح)"}
            params.update(timestamp=int(clock.now() * 1000), recvWindow=10000)   # trusted clock: this PC's clock is off
            q = urlencode(params)
            params["signature"] = hmac.new(self.sec.encode(), q.encode(), hashlib.sha256).hexdigest()
            headers["X-MBX-APIKEY"] = self.key
        try:
            r = self.http.request(method, self.base + path, params=params, headers=headers, timeout=15)
        except Exception as e:
            return {"_err": "لا اتصال بـ Binance (" + type(e).__name__ + ")"}
        if r.status_code in (418, 429):
            return {"_err": "تجاوزنا حد الطلبات في Binance، سنعيد لاحقاً", "_retry": r.headers.get("Retry-After")}
        try:
            data = r.json()
        except Exception:
            return {"_err": f"رد غير مفهوم من Binance ({r.status_code})"}
        if r.status_code >= 400 or (isinstance(data, dict) and "code" in data and data.get("code", 0) < 0):
            msg = data.get("msg", "") if isinstance(data, dict) else ""
            if "API-key" in msg or "Signature" in msg or (isinstance(data, dict) and data.get("code") in (-2014, -2015, -1022)):
                return {"_err": "المفتاح أو السر غير صحيح، أو IP غير مسموح", "_code": data.get("code")}
            return {"_err": f"Binance رفض الطلب: {msg[:120]}", "_code": data.get("code") if isinstance(data, dict) else None}
        return data if isinstance(data, dict) else {"_list": data}

    # ---------------------------------------------------------------- verify
    def verify(self) -> dict:
        acc = self._req("GET", "/api/v3/account", {"omitZeroBalances": "true"}, signed=True)
        if "_err" in acc:
            return {"error": acc["_err"]}
        bals = {b["asset"]: float(b["free"]) + float(b["locked"]) for b in acc.get("balances", [])
                if float(b["free"]) + float(b["locked"]) > 0}
        info = {"can_trade": bool(acc.get("canTrade")), "can_withdraw": bool(acc.get("canWithdraw")),
                "balances": dict(sorted(bals.items(), key=lambda kv: -kv[1])[:12]),
                "network": "testnet" if not self.live else "live"}
        if self.live:
            # Real account: refuse any key that can withdraw, and (read-only first) any key that can trade.
            rest = self._req("GET", "/sapi/v1/account/apiRestrictions", signed=True)
            if "_err" in rest:
                return {"error": "تعذر قراءة صلاحيات المفتاح: " + rest["_err"]}
            if rest.get("enableWithdrawals"):
                return {"error": "⛔ هذا المفتاح فيه صلاحية سحب. احذفه من Binance وأنشئ مفتاح قراءة فقط."}
            trade = bool(rest.get("enableSpotAndMarginTrading"))
            if rest.get("enableFutures") or rest.get("enableMargin") or rest.get("enableInternalTransfer") \
                    or rest.get("permitsUniversalTransfer"):
                return {"error": "⛔ المفتاح فيه صلاحيات زائدة (عقود/هامش/تحويل). اترك فقط Read و Spot Trading."}
            if trade and not self.a.get("real_ok"):
                return {"error": "⛔ المفتاح فيه صلاحية تداول، والتداول الحقيقي مطفأ لك. استخدم مفتاح Read فقط، أو فعّل التداول الحقيقي أولاً."}
            info["read_only"] = not trade
        usdt = bals.get("USDT", 0.0)
        return {"ok": True, "balance": round(usdt, 2), "info": info}

    def _filters(self, symbol: str) -> dict:
        ex = self._req("GET", "/api/v3/exchangeInfo", {"symbol": symbol})
        if "_err" in ex or not ex.get("symbols"):
            return {"_err": ex.get("_err", "الرمز غير متاح في هذه الشبكة")}
        s = ex["symbols"][0]
        if s.get("status") != "TRADING":
            return {"_err": f"{symbol} غير متاح للتداول الآن"}
        f = {x["filterType"]: x for x in s.get("filters", [])}
        return {"step": float(f.get("LOT_SIZE", {}).get("stepSize", 0) or 0),
                "min_qty": float(f.get("LOT_SIZE", {}).get("minQty", 0) or 0),
                "tick": float(f.get("PRICE_FILTER", {}).get("tickSize", 0) or 0),
                "min_notional": float((f.get("NOTIONAL") or f.get("MIN_NOTIONAL") or {}).get("minNotional", 0) or 0),
                "base": s.get("baseAsset"), "quote": s.get("quoteAsset")}

    # ---------------------------------------------------------------- orders
    def place(self, sig: dict, size: dict, cid: str) -> dict:
        if self.live and not self.a.get("real_ok"):
            return {"error": "التداول الحقيقي مطفأ. هذا الحساب للقراءة فقط."}
        if sig["direction"] != 1:
            return {"error": "Spot لا يدعم البيع على المكشوف؛ إشارات البيع تُتابع فقط."}
        if self.live:
            rest = self._req("GET", "/sapi/v1/account/apiRestrictions", signed=True)
            if "_err" in rest or rest.get("enableWithdrawals") or rest.get("enableFutures") or rest.get("enableMargin"):
                return {"error": "⛔ صلاحيات المفتاح تغيرت أو لا يمكن قراءتها. لا تنفيذ."}
        inst = INSTRUMENT_MAP[sig["symbol"]]
        sym = inst.provider_symbol
        flt = self._filters(sym)
        if "_err" in flt:
            return {"error": flt["_err"]}
        px = self._req("GET", "/api/v3/ticker/price", {"symbol": sym})
        if "_err" in px:
            return {"error": px["_err"]}
        price = float(px["price"])
        acc = self._req("GET", "/api/v3/account", {"omitZeroBalances": "true"}, signed=True)
        if "_err" in acc:
            return {"error": acc["_err"]}
        free = next((float(b["free"]) for b in acc.get("balances", []) if b["asset"] == flt["quote"]), 0.0)
        qty = _round_down(min(size["units"], free * 0.98 / price), flt["step"])
        if qty < flt["min_qty"] or qty * price < flt["min_notional"]:
            return {"error": f"الكمية صغيرة جداً أو الرصيد غير كافٍ ({_fmt(free)} {flt['quote']})."}
        if not (sig["stop"] < price < sig["target"]):
            return {"error": "السعر الآن خارج نطاق الإشارة (تجاوز الوقف أو الهدف)."}
        o = self._req("POST", "/api/v3/order", {"symbol": sym, "side": "BUY", "type": "MARKET", "quantity": _fmt(qty),
                                                "newClientOrderId": cid, "newOrderRespType": "FULL"}, signed=True)
        if "_err" in o:
            if o.get("_code") == -2010 and "Duplicate" in o["_err"]:
                return {"error": "أمر مكرر رُفض (منع التكرار)."}
            return {"error": o["_err"]}
        done = float(o.get("executedQty", 0) or 0)
        if done <= 0:
            return {"error": "لم يُنفَّذ الأمر (الحالة: " + str(o.get("status")) + ")"}
        fill = float(o.get("cummulativeQuoteQty", 0) or 0) / done
        fee_base = sum(float(f["commission"]) for f in o.get("fills", []) if f.get("commissionAsset") == flt["base"])
        sell_qty = _round_down(done - fee_base, flt["step"])
        tick = flt["tick"] or 0.00000001
        oco = self._req("POST", "/api/v3/orderList/oco", {
            "symbol": sym, "side": "SELL", "quantity": _fmt(sell_qty),
            "aboveType": "LIMIT_MAKER", "abovePrice": _fmt(_round_down(sig["target"], tick)),
            "belowType": "STOP_LOSS_LIMIT", "belowStopPrice": _fmt(_round_down(sig["stop"], tick)),
            "belowPrice": _fmt(_round_down(sig["stop"] * 0.995, tick)), "belowTimeInForce": "GTC",
            "listClientOrderId": cid[:30] + "o"}, signed=True)
        res = {"ok": True, "price": fill, "qty": sell_qty, "ref": str(o.get("orderId")), "exchange_status": o.get("status")}
        if "_err" in oco:
            if self.live:   # real money must never sit without a stop: sell it back now
                self._req("POST", "/api/v3/order", {"symbol": sym, "side": "SELL", "type": "MARKET",
                                                    "quantity": _fmt(sell_qty)}, signed=True)
                return {"error": "⛔ تعذّر وضع الوقف والهدف، فبِعتُ الكمية فوراً: " + oco["_err"]}
            res["warning"] = "نُفذ الشراء، لكن الوقف والهدف لم يوضعا في Binance: " + oco["_err"] + ". تابعها يدوياً."
        else:
            res["oco"] = oco.get("orderListId")
        return res

    def close(self, p: dict) -> dict:
        if self.live and not self.a.get("real_ok"):
            return {"error": "التداول الحقيقي مطفأ."}
        sym = INSTRUMENT_MAP[p["symbol"]].provider_symbol
        self._req("DELETE", "/api/v3/orderList", {"symbol": sym, "listClientOrderId": (p.get("client_id") or "")[:30] + "o"},
                  signed=True)   # cancel only THIS position's stop/target
        flt = self._filters(sym)
        if "_err" in flt:
            return {"error": flt["_err"]}
        acc = self._req("GET", "/api/v3/account", {"omitZeroBalances": "true"}, signed=True)
        if "_err" in acc:
            return {"error": "تعذّر قراءة الرصيد، لم أُغلق شيئاً: " + acc["_err"]}
        have = next((float(b["free"]) for b in acc.get("balances", []) if b.get("asset") == flt["base"]), 0.0)
        qty = _round_down(min(float(p["qty"] or 0), have), flt["step"])
        if qty <= 0:
            return {"error": "لا توجد كمية حرة لبيعها (ربما ما زالت محجوزة في أمر). راجع المنصة."}
        o = self._req("POST", "/api/v3/order", {"symbol": sym, "side": "SELL", "type": "MARKET", "quantity": _fmt(qty),
                                                "newOrderRespType": "FULL"}, signed=True)
        if "_err" in o:
            return {"error": o["_err"]}
        done = float(o.get("executedQty", 0) or 0) or 1
        return {"ok": True, "price": float(o.get("cummulativeQuoteQty", 0) or 0) / done}

    def sync(self, positions: list[dict]) -> list[dict]:
        """Positions whose stop or target filled at the exchange: [{id, price}]."""
        out = []
        for p in positions:
            sym = INSTRUMENT_MAP[p["symbol"]].provider_symbol
            ol = self._req("GET", "/api/v3/orderList", {"origClientOrderId": (p["client_id"] or "")[:30] + "o"}, signed=True)
            if "_err" in ol or ol.get("listOrderStatus") != "ALL_DONE":
                continue
            filled = None
            for leg in ol.get("orders", []):
                od = self._req("GET", "/api/v3/order", {"symbol": sym, "orderId": leg["orderId"]}, signed=True)
                if od.get("status") == "FILLED" and float(od.get("executedQty", 0) or 0) > 0:
                    filled = float(od["cummulativeQuoteQty"]) / float(od["executedQty"])
                    break
            out.append({"id": p["id"], "price": filled} if filled and filled > 0 else {"id": p["id"], "price": None, "external": True})
            time.sleep(0.05)
        return out


class BybitConnector:
    """Bybit V5 (unified API), TESTNET only: https://api-testnet.bybit.com. Spot, buy side.
    Sign = HMAC-SHA256(secret, timestamp + api_key + recv_window + (query string | JSON body))."""
    BASE = "https://api-testnet.bybit.com"
    RECV = "10000"

    def __init__(self, a: dict, secret: dict, http=None):
        self.a = a
        self.key = secret.get("api_key", "")
        self.sec = secret.get("api_secret", "")
        self.http = http or httpx

    def _req(self, method: str, path: str, params: dict | None = None, signed: bool = False) -> dict:
        import json as _json
        params = {k: v for k, v in (params or {}).items() if v is not None}
        headers = {}
        body = None
        payload = urlencode(params) if method == "GET" else _json.dumps(params, separators=(",", ":"))
        if signed:
            if not self.key or not self.sec:
                return {"_err": "الحساب غير مربوط (لا مفاتيح)"}
            ts = str(int(clock.now() * 1000))
            sign = hmac.new(self.sec.encode(), (ts + self.key + self.RECV + payload).encode(), hashlib.sha256).hexdigest()
            headers = {"X-BAPI-API-KEY": self.key, "X-BAPI-TIMESTAMP": ts, "X-BAPI-RECV-WINDOW": self.RECV,
                       "X-BAPI-SIGN": sign, "Content-Type": "application/json"}
        if method != "GET":
            body = payload
        try:
            r = self.http.request(method, self.BASE + path, params=params if method == "GET" else None,
                                  content=body, headers=headers, timeout=15)
        except Exception as e:
            return {"_err": "لا اتصال بـ Bybit (" + type(e).__name__ + ")"}
        if r.status_code in (403, 429):
            return {"_err": "تجاوزنا حد الطلبات في Bybit، سنعيد لاحقاً"}
        try:
            data = r.json()
        except Exception:
            return {"_err": f"رد غير مفهوم من Bybit ({r.status_code})"}
        code = data.get("retCode", -1)
        if code != 0:
            if code in (10003, 10004, 10005, 33004):
                return {"_err": "المفتاح أو السر غير صحيح، أو صلاحياته غير كافية", "_code": code}
            if code == 10006:
                return {"_err": "تجاوزنا حد الطلبات في Bybit، سنعيد لاحقاً", "_code": code}
            return {"_err": "Bybit رفض الطلب: " + str(data.get("retMsg", ""))[:120], "_code": code}
        return data.get("result") or {}

    def verify(self) -> dict:
        info = self._req("GET", "/v5/user/query-api", signed=True)
        if "_err" in info:
            return {"error": info["_err"]}
        perms = info.get("permissions") or {}
        if "Withdraw" in str(perms.get("Wallet", [])):
            return {"error": "⛔ المفتاح فيه صلاحية سحب. أنشئ مفتاحاً بلا سحب."}
        w = self._req("GET", "/v5/account/wallet-balance", {"accountType": "UNIFIED"}, signed=True)
        if "_err" in w:
            return {"error": w["_err"]}
        coins = {}
        for acc in w.get("list", []):
            for c in acc.get("coin", []):
                v = float(c.get("walletBalance") or 0)
                if v > 0:
                    coins[c["coin"]] = v
        return {"ok": True, "balance": round(coins.get("USDT", 0.0), 2),
                "info": {"network": "testnet", "balances": dict(sorted(coins.items(), key=lambda kv: -kv[1])[:12]),
                         "read_only": bool(info.get("readOnly"))}}

    def _instrument(self, sym: str) -> dict:
        r = self._req("GET", "/v5/market/instruments-info", {"category": "spot", "symbol": sym})
        if "_err" in r or not r.get("list"):
            return {"_err": r.get("_err", "الرمز غير متاح في Bybit")}
        i = r["list"][0]
        if i.get("status") != "Trading":
            return {"_err": f"{sym} غير متاح للتداول الآن"}
        lot, pf = i.get("lotSizeFilter", {}), i.get("priceFilter", {})
        return {"step": float(lot.get("basePrecision") or 0), "min_qty": float(lot.get("minOrderQty") or 0),
                "min_amt": float(lot.get("minOrderAmt") or 0), "tick": float(pf.get("tickSize") or 0)}

    def place(self, sig: dict, size: dict, cid: str) -> dict:
        if sig["direction"] != 1:
            return {"error": "Spot لا يدعم البيع على المكشوف؛ إشارات البيع تُتابع فقط."}
        sym = INSTRUMENT_MAP[sig["symbol"]].provider_symbol
        flt = self._instrument(sym)
        if "_err" in flt:
            return {"error": flt["_err"]}
        t = self._req("GET", "/v5/market/tickers", {"category": "spot", "symbol": sym})
        if "_err" in t or not t.get("list"):
            return {"error": t.get("_err", "لا يوجد سعر")}
        ask = float(t["list"][0].get("ask1Price") or t["list"][0].get("lastPrice"))
        w = self._req("GET", "/v5/account/wallet-balance", {"accountType": "UNIFIED", "coin": "USDT"}, signed=True)
        if "_err" in w:
            return {"error": w["_err"]}
        free = sum(float(c.get("walletBalance") or 0) - float(c.get("locked") or 0)
                   for acc in w.get("list", []) for c in acc.get("coin", []) if c.get("coin") == "USDT")
        qty = _round_down(min(size["units"], free * 0.98 / ask), flt["step"])
        if qty < flt["min_qty"] or qty * ask < flt["min_amt"]:
            return {"error": f"الكمية صغيرة جداً أو الرصيد غير كافٍ ({_fmt(free)} USDT)."}
        if not (sig["stop"] < ask < sig["target"]):
            return {"error": "السعر الآن خارج نطاق الإشارة (تجاوز الوقف أو الهدف)."}
        tick = flt["tick"] or 0.00000001
        # a marketable LIMIT (IOC) so the stop and target ride on the same order (spot TP/SL needs a limit order)
        o = self._req("POST", "/v5/order/create", {
            "category": "spot", "symbol": sym, "side": "Buy", "orderType": "Limit", "timeInForce": "IOC",
            "qty": _fmt(qty), "price": _fmt(_round_down(ask * 1.002, tick)), "orderLinkId": cid[:36],
            "takeProfit": _fmt(_round_down(sig["target"], tick)), "stopLoss": _fmt(_round_down(sig["stop"], tick)),
            "tpOrderType": "Market", "slOrderType": "Market"}, signed=True)
        if "_err" in o:
            return {"error": o["_err"]}
        done = self._req("GET", "/v5/order/realtime", {"category": "spot", "symbol": sym, "orderLinkId": cid[:36]}, signed=True)
        rows = done.get("list") or [] if "_err" not in done else []
        filled = float(rows[0].get("cumExecQty") or 0) if rows else qty   # unknown -> trust the accepted order
        avg = float(rows[0].get("avgPrice") or 0) if rows else ask
        if rows and filled <= 0:
            return {"error": "لم يُنفَّذ الأمر (لا سيولة عند السعر). لم تُفتح صفقة."}
        return {"ok": True, "price": avg if avg > 0 else ask, "qty": filled, "ref": o.get("orderId"), "link": o.get("orderLinkId")}

    def close(self, p: dict) -> dict:
        sym = INSTRUMENT_MAP[p["symbol"]].provider_symbol
        self._req("POST", "/v5/order/cancel-all", {"category": "spot", "symbol": sym}, signed=True)
        flt = self._instrument(sym)
        if "_err" in flt:
            return {"error": flt["_err"]}
        base = sym[:-4] if sym.endswith("USDT") else sym
        w = self._req("GET", "/v5/account/wallet-balance", {"accountType": "UNIFIED", "coin": base}, signed=True)
        if "_err" in w:
            return {"error": "تعذّر قراءة الرصيد، لم أُغلق شيئاً: " + w["_err"]}
        have = sum(float(c.get("walletBalance") or 0) - float(c.get("locked") or 0)
                   for acc in w.get("list", []) for c in acc.get("coin", []) if c.get("coin") == base)
        qty = _round_down(min(float(p["qty"] or 0), have), flt["step"])
        if qty <= 0:
            return {"error": "لا توجد كمية حرة لبيعها. راجع المنصة."}
        o = self._req("POST", "/v5/order/create", {"category": "spot", "symbol": sym, "side": "Sell", "orderType": "Market",
                                                   "qty": _fmt(qty)}, signed=True)
        if "_err" in o:
            return {"error": o["_err"]}
        t = self._req("GET", "/v5/market/tickers", {"category": "spot", "symbol": sym})
        px = float(t["list"][0]["lastPrice"]) if "_err" not in t and t.get("list") else None
        return {"ok": True, "price": px}

    def sync(self, positions: list[dict]) -> list[dict]:
        out = []
        for p in positions:
            sym = INSTRUMENT_MAP[p["symbol"]].provider_symbol
            h = self._req("GET", "/v5/order/history", {"category": "spot", "symbol": sym, "limit": 50}, signed=True)
            if "_err" in h:
                continue
            for o in h.get("list", []):
                if o.get("side") == "Sell" and o.get("orderStatus") == "Filled" \
                        and float(o.get("createdTime", 0)) / 1000 > (p["opened_at"] or 0):
                    px = float(o.get("avgPrice") or 0)
                    if px > 0:
                        out.append({"id": p["id"], "price": px})
                    break
        return out


def for_account(a: dict, secret: dict):
    if a["broker"] == "paper":
        return PaperConnector(a, secret)
    if a["broker"] in ("binance", "binance_testnet"):
        return BinanceConnector(a, secret)
    if a["broker"] == "bybit_testnet":
        return BybitConnector(a, secret)

    class _Planned:
        def verify(self):
            return {"error": "هذه المنصة لم تُبنَ بعد"}

        def place(self, *_):
            return {"error": "هذه المنصة لم تُبنَ بعد"}

        def close(self, *_):
            return {"error": "هذه المنصة لم تُبنَ بعد"}

        def sync(self, *_):
            return []
    return _Planned()
