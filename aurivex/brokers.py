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
from statistics import median
from urllib.parse import urlencode

import httpx

from . import clock, config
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
        if r.status_code == 451:   # tested 2026-12-18: api.binance.com refuses GitHub's free runners (US location)
            return {"_err": "Binance يرفض الاتصال من خوادم السحابة المجانية (موقعها في أمريكا). تداول الكريبتو آلياً يتم عبر حساب MT5 "
                            "(Headway فيه البيتكوين وغيره)، أو من الكمبيوتر وهو يعمل.", "_code": 451}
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
            info["read_only"] = not trade   # trading key accepted; orders still wait for this person's real switch
            info["orders"] = "on" if (trade and self.a.get("real_ok")) else "waiting_real_switch" if trade else "read_only"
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
        if self.live and not config.live_trading():
            return {"error": config.LIVE_LOCK_MSG}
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


class MetaApiConnector:
    """MT5 (FxPro, Vantage, any MT5 broker) through MetaApi's cloud terminal: no MT5 on the PC.
    Docs: metaapi.cloud/docs/provisioning (create/deploy/read account) and /docs/client (REST trading).
    The MetaApi account id and region are kept in the account's info after the first verify."""
    PROV = "https://mt-provisioning-api-v1.agiliumtrade.agiliumtrade.ai"

    def __init__(self, a: dict, secret: dict, http=None):
        self.a = a
        self.live = a.get("mode") == "live"
        self.s = secret
        self.info = dict(a.get("info") or {})
        self.http = http or httpx

    def _client(self) -> str:
        return f"https://mt-client-api-v1.{self.info.get('region') or 'new-york'}.agiliumtrade.ai"

    LINKING = "⏳ MetaApi يجهّز حسابك (أول ربط قد يأخذ حتى 10 دقائق). سأعيد المحاولة وحدي كل 5 دقائق."

    def _req(self, method: str, url: str, body: dict | None = None, extra: dict | None = None, timeout: float = 60) -> dict:
        tok = self.s.get("metaapi_token", "")
        if not tok:
            return {"_err": "ضع رمز MetaApi (Token) في بيانات الربط"}
        h = {"auth-token": tok, "Content-Type": "application/json", **(extra or {})}
        try:
            r = self.http.request(method, url, json=body, headers=h, timeout=timeout)
        except Exception as e:
            if "Timeout" in type(e).__name__:
                return {"_pending": True, "_timeout": True}   # MetaApi is slow while it sets the account up: not a failure
            return {"_err": "لا اتصال بخدمة MetaApi (" + type(e).__name__ + ")"}
        if r.status_code in (401, 403):
            try:
                why = str((r.json() or {}).get("message", ""))[:160]
            except Exception:
                why = ""
            if "top up" in why.lower():
                return {"_err": "💳 MetaApi يطلب شحن رصيد في حسابك عندهم (Top up) قبل تشغيل حساب التداول. هذه خدمة مدفوعة، والقرار لك.",
                        "_billing": True}
            return {"_err": "MetaApi رفض الرمز (Token): انسخه كاملاً من app.metaapi.cloud ← API access ← «إنشاء رمز الوصول»"
                            + (f". رد الخدمة: {why}" if why else "")}
        if r.status_code == 429:
            return {"_err": "تجاوزنا حد الطلبات في MetaApi، سنعيد لاحقاً"}
        if r.status_code == 202:
            return {"_pending": True}
        if r.status_code == 204:
            return {}
        try:
            data = r.json()
        except Exception:
            return {"_err": f"رد غير مفهوم من MetaApi ({r.status_code})"}
        if r.status_code >= 400:
            return {"_err": "MetaApi: " + str((data or {}).get("message", r.status_code))[:160]}
        return data if isinstance(data, dict) else {"_list": data}

    def _ensure(self) -> dict:
        """Create the cloud MT5 account once, deploy it, return its state."""
        login, server = str(self.s.get("login", "")).strip(), str(self.s.get("server", "")).strip()
        if not self.info.get("metaapi_id"):
            # an earlier (timed-out) attempt may already have created it: reuse it instead of creating a second one
            lst = self._req("GET", self.PROV + "/users/current/accounts", timeout=60)
            if "رفض الرمز" in lst.get("_err", ""):
                return lst   # a bad token: say so now; any other hiccup here just means "create it"
            for acc in lst.get("_list", []):
                if str(acc.get("login")) == login and str(acc.get("server", "")).lower() == server.lower():
                    self.info["metaapi_id"] = acc.get("_id") or acc.get("id")
                    break
        if not self.info.get("metaapi_id"):
            body = {"login": login, "password": self.s.get("password", ""), "server": server, "platform": "mt5",
                    "magic": 20261212, "name": f"Aurivex {login}"}
            r = self._req("POST", self.PROV + "/users/current/accounts", body,
                          {"transaction-id": hashlib.md5(f"aurivex-{login}-{server}".encode()).hexdigest()}, timeout=180)
            if r.get("_pending"):
                return {"_err": self.LINKING, "_linking": True}
            if "_err" in r:
                return r
            self.info["metaapi_id"] = r.get("id") or r.get("_id")
        acc = self._req("GET", f"{self.PROV}/users/current/accounts/{self.info['metaapi_id']}")
        if "_err" in acc:
            return acc
        self.info["region"] = acc.get("region") or self.info.get("region")
        if acc.get("_pending"):
            return {"_err": self.LINKING, "_linking": True}
        if acc.get("state") not in ("DEPLOYED", "DEPLOYING"):
            dep = self._req("POST", f"{self.PROV}/users/current/accounts/{self.info['metaapi_id']}/deploy")
            if dep.get("_billing"):
                return dep    # a clear stop: no endless "linking" while MetaApi waits for payment
            return {"_err": self.LINKING, "_linking": True}
        if acc.get("connectionStatus") != "CONNECTED":
            if acc.get("state") == "DEPLOYED" and acc.get("connectionStatus") == "DISCONNECTED_FROM_BROKER":
                return {"_err": "MetaApi لا يستطيع الدخول لحسابك عند الوسيط: تأكد من رقم الحساب وكلمة المرور الرئيسية واسم السيرفر كما في رسالة الوسيط."}
            return {"_err": self.LINKING, "_linking": True}
        return acc

    def _acc_url(self) -> str:
        return f"{self._client()}/users/current/accounts/{self.info['metaapi_id']}"

    def verify(self) -> dict:
        st = self._ensure()
        if "_err" in st:
            return {"error": st["_err"], "info": self.info, "linking": bool(st.get("_linking"))}
        ai = self._req("GET", self._acc_url() + "/account-information")
        if "_err" in ai or ai.get("_pending"):
            return {"error": ai.get("_err") or self.LINKING, "info": self.info, "linking": not ai.get("_err")}
        self.info.update(network="mt5", broker=ai.get("broker"), server=self.s.get("server"), currency=ai.get("currency"),
                         equity=ai.get("equity"), margin=ai.get("margin"), free_margin=ai.get("freeMargin"),
                         leverage=ai.get("leverage"), balances={ai.get("currency") or "USD": ai.get("balance")})
        return {"ok": True, "balance": round(float(ai.get("balance") or 0), 2), "info": self.info}

    def place(self, sig: dict, size: dict, cid: str) -> dict:
        if self.live and not config.live_trading():
            return {"error": config.LIVE_LOCK_MSG}
        if self.live and not self.a.get("real_ok"):
            return {"error": "التداول الحقيقي مطفأ. هذا الحساب للقراءة فقط."}
        if not self.info.get("metaapi_id"):
            return {"error": "اضغط «تحقق» أولاً ليتصل الحساب"}
        sym = sig["symbol"] + str(self.s.get("suffix") or "").strip()
        plan = self.size_for(sym, sig, size)
        if "error" in plan:
            return plan
        lots = plan["lots"]
        body = {"actionType": "ORDER_TYPE_BUY" if sig["direction"] == 1 else "ORDER_TYPE_SELL", "symbol": sym, "volume": lots,
                "stopLoss": float(sig["stop"]), "takeProfit": float(sig["target"]), "comment": "Aurivex", "clientId": cid[:30]}
        r = self._req("POST", self._acc_url() + "/trade", body)
        if r.get("_pending") or ("_err" in r and "اتصال" in r["_err"]):
            found = self._position(cid)   # the order may have reached the broker: never lose track of it
            if found:
                return {"ok": True, "price": found.get("openPrice"), "qty": lots, "ref": found.get("id"), "lots": lots, "risk": plan["risk"]}
        if "_err" in r:
            return {"error": r["_err"] + (f" (الرمز {sym}: إذا كان اسمه عند وسيطك مختلفاً، اكتب اللاحقة في الربط)" if "symbol" in r["_err"].lower() else "")}
        if r.get("stringCode") not in ("TRADE_RETCODE_DONE", "TRADE_RETCODE_PLACED", "TRADE_RETCODE_DONE_PARTIAL"):
            return {"error": "الوسيط رفض الأمر: " + str(r.get("message") or r.get("stringCode"))[:120]}
        price = None
        pos = self._req("GET", self._acc_url() + "/positions")
        for p in pos.get("_list", []) if isinstance(pos, dict) else []:
            if p.get("clientId") == cid[:30]:
                price = p.get("openPrice")
        return {"ok": True, "price": price or sig["entry"], "qty": lots, "ref": r.get("positionId") or r.get("orderId"),
                "lots": lots, "risk": plan["risk"]}

    MAX_SPREAD_OF_STOP = 0.25     # spread may eat at most a quarter of the stop distance
    MAX_MIN_LOT_OVERRISK = 2.0    # the smallest lot may risk at most 2x what the settings allow

    def size_for(self, sym: str, sig: dict, size: dict) -> dict:
        """The account manager: lot from the broker's contract size and volume steps (cent accounts included),
        refuse when the spread is too wide or the smallest lot risks far too much."""
        spec = self._req("GET", self._acc_url() + f"/symbols/{sym}/specification")
        if "_err" in spec:
            return {"error": f"لم أجد الرمز {sym} عند الوسيط ({spec['_err']}). إن كان اسمه مختلفاً اكتب اللاحقة في الربط."}
        quote = self._req("GET", self._acc_url() + f"/symbols/{sym}/current-price")
        if "_err" in quote or not quote.get("ask") or not quote.get("bid"):
            return {"error": "لا يوجد سعر حي من الوسيط الآن (السوق مغلق؟). لا تنفيذ."}
        bid, ask = float(quote["bid"]), float(quote["ask"])
        price = ask if sig["direction"] == 1 else bid
        stop_dist = abs(price - float(sig["stop"]))
        if not (min(sig["stop"], sig["target"]) < price < max(sig["stop"], sig["target"])):
            return {"error": "السعر الآن خارج نطاق الإشارة (تجاوز الوقف أو الهدف)."}
        if stop_dist <= 0 or (ask - bid) > self.MAX_SPREAD_OF_STOP * stop_dist:
            return {"error": f"السبريد عالٍ الآن ({ask - bid:g}) مقارنة بالوقف ({stop_dist:g}). انتظرت فرصة أفضل."}
        contract = float(spec.get("contractSize") or 0) or 100000.0
        step = float(spec.get("volumeStep") or 0.01)
        vmin, vmax = float(spec.get("minVolume") or 0.01), float(spec.get("maxVolume") or 100)
        risk_amount = float(size["risk_amount"])              # in the account's own currency (USC on cent accounts)
        tick_size, tick_value = float(spec.get("tickSize") or 0), float(spec.get("tickValue") or 0)
        if tick_size > 0 and tick_value > 0:
            loss_per_lot = stop_dist / tick_size * tick_value  # the broker's own money per lot, account currency
        elif sym.upper().endswith("USD") or sym.upper().startswith("XAU") or sym.upper().startswith("XAG"):
            loss_per_lot = stop_dist * contract * (100 if str(self.info.get("currency", "")).upper() in ("USC", "USX", "CENT") else 1)
        else:
            return {"error": f"لا أستطيع حساب قيمة النقطة لـ {sym} بعملة حسابك بدقة؛ تجاوزت الصفقة بدل التخمين."}
        raw = risk_amount / loss_per_lot
        lots = min(vmax, _round_down(raw, step))
        if lots < vmin:
            if vmin * loss_per_lot > self.MAX_MIN_LOT_OVERRISK * risk_amount:
                return {"error": f"أصغر لوت ({vmin:g}) يخاطر بأكثر من ضعف نسبتك على هذا الوقف. تجاوزت الصفقة لحماية الحساب."}
            lots = vmin
        return {"lots": lots, "price": price, "spread": ask - bid, "contract": contract, "step": step, "vmin": vmin,
                "risk": round(lots * loss_per_lot, 2)}

    def manage(self, positions: list[dict]) -> list[str]:
        """Move the stop by itself: at TP1 (2R) stop to entry then close half; at 3R lock 2R. Each step once."""
        if not self.info.get("metaapi_id"):
            return []
        pos = self._req("GET", self._acc_url() + "/positions")
        if "_list" not in pos:
            return []
        live = {p.get("clientId"): p for p in pos["_list"]}
        notes = []
        for p in positions:
            mp = live.get((p.get("client_id") or "")[:30])
            if not mp or mp.get("currentPrice") is None:
                continue
            d, entry, r1 = p["direction"], float(mp.get("openPrice") or p["entry"]), abs(p["entry"] - p["stop"])
            if r1 <= 0:
                continue
            tol = 0.02 * r1
            moved = (float(mp["currentPrice"]) - entry) * d / r1
            sl = mp.get("stopLoss")
            behind = lambda level: sl is None or (float(sl) - level) * d < -tol
            if moved >= 2 and behind(entry):
                r = self._req("POST", self._acc_url() + "/trade", {"actionType": "POSITION_MODIFY", "positionId": mp["id"],
                                                                   "stopLoss": entry, "takeProfit": mp.get("takeProfit")})
                if "_err" in r:
                    continue
                sl = entry
                vol, step = float(mp.get("volume") or 0), float(self.info.get("steps", {}).get(p["symbol"], 0.01))
                half = _round_down(vol / 2, step)
                part = "" if half < step else ("أغلقت النصف و" if "_err" not in self._req(
                    "POST", self._acc_url() + "/trade", {"actionType": "POSITION_PARTIAL", "positionId": mp["id"], "volume": half}) else "")
                notes.append(f"{p['symbol']}: وصل TP1، {part}نقلت الوقف إلى الدخول (الباقي بلا خسارة).")
            if moved >= 3 and behind(entry + d * 2 * r1):
                r = self._req("POST", self._acc_url() + "/trade", {"actionType": "POSITION_MODIFY", "positionId": mp["id"],
                                                                   "stopLoss": entry + d * 2 * r1, "takeProfit": mp.get("takeProfit")})
                if "_err" not in r:
                    notes.append(f"{p['symbol']}: وصل 3R، نقلت الوقف ليحفظ ربح 2R.")
        return notes

    def _missing_long(self, p: dict) -> bool:
        """True once a position has been missing for 30 minutes (deal history can lag behind)."""
        seen = self.info.setdefault("missing", {})
        first = seen.setdefault(str(p["id"]), clock.now())
        return clock.now() - first > 1800

    def _position(self, cid: str) -> dict | None:
        pos = self._req("GET", self._acc_url() + "/positions")
        return next((p for p in pos["_list"] if p.get("clientId") == (cid or "")[:30]), None) if "_list" in pos else None

    def close(self, p: dict) -> dict:
        if self.live and not self.a.get("real_ok"):
            return {"error": "التداول الحقيقي مطفأ."}
        pos = self._position(p.get("client_id"))
        if not pos:
            return {"error": "لم أجد الصفقة في MT5 (ربما أُغلقت عند الوقف أو الهدف)."}
        r = self._req("POST", self._acc_url() + "/trade", {"actionType": "POSITION_CLOSE_ID", "positionId": pos["id"]})
        if "_err" in r:
            return {"error": r["_err"]}
        return {"ok": True, "price": pos.get("currentPrice")}

    def sync(self, positions: list[dict]) -> list[dict]:
        pos = self._req("GET", self._acc_url() + "/positions") if self.info.get("metaapi_id") else {"_err": "x"}
        if "_list" not in pos:
            return []
        open_ids = {p.get("clientId") for p in pos.get("_list", [])}
        out = []
        for p in positions:
            if (p.get("client_id") or "")[:30] not in open_ids:
                deals = self._req("GET", self._acc_url() + f"/history-deals/position/{p.get('broker_ref')}") if p.get("broker_ref") else {}
                exits = [d for d in deals.get("_list", []) if d.get("entryType") == "DEAL_ENTRY_OUT"] if isinstance(deals, dict) else []
                if exits:
                    out.append({"id": p["id"], "price": float(exits[-1]["price"])})
                elif clock.now() - float(p.get("opened_at") or 0) > 1800 and self._missing_long(p):
                    out.append({"id": p["id"], "price": None, "external": True})
        return out


class BrokerCopyConnector(PaperConnector):
    """Demo account that fills like the owner's broker: its contract sizes, lot steps, smallest lot and measured spread,
    through the same sizing code as the real account. Knows no login and has no way to reach the broker."""

    class _Specs:
        """Answers SPEC from state/broker-costs.json around the signal's price; every other command is refused."""
        sleep = staticmethod(lambda s: None)

        def __init__(self, spec: dict, price: float):
            self.spec, self.price = spec, price

        def call(self, cmd: str, *args) -> dict:
            if cmd != "SPEC":
                return {"_err": "demo copy: no broker commands"}
            spread = median([x[1] for x in self.spec["samples"]]) * self.price
            keys = ("contract", "tick_size", "tick_value", "step", "vmin", "vmax", "digits")
            return {"ok": "1", "bid": self.price, "ask": self.price + spread, **{k: self.spec.get(k) for k in keys}}

    def place(self, sig: dict, size: dict, cid: str) -> dict:
        from . import brokerscan, mt5file
        offer = (brokerscan.offered_open(brokerscan.state_dir()) or {}).get(sig["symbol"]) or {}
        if not offer.get("broker"):
            return {"error": "الوسيط لا يملك هذا الرمز. لم يُرسل الأمر."}
        if not offer.get("open"):
            return {"error": "سوق هذا الرمز مغلق الآن عند الوسيط. لم يُرسل الأمر."}
        spec = brokerscan.load_costs().get(sig["symbol"])
        if not spec or not spec.get("samples"):
            return {"error": "لا توجد مواصفات من الوسيط لهذا الرمز بعد. لم يُرسل الأمر."}
        sizer = mt5file.FileBridgeConnector({"mode": "live"}, {}, self._Specs(spec, float(sig["entry"])))   # live = the strict lot cap
        plan = sizer.size_for(offer["broker"], sig, size)
        if "error" in plan:
            return plan
        return {"ok": True, "price": plan["price"], "qty": plan["lots"], "lots": plan["lots"], "risk": plan["risk"], "ref": f"paper:{plan['spread']:.10f}"}


def for_account(a: dict, secret: dict):
    if a["broker"] == "paper":
        if (a.get("info") or {}).get("mirror"):
            return BrokerCopyConnector(a, secret)
        return PaperConnector(a, secret)
    if a["broker"] in ("binance", "binance_testnet"):
        return BinanceConnector(a, secret)
    if a["broker"] == "bybit_testnet":
        return BybitConnector(a, secret)
    if a["broker"] == "mt5_cloud":
        from . import mt5file
        if mt5file.bridge_dir():          # a real MT5 terminal + the Aurivex bridge EA run on this machine (free)
            return mt5file.FileBridgeConnector(a, secret)
        return MetaApiConnector(a, secret)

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
