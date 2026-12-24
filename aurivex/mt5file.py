"""MT5 through the Aurivex bridge EA (deploy/mt5-bridge/AurivexBridge.mq5) running inside a real MetaTrader 5
terminal on the same machine (a free GitHub Windows runner, or any Windows/Wine server). They talk through plain
files in the terminal's Common\\Files folder, so there is no MetaApi, no Python IPC and nothing to pay.

Same answers as MetaApiConnector: verify() / place() / size_for() / manage() / close() / sync(). Never raises.
Active only where AURIVEX_MT5_BRIDGE points at that Common\\Files folder.

Several accounts (any MT5 broker, prop firms too) run side by side: one terminal per account, and the EA keeps
each account in its own sub-folder Common\\Files\\aurivex\\<login>\\ (see aurivex/mt5fleet.py)."""
from __future__ import annotations

import os
import logging
import time
import uuid

from . import clock, config

STATUS, CMD, OUT = "aurivex_status.txt", "aurivex_cmd.txt", "aurivex_out.txt"
STARTED = "aurivex_started.txt"   # written by mt5fleet when it starts this account's terminal (epoch seconds)
OK_RETCODES = {10008, 10009, 10010}   # PLACED, DONE, DONE_PARTIAL

log = logging.getLogger("aurivex.mt5file")


def bridge_dir() -> str:
    return os.environ.get("AURIVEX_MT5_BRIDGE", "")


def folder_for(login, root: str | None = None) -> str:
    """The bridge folder of one account: Common\\Files\\aurivex\\<login> (new EA, one terminal per account), else the
    root folder (old EA, one terminal). The connector still checks the login written in the status before trading."""
    root = bridge_dir() if root is None else root
    login = "".join(ch for ch in str(login or "") if ch.isdigit())
    if root and login:
        sub = os.path.join(root, "aurivex", login)
        if os.path.exists(os.path.join(sub, STATUS)) or not os.path.exists(os.path.join(root, STATUS)):
            return sub
    return root


def who(login) -> str:
    """A short public tag for an account (file names in the public repo): never the login itself."""
    import hashlib
    return hashlib.sha256(("aurivex-acct:" + str(login or "").strip()).encode()).hexdigest()[:10]


def _kv(line: str) -> dict:
    out = {}
    for part in line.strip().split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k] = v
    return out


def _f(x, default=0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _px(v) -> str:
    """A price for the EA. Five decimals cut a coin like SHIB (0.0000085) to 0.00001: another stop, another target."""
    v = float(v)
    return f"{v:.5f}" if abs(v) >= 0.1 or v == 0 else f"{v:.10f}"


def _round_down(x: float, step: float) -> float:
    from .brokers import _round_down as rd
    return rd(x, step)


class FileBridge:
    """The file protocol only (kept apart so tests can point it at a temp folder and a fake EA)."""

    def __init__(self, folder: str, timeout: float = 25.0, sleep=time.sleep):
        self.dir, self.timeout, self.sleep = folder, timeout, sleep

    def _p(self, name: str) -> str:
        return os.path.join(self.dir, name)

    def status(self) -> dict:
        """{'account': {...}, 'positions': [...], 'age': seconds since the EA last wrote it}."""
        lines, age = [], 0.0
        for _ in range(5):     # the EA may be replacing the file right now
            try:
                with open(self._p(STATUS), encoding="latin-1") as fh:
                    lines = [ln for ln in fh.read().splitlines() if ln.strip()]
                age = time.time() - os.path.getmtime(self._p(STATUS))
            except OSError:
                lines = []
            if lines:
                break
            self.sleep(0.1)
        if not lines:
            return {}
        return {"account": _kv(lines[0]), "positions": [_kv(ln) for ln in lines[1:] if ln.startswith("pos=")], "age": age}

    def note(self) -> str:
        """Why mt5fleet could not start this account's terminal ('nobroker' / 'installfail'), or ''."""
        try:
            with open(self._p("aurivex_fleet_note.txt"), encoding="latin-1") as fh:
                return fh.read().strip()
        except OSError:
            return ""

    def started(self) -> float:
        """When mt5fleet last started this account's terminal (0 = unknown / not by the fleet)."""
        try:
            with open(self._p(STARTED), encoding="latin-1") as fh:
                return float(fh.read().strip() or 0)
        except (OSError, ValueError):
            return 0.0

    def call(self, cmd: str, *args) -> dict:
        """Send one command, wait for its reply. {'ok': '1', ...} or {'_err': '...'}."""
        rid = uuid.uuid4().hex[:12]
        line = ";".join([rid, cmd, *[str(a) for a in args]])
        if any(c in "\r\n" for c in line):
            return {"_err": "bad characters in command"}
        deadline = time.time() + self.timeout
        while os.path.exists(self._p(CMD)):          # the EA has not picked up the previous command yet
            if time.time() > deadline:
                self._withdraw()                     # its sender is gone: a terminal that wakes up later must not run it
                return {"_err": "الجسر لا يستجيب (MT5 متوقف؟)"}
            self.sleep(0.2)
        tmp = self._p(CMD + "." + rid)
        try:
            with open(tmp, "w", encoding="latin-1") as fh:
                fh.write(line + "\n")
            os.replace(tmp, self._p(CMD))
        except OSError:
            return {"_err": "مجلد الجسر غير موجود (MT5 لم يبدأ)"}
        prefix = rid + ";"
        while time.time() < deadline:
            try:
                with open(self._p(OUT), encoding="latin-1") as fh:
                    for ln in fh:
                        if ln.startswith(prefix) and ln.endswith("\n"):       # not a line the EA is still writing
                            return _kv(ln)
            except OSError:
                pass
            self.sleep(0.3)
        if self._withdraw(rid):
            return {"_err": "الجسر لا يستجيب (MT5 متوقف؟)"}         # never read by the EA, so nothing was done
        return {"_err": "لا رد من الجسر خلال المهلة", "_unknown": True}

    def _withdraw(self, rid: str = "") -> bool:
        """Take back a command the EA never read. An order left there would be sent, at another price, whenever MT5 wakes up."""
        try:
            if rid:
                with open(self._p(CMD), encoding="latin-1") as fh:
                    if not fh.read().startswith(rid + ";"):
                        return False
            os.remove(self._p(CMD))
            return True
        except OSError:
            return False

    def bars(self, symbol: str, minutes: int, count: int):
        """The broker's own closed candles (UTC, oldest first) with no delay, or None (old EA, no history yet, no answer)."""
        import pandas as pd
        r = self.call("BARS", symbol, minutes, count)
        if r.get("ok") != "1":
            return None
        try:
            df = pd.read_csv(self._p("aurivex_bars.txt"), header=None, names=["t", "open", "high", "low", "close"])
        except (OSError, ValueError):
            return None
        if len(df) != int(_f(r.get("count"))) or df.isna().any().any():
            return None
        gmt = _f(r.get("gmt"))
        shift = round((_f(r.get("server")) - gmt) / 1800) * 1800          # MT5 stamps candles in the server's time zone
        df.index = pd.to_datetime(df.pop("t") - shift, unit="s", utc=True).rename("time")
        return df[df.index + pd.Timedelta(minutes=minutes) <= pd.Timestamp(gmt, unit="s", tz="UTC")]


def _broker_map(login=None) -> dict | None:
    """The last CATALOG scan of this account's broker (state/broker-<who>.json, or state/broker.json for the main
    account), or None when there is none yet."""
    from . import brokerscan
    return brokerscan.offered_open(os.environ.get("AURIVEX_STATE_DIR") or "state", who(login) if login else None)


class FileBridgeConnector:
    """MT5 account through the bridge EA. Positions are found by their comment = Aurivex client id."""
    MAX_SPREAD_OF_STOP = 0.25
    MAX_MIN_LOT_OVERRISK = 2.0
    TICK_WAITS = 8
    MAX_SHIFT = 0.03        # futures feed vs broker price: more than this is not a normal futures premium
    MAX_PRICE_GAP = 0.015   # broker price vs signal price: a bigger gap means another contract/scale (e.g. SHIB x1000)
    STALE = 30          # seconds: an older status file means the terminal/EA is not running
    LOGIN_WAIT = 12 * 60  # a terminal that runs this long without logging in to its account: bad login data

    def __init__(self, a: dict, secret: dict, bridge: FileBridge | None = None):
        self.a = a
        self.live = a.get("mode") == "live"
        self.s = secret
        self.info = dict(a.get("info") or {})
        self.b = bridge or FileBridge(folder_for(secret.get("login")))

    # ------------------------------------------------------------------ helpers
    def _status(self) -> dict | None:
        st = self.b.status()
        if not st or st.get("age", 1e9) > self.STALE:
            return None
        acc = st["account"]
        if acc.get("login") in (None, "", "0"):
            return None
        if str(self.s.get("login", "")).strip() and acc.get("login") != str(self.s.get("login")).strip():
            return None          # the terminal is logged in to another account: never trade on it
        if acc.get("positions") and int(_f(acc["positions"])) != len(st["positions"]):
            return None          # a trade is missing from the list: do not take it for closed
        return st

    @staticmethod
    def _cid(cid: str) -> str:
        return (cid or "")[:30]

    def _find(self, cid: str, st: dict | None = None) -> dict | None:
        st = st or self._status()
        if not st:
            return None
        return next((p for p in st["positions"] if p.get("comment") == self._cid(cid)), None)

    def _sym(self, sig: dict) -> str:
        suffix = str(self.s.get("suffix") or "").strip()
        if not suffix:
            m = (_broker_map(self.s.get("login")) or {}).get(sig["symbol"]) or {}
            if m.get("broker"):
                return m["broker"]        # the broker's own name for it (from the CATALOG scan)
        return sig["symbol"] + suffix

    # ------------------------------------------------------------------ API
    def verify(self) -> dict:
        st = self._status()
        if not st:
            why = self.b.note()
            if why == "nobroker":
                return {"error": "السحابة لا تعرف منصة MT5 لهذا الوسيط بعد. افتح «تحديث بيانات الربط» والصق «رابط تحميل MT5 لويندوز» "
                                 "من موقع شركتك (الوسيط أو شركة التمويل)، فتُثبَّت منصتها في السحابة ويتصل الحساب وحده.", "info": self.info}
            if why == "installfail":
                return {"error": "تعذّر تثبيت منصة MT5 من رابط شركتك. تأكد أنه رابط تحميل مباشر لملف ‎.exe‎ لويندوز، ثم حدّث بيانات الربط.",
                        "info": self.info}
            started = self.b.started()
            if started and time.time() - started > self.LOGIN_WAIT:
                # this account's terminal has run for a while and never logged in: wrong number/password/server
                return {"error": "تعذّر دخول MT5 بهذا الحساب: تأكد من رقم الدخول وكلمة المرور (الرئيسية وليست كلمة المستثمر) "
                                 "واسم السيرفر كما في رسالة الوسيط، ثم اضغط «ربط» من جديد.", "info": self.info}
            return {"error": "⏳ السحابة تشغّل MT5 لهذا الحساب الآن (حتى 10 دقائق للحساب الجديد).", "info": self.info, "linking": True}
        acc = st["account"]
        if acc.get("connected") != "1":
            return {"error": "MT5 يعمل لكنه غير متصل بسيرفر الوسيط الآن.", "info": self.info, "linking": True}
        self.info.update(network="mt5", bridge="github", server=acc.get("server"), currency=acc.get("currency"),
                         equity=_f(acc.get("equity")), free_margin=_f(acc.get("margin_free")),
                         leverage=acc.get("leverage"), balances={acc.get("currency") or "USD": _f(acc.get("balance"))},
                         trade_allowed=acc.get("trade_allowed") == "1", hedging=acc.get("hedging") == "1")
        # owner's choice 2026-12-16: size trades on balance + broker bonus credit (the welcome bonus), not the deposit alone
        credit = max(0.0, _f(acc.get("credit")))
        self.info.update(credit=credit, sizing_base="balance+credit" if credit else "balance")
        return {"ok": True, "balance": round(_f(acc.get("balance")) + credit, 2), "info": self.info}

    def size_for(self, sym: str, sig: dict, size: dict) -> dict:
        spec = self.b.call("SPEC", sym)
        if spec.get("ok") != "1":
            return {"error": f"لم أجد الرمز {sym} عند الوسيط ({spec.get('_err') or spec.get('msg', '')}). إن كان اسمه مختلفاً اكتب اللاحقة في الربط."}
        bid, ask = _f(spec.get("bid")), _f(spec.get("ask"))
        for _ in range(self.TICK_WAITS):       # a symbol just added to Market Watch has no price for a moment
            if bid > 0 and ask > 0:
                break
            self.b.sleep(1.5)
            spec = self.b.call("SPEC", sym)
            bid, ask = _f(spec.get("bid")), _f(spec.get("ask"))
        if bid <= 0 or ask <= 0:
            return {"error": "لا يوجد سعر حي من الوسيط الآن (السوق مغلق؟). لا تنفيذ."}
        price = ask if sig["direction"] == 1 else bid
        stop_dist = abs(price - float(sig["stop"]))
        if not (min(sig["stop"], sig["target"]) < price < max(sig["stop"], sig["target"])):
            return {"error": "السعر الآن خارج نطاق الإشارة (تجاوز الوقف أو الهدف)."}
        ref = float(sig.get("entry") or 0)
        if ref > 0 and abs(price - ref) / ref > self.MAX_PRICE_GAP:
            return {"error": f"سعر {sym} عند الوسيط ({price:g}) يختلف عن سعر الإشارة ({ref:g}) بأكثر من "
                             f"{self.MAX_PRICE_GAP:.1%}. لم يُرسل الأمر."}
        if stop_dist <= 0 or (ask - bid) > self.MAX_SPREAD_OF_STOP * stop_dist:
            return {"error": f"السبريد عالٍ الآن ({ask - bid:g}) مقارنة بالوقف ({stop_dist:g}). انتظرت فرصة أفضل."}
        step, vmin, vmax = _f(spec.get("step"), 0.01) or 0.01, _f(spec.get("vmin"), 0.01) or 0.01, _f(spec.get("vmax"), 100) or 100
        tick_size, tick_value = _f(spec.get("tick_size")), _f(spec.get("tick_value"))
        if tick_size <= 0 or tick_value <= 0:
            return {"error": f"لا أستطيع حساب قيمة النقطة لـ {sym} بدقة؛ تجاوزت الصفقة بدل التخمين."}
        loss_per_lot = stop_dist / tick_size * tick_value      # the broker's own money per lot, account currency
        risk_amount = float(size["risk_amount"])
        lots = min(vmax, _round_down(risk_amount / loss_per_lot, step))
        if lots < vmin:
            if self.live:   # real money: the smallest lot may use up to the hard cap, never more
                from .accounts import LIVE_MAX_RISK_PCT
                rp = float(size.get("risk_pct") or LIVE_MAX_RISK_PCT)
                over = max(1.0, LIVE_MAX_RISK_PCT / rp) if rp > 0 else 1.0
            else:
                over = self.MAX_MIN_LOT_OVERRISK
            if vmin * loss_per_lot > over * risk_amount:
                return {"error": f"أصغر لوت ({vmin:g}) يخاطر بأكثر من الحد الأقصى (2%) على هذا الوقف. تجاوزت الصفقة لحماية الحساب."}
            lots = vmin
        return {"lots": lots, "price": price, "spread": ask - bid, "step": step, "vmin": vmin, "risk": round(lots * loss_per_lot, 2)}

    def _shift_to_broker(self, sym: str, sig: dict) -> dict:
        """The free feed quotes gold and the indices as futures, which trade away from the broker's price. Signals that ask for
        it (shift_to_broker) keep their distances to stop and target and are moved by the gap to the broker's price now."""
        spec = self.b.call("SPEC", sym)
        bid, ask = _f(spec.get("bid")), _f(spec.get("ask"))
        ref = _f((sig.get("ts") or {}).get("price_now"))      # the feed's price now, so a market that already left the entry still shows
        if not ref and sig.get("profile") not in ("scalp", "edge", "ts"):     # those enter at once, from their own feed's newest price
            from .data.providers import last_price
            ref = _f(last_price(config.INSTRUMENT_MAP[sig["symbol"]]))
        ref = ref or _f(sig.get("entry"))
        if bid <= 0 or ask <= 0 or ref <= 0:
            return {"error": "لا يوجد سعر حي من الوسيط الآن (السوق مغلق؟). لا تنفيذ."}
        gap = (bid + ask) / 2 - ref
        if abs(gap) / ref > self.MAX_SHIFT:
            return {"error": f"فرق السعر بين مصدر البيانات والوسيط كبير ({gap:+g}). لم يُرسل الأمر."}
        return {**sig, **{k: float(sig[k]) + gap for k in ("entry", "stop", "target", "tp1", "tp2", "invalidation") if sig.get(k) is not None}}

    def place(self, sig: dict, size: dict, cid: str) -> dict:
        if self.live and not config.live_trading():
            return {"error": config.LIVE_LOCK_MSG}
        if self.live and not self.a.get("real_ok"):
            return {"error": "التداول الحقيقي مطفأ. هذا الحساب للقراءة فقط."}
        st = self._status()
        if not st:
            return {"error": "MT5 السحابي غير متصل الآن. لم يُرسل الأمر."}
        if st["account"].get("trade_allowed") != "1":
            return {"error": "التداول الآلي غير مسموح في MT5 السحابي الآن. لم يُرسل الأمر."}
        mine = self._find(cid, st)
        if mine:      # sent before the server stopped, and the database was not saved: take it over, do not send again
            return self.taken_over(mine, sig)
        bm = _broker_map(self.s.get("login"))
        if bm is not None and sig["symbol"] in bm:
            if not bm[sig["symbol"]].get("broker"):
                return {"error": "الوسيط لا يملك هذا الرمز. لم يُرسل الأمر."}
            if not bm[sig["symbol"]].get("open"):
                return {"error": "سوق هذا الرمز مغلق الآن عند الوسيط. لم يُرسل الأمر."}
        sym = self._sym(sig)
        if sig.get("shift_to_broker"):
            sig = self._shift_to_broker(sym, sig)
            if "error" in sig:
                return sig
        levels = {"stop": float(sig["stop"]), "target": float(sig["target"])}      # what the broker really holds
        plan = self.size_for(sym, sig, size)
        if "error" in plan:
            return plan
        lots = plan["lots"]
        r = self.b.call("BUY" if sig["direction"] == 1 else "SELL", sym, f"{lots:g}", _px(sig["stop"]), _px(sig["target"]), self._cid(cid))
        if r.get("_unknown"):
            time.sleep(3)
            found = self._find(cid)    # the order may have reached the broker: never lose track of it
            if found:
                return {"ok": True, "price": _f(found.get("open")), "qty": lots, "ref": found.get("pos"), "lots": lots, "risk": plan["risk"], **levels}
            return {"error": "حالة الأمر غير معروفة. راجع MT5 قبل أي إعادة."}
        if "_err" in r:
            return {"error": r["_err"]}
        if r.get("ok") != "1" or int(_f(r.get("retcode"))) not in OK_RETCODES:
            return {"error": f"الوسيط رفض الأمر (رمز {r.get('retcode')})."}
        found = None
        for _ in range(6):
            found = self._find(cid)
            if found:
                break
            time.sleep(1)
        return {"ok": True, "price": _f(found.get("open")) if found else (_f(r.get("price")) or sig["entry"]), "qty": lots,
                "ref": (found or {}).get("pos") or r.get("ticket"), "lots": lots, "risk": plan["risk"], **levels}

    def taken_over(self, mp: dict, sig: dict | None = None) -> dict:
        """The numbers of a trade that is open at the broker but unknown here, as place() would have returned them."""
        entry, lots, sig = _f(mp.get("open")), _f(mp.get("volume")), sig or {}
        sl, tp = _f(mp.get("sl")) or _f(sig.get("stop")), _f(mp.get("tp")) or _f(sig.get("target"))
        spec = self.b.call("SPEC", mp.get("symbol"))
        tick, value = _f(spec.get("tick_size")), _f(spec.get("tick_value"))
        risk = round(max(0.0, (entry - sl) * (1 if mp.get("type") == "0" else -1)) / tick * value * lots, 2) if sl and tick > 0 else None
        return {"ok": True, "price": entry, "qty": lots, "lots": lots, "ref": mp.get("pos"), "stop": sl, "target": tp, "risk": risk, "taken_over": True}

    def strays(self, known: set[str]) -> list[dict]:
        """Trades with Aurivex's mark at the broker that the database does not hold as open."""
        st = self._status()
        names = {v["broker"]: k for k, v in (_broker_map(self.s.get("login")) or {}).items() if v.get("broker")}
        out = []
        for mp in (st or {}).get("positions", []):
            if (mp.get("comment") or "").startswith("AVX") and mp["comment"] not in known:
                sym = names.get(mp.get("symbol")) or (mp.get("symbol") if mp.get("symbol") in config.INSTRUMENT_MAP else None)
                if sym:
                    out.append({"cid": mp["comment"], "symbol": sym, "direction": 1 if mp.get("type") == "0" else -1, **self.taken_over(mp)})
        return out

    def manage(self, positions: list[dict]) -> list[str]:
        """At TP1 (2R, or the signal's own tp1_r) stop to entry + close half; then trail: every further R locks one R less."""
        st = self._status()
        if not st:
            return []
        live = {p.get("comment"): p for p in st["positions"]}
        notes = []
        for p in positions:
            mp = live.get(self._cid(p.get("client_id")))
            if not mp:
                continue
            d, entry, r1 = p["direction"], _f(mp.get("open")) or p["entry"], abs(p["entry"] - p["stop"])
            if r1 <= 0 or p.get("exits") == "levels":        # tested with its stop and target only
                continue
            tol = 0.02 * r1
            moved = (_f(mp.get("price")) - entry) * d / r1
            sl = _f(mp.get("sl")) or None
            tp = _f(mp.get("tp"))
            behind = lambda level: sl is None or (sl - level) * d < -tol
            if p.get("exits") == "levels+be":                 # tested with one move: the stop to the entry at +1R
                if moved >= 1 and behind(entry):
                    if self.b.call("MODIFY", mp["pos"], _px(entry), _px(tp)).get("ok") == "1":
                        notes.append(f"{p['symbol']}: وصل 1R، نقلت الوقف إلى الدخول (الباقي بلا خسارة).")
                    else:
                        log.warning("break-even move refused for %s", p["symbol"])
                continue
            if moved >= float(p.get("tp1_r") or 2) and behind(entry):
                r = self.b.call("MODIFY", mp["pos"], _px(entry), _px(tp))
                if r.get("ok") != "1":
                    log.warning("break-even move refused for %s: %s", p["symbol"], r.get("_err") or r.get("retcode"))
                    continue
                sl = entry
                vol = _f(mp.get("volume"))
                step = float(self.info.get("steps", {}).get(p["symbol"], 0.01))
                half = _round_down(vol / 2, step)
                part = ""
                if half >= step and self.b.call("PARTIAL", mp["pos"], f"{half:g}").get("ok") == "1":
                    part = "أغلقت النصف و"
                notes.append(f"{p['symbol']}: وصل TP1، {part}نقلت الوقف إلى الدخول (الباقي بلا خسارة).")
            n = int(moved)          # dynamic trailing: at 3R lock 2R, at 4R lock 3R, ... (stops only move forward)
            if n >= 3 and behind(entry + d * (n - 1) * r1):
                r = self.b.call("MODIFY", mp["pos"], _px(entry + d * (n - 1) * r1), _px(tp))
                if r.get("ok") == "1":
                    notes.append(f"{p['symbol']}: وصل {n}R، نقلت الوقف ليحفظ ربح {n - 1}R.")
                else:
                    log.warning("trail move refused for %s: %s", p["symbol"], r.get("_err") or r.get("retcode"))
        return notes

    def close(self, p: dict) -> dict:
        if self.live and not self.a.get("real_ok"):
            return {"error": "التداول الحقيقي مطفأ."}
        pos = self._find(p.get("client_id"))
        if not pos:
            return {"error": "لم أجد الصفقة في MT5 (ربما أُغلقت عند الوقف أو الهدف)."}
        r = self.b.call("CLOSE", pos["pos"])
        if r.get("ok") != "1":
            return {"error": r.get("_err") or f"لم تُغلق (رمز {r.get('retcode')})."}
        return {"ok": True, "price": _f(r.get("price")) or _f(pos.get("price"))}

    def sync(self, positions: list[dict]) -> list[dict]:
        st = self._status()
        if not st:
            return []
        open_ids = {p.get("comment") for p in st["positions"]}
        out = []
        for p in positions:
            if self._cid(p.get("client_id")) in open_ids:
                continue
            exit_ = self.b.call("DEAL", p["broker_ref"]) if p.get("broker_ref") else {}
            if exit_.get("ok") == "1" and _f(exit_.get("price")) > 0:
                out.append({"id": p["id"], "price": _f(exit_.get("price")), "profit": _f(exit_.get("profit")) if exit_.get("profit") else None})
            elif clock.now() - float(p.get("opened_at") or 0) > 1800 and self._missing_long(p):
                out.append({"id": p["id"], "price": None, "external": True})
        return out

    def _missing_long(self, p: dict) -> bool:
        """No trace of it at the broker for half an hour. Remembered in the database: this object lives for one round only."""
        from . import db
        key = f"missing:{p['id']}"
        first = db.kv_get(key, 0)
        if not first:
            db.kv_set(key, clock.now())
        return bool(first) and clock.now() - first > 1800


def selftest(folder: str) -> int:
    """Read-only check of a running bridge: PING + one SPEC + symbol names. Never trades. Prints no secrets."""
    b = FileBridge(folder, timeout=30)
    st = b.status()
    acc = st.get("account", {}) if st else {}
    print(f"status file: {'yes' if st else 'no'} age={int(st.get('age', -1)) if st else '-'}s "
          f"logged_in={'yes' if acc.get('login') not in (None, '', '0') else 'no'} connected={acc.get('connected')} "
          f"trade_allowed={acc.get('trade_allowed')} currency={acc.get('currency')} positions={acc.get('positions')}", flush=True)
    ping = b.call("PING")
    print(f"PING -> {ping}", flush=True)
    for text in ("XAU", "EURUSD", "BTC"):
        r = b.call("SYMBOLS", text)
        print(f"SYMBOLS {text} -> {r.get('names', r)}", flush=True)
    names = (b.call("SYMBOLS", "XAUUSD").get("names") or "XAUUSD").split(",")
    spec = b.call("SPEC", names[0])
    print(f"SPEC {names[0]} -> " + ";".join(f"{k}={v}" for k, v in spec.items() if k not in ("bid", "ask")), flush=True)
    return 0 if ping.get("ok") == "1" else 1


if __name__ == "__main__":
    import sys
    sys.exit(selftest(sys.argv[1] if len(sys.argv) > 1 else bridge_dir()))
