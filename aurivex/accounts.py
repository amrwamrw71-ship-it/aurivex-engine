"""Linked trading accounts (one dashboard for Forex, metals, crypto, meme and prop accounts).

Every account belongs to one user (the owner or his friend) and has:
  market   forex | metal | crypto | meme | prop
  broker   a key of BROKERS (what Aurivex can really talk to, with an honest status)
  mode     paper | testnet | demo | live      (live never executes: real trading stays OFF, D-016)
  switches signals_on (send it signals) and auto_on (let the executor place DEMO orders on it)
  risk     risk_pct, max_open, daily_loss_pct
  prop     strict rules for prop-firm accounts (see prop_check)

Secrets (API keys) are encrypted with the local vault key before they touch the database, are never
returned by the API, and never leave this machine except inside the already-encrypted state files.

The executor (execute) is all-or-nothing: if anything it needs cannot be verified (balance, price,
rules, market match), the order is NOT sent and the reason is logged. Every order carries a client id
derived from (account, signal), and the log has a UNIQUE index on it, so the same signal can never be
sent twice to the same account, even after a restart.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import sqlite3
import time
from dataclasses import replace

from . import clock, config, db, risk, riskengine
from .config import INSTRUMENT_MAP

log = logging.getLogger("aurivex.accounts")

SCHEMA = """
CREATE TABLE IF NOT EXISTS broker_accounts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, name TEXT NOT NULL,
  market TEXT NOT NULL, broker TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new',
  signals_on INTEGER NOT NULL DEFAULT 1, auto_on INTEGER NOT NULL DEFAULT 0,
  risk TEXT NOT NULL, prop TEXT NOT NULL, secret TEXT, info TEXT,
  balance REAL, start_balance REAL, created_at REAL NOT NULL, verified_at REAL, error TEXT);
CREATE TABLE IF NOT EXISTS account_positions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, account_id INTEGER NOT NULL, signal_id TEXT, client_id TEXT,
  symbol TEXT, direction INTEGER, entry REAL, stop REAL, target REAL, qty REAL, lots REAL,
  risk_amount REAL, status TEXT, opened_at REAL, closed_at REAL, exit_price REAL, pnl REAL, r REAL,
  broker_ref TEXT);
CREATE INDEX IF NOT EXISTS ix_pos_acc ON account_positions(account_id, status);
CREATE TABLE IF NOT EXISTS exec_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, account_id INTEGER, ts REAL, kind TEXT, signal_id TEXT,
  client_id TEXT, ok INTEGER, message TEXT, detail TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS ux_exec_client ON exec_log(client_id) WHERE kind='order';
CREATE INDEX IF NOT EXISTS ix_exec_acc ON exec_log(account_id, ts);
"""

MARKETS = {"all": "كل الأسواق", "forex": "الفوركس", "metal": "الذهب والمعادن", "crypto": "الكريبتو", "meme": "عملات الميم", "prop": "حساب Prop Firm"}
# which instrument classes each account market may receive
MARKET_CLASSES = {"all": {"forex", "metal", "index", "commodity", "crypto", "meme", "stock", "etf"}, "forex": {"forex"}, "metal": {"metal"}, "crypto": {"crypto"}, "meme": {"meme"},
                  "prop": {"forex", "metal", "index", "commodity"}}

# status: ready = tested here and works · beta = built and tested against the documented API, waiting for a check
#         with the owner's own testnet keys · read = can verify and read balances only · planned = not built yet
#         blocked = will not be built (unsafe or impossible for this user)
BROKERS = {
    "paper": {"name": "حساب تجريبي داخلي (Aurivex)", "markets": ["all", "forex", "metal", "crypto", "meme", "prop"], "classes": None, "modes": ["paper"], "status": "ready",
              "needs": [], "note": "يحاكي الصفقات داخل التطبيق بنفس قواعد السجل المختوم. لا يحتاج أي مفتاح."},
    "binance_testnet": {"name": "Binance Spot Testnet (أموال وهمية)", "hidden": True, "markets": ["crypto", "meme"], "modes": ["testnet"],
                        "status": "beta", "needs": ["api_key", "api_secret"],
                        "note": "مفاتيح من testnet.binance.vision. أوامر حقيقية على شبكة اختبار بأموال وهمية. Spot فقط: شراء ثم بيع، بلا بيع على المكشوف."},
    "binance": {"name": "Binance (حسابك الحقيقي: كريبتو وميم)", "markets": ["all", "crypto", "meme"], "classes": {"crypto", "meme"},
                "modes": ["live"], "status": "read",
                "needs": ["api_key", "api_secret"],
                "note": "قراءة فقط بشكل افتراضي. يُرفض أي مفتاح فيه صلاحية سحب دائماً. التنفيذ الحقيقي فقط إذا فعّل صاحب الحساب «التداول الحقيقي» بنفسه. "
                        "تنبيه: Binance يرفض خوادم السحابة المجانية (أمريكا)، فيعمل فقط والكمبيوتر يعمل. للكريبتو 24/7 استخدم حساب MT5."},
    "bybit_testnet": {"name": "Bybit Testnet (أموال وهمية)", "hidden": True, "markets": ["crypto", "meme"], "modes": ["testnet"], "status": "beta",
                      "needs": ["api_key", "api_secret"],
                      "note": "مفاتيح من testnet.bybit.com (واجهة V5). Spot شراء فقط، والوقف والهدف على نفس الأمر."},
    "fxpro_ctrader": {"name": "FxPro cTrader (ديمو)", "hidden": True, "markets": ["forex", "metal", "prop"], "modes": ["demo"], "status": "planned",
                      "needs": ["client_id", "client_secret", "account_id"],
                      "note": "يحتاج تسجيل تطبيق في cTrader Open API (مجاني) وموافقة OAuth. يعمل من السحابة بعد ذلك."},
    "mt5_cloud": {"name": "MetaTrader 5: أي وسيط أو حساب ممول (Headway، FTMO، FundedNext...)", "markets": ["all", "forex", "metal", "crypto", "prop"],
                  "classes": {"forex", "metal", "index", "commodity", "crypto", "meme", "stock"}, "modes": ["live", "demo"],
                  "status": "beta", "needs": ["login", "password", "server"], "optional": ["installer", "suffix", "metaapi_token"],
                  "note": "يعمل من السحابة مجاناً بلا كمبيوتر: لكل حساب منصة MT5 خاصة به على خادم GitHub مع جسر Aurivex. "
                          "اكتب رقم الدخول وكلمة المرور الرئيسية (ليست كلمة المستثمر) واسم السيرفر كما في رسالة الوسيط أو شركة التمويل. "
                          "خلال 5 إلى 15 دقيقة يصلك «متصل ✅» ويبدأ التداول عليه إن فعّلت التنفيذ التلقائي. "
                          "للحساب الممول اختر السوق «حساب Prop Firm» لتعمل قواعد الحماية الصارمة. "
                          "جاهز مباشرة: Headway، Exness، IC Markets، XM، Tradeview، FundedNext. لغيرها الصق «رابط تحميل MT5 لويندوز» من موقع الشركة."},
    "mt5": {"name": "MetaTrader 5 على الكمبيوتر (FxPro / Vantage ديمو)", "hidden": True, "markets": ["forex", "metal", "prop"], "modes": ["demo"], "status": "planned",
            "needs": ["login", "password", "server"],
            "note": "مكتبة MT5 الرسمية تعمل على ويندوز فقط ومع برنامج MT5 مفتوح، أي من الكمبيوتر وليس من السحابة."},
    "dex_wallet": {"name": "محفظة / منصة لامركزية (DEX)", "markets": ["meme"], "modes": ["live"], "status": "blocked",
                   "needs": [], "note": "غير مفعّل عمداً: يحتاج مفتاح محفظة خاصاً، ولا نحفظه في التطبيق ولا في GitHub. الرصد فقط."},
}

PROP_RANGES = {"daily_loss_pct": (0.5, 10), "max_loss_pct": (1, 20), "max_lots": (0.01, 50), "max_open": (1, 10),
               "news_block_min": (0, 240), "risk_cap_pct": (0.1, 2)}
DEFAULT_RISK = {"risk_pct": 1.0, "max_open": 3, "daily_loss_pct": 3.0, "min_quality": 0,
                "min_grade": "B", "min_wr": 0.45, "allow_scalp": False, "cooldown_h": 12, "min_reach": 0.10}
GRADE_RANK = {"A": 3, "B": 2, "C": 1, "X": 0}
SCALP_TFS = {"1m", "5m", "15m", "30m"}
DEFAULT_PROP = {"enabled": False, "daily_loss_pct": 5.0, "max_loss_pct": 10.0, "max_lots": 5.0, "max_open": 3,
                "news_block_min": 30, "no_weekend": True, "risk_cap_pct": 1.0}
EXECUTABLE_MODES = {"paper", "testnet", "demo"}   # "live" executes ONLY if that person switched real trading on
LIVE_CAPABLE = {"binance", "mt5_cloud"}                          # real connectors that can place real orders
REAL_PHRASE = "أفعل التداول الحقيقي على مسؤوليتي"
# the owner's plan of three trades a day (daily3.py) opens on top of the 3 (owner in writing, 2026-12-24: "even if three trades
# are open"): one place per slot, each with room for the 2% cap of one trade. Everything else keeps the old limits.
PLAN_PLACES = 3
PLAN_MSG = "خطة الثلاث صفقات تعمل على حسابات صاحبها فقط."
LIVE_MAX_RISK_PCT, LIVE_MAX_OPEN = 2.0, 3           # hard caps for real money (owner raised 1% -> 2% in writing, 2026-12-14)


# ------------------------------------------------------------------ the per-person real-trading switch
def real_status(user_id: int) -> dict:
    st = db.kv_get(f"real_trading:{user_id}", {}) or {}
    rows = db.q("SELECT r_result FROM signals WHERE status!='ACTIVE' AND r_result IS NOT NULL")
    n = len(rows)
    exp = round(sum(r["r_result"] for r in rows) / n, 3) if n else 0.0
    return {"enabled": bool(st.get("enabled")), "since": st.get("since"), "phrase": REAL_PHRASE,
            "track": {"closed": n, "expectancy_r": exp, "bar_closed": 100, "bar_met": n >= 100 and exp > 0},
            "caps": {"risk_pct": LIVE_MAX_RISK_PCT, "max_open": LIVE_MAX_OPEN}}


def set_real(user_id: int, enabled: bool, phrase: str = "") -> dict:
    """Off is always allowed. On needs the exact sentence typed by the person himself."""
    if enabled and phrase.strip() != REAL_PHRASE:
        return {"error": f"لتفعيل التداول الحقيقي اكتب الجملة كما هي: «{REAL_PHRASE}»"}
    db.kv_set(f"real_trading:{user_id}", {"enabled": bool(enabled), "since": clock.now() if enabled else None})
    if not enabled:   # switching off stops every real account of this person at once
        with db.tx() as c:
            c.execute("UPDATE broker_accounts SET auto_on=0 WHERE user_id=? AND mode='live'", (user_id,))
    for r in db.q("SELECT id FROM broker_accounts WHERE user_id=?", (user_id,)):
        _log(r["id"], "real", None, True, "🔴 فُعّل التداول الحقيقي لهذا الشخص" if enabled else "⚪ أُوقف التداول الحقيقي")
    return real_status(user_id)


def executes_here() -> bool:
    """Cloud first: with the cloud as the one 24/7 engine, ONLY the cloud places orders, so the laptop and
    the cloud can never both send the same order. Without the cloud, the laptop executes."""
    from .cloudsync import CLOUD_PRIMARY
    return (not CLOUD_PRIMARY) or bool(os.environ.get("AURIVEX_STATE_DIR")) or bool(os.environ.get("AURIVEX_EXECUTE_HERE"))


def init() -> None:
    with db.tx() as c:
        c.executescript(SCHEMA)


# ------------------------------------------------------------------ secrets
def _seal(obj: dict) -> str:
    from .vault import _f
    return _f().encrypt(json.dumps(obj).encode()).decode()


def _open(tok: str | None) -> dict:
    if not tok:
        return {}
    try:
        from .vault import _f
        return json.loads(_f().decrypt(tok.encode()))
    except Exception:
        log.warning("account secret could not be opened (wrong key or damaged)", exc_info=True)
        return {}


# ------------------------------------------------------------------ CRUD
def _row(a: dict | None) -> dict | None:
    if not a:
        return None
    a = dict(a)
    a["risk"] = {**DEFAULT_RISK, **json.loads(a["risk"] or "{}")}
    a["prop"] = {**DEFAULT_PROP, **json.loads(a["prop"] or "{}")}
    a["info"] = json.loads(a["info"] or "{}")
    a["linked"] = bool(a.get("secret")) or not BROKERS.get(a["broker"], {}).get("needs")
    a.pop("secret", None)
    a["signals_on"], a["auto_on"] = bool(a["signals_on"]), bool(a["auto_on"])
    a["broker_info"] = {k: v for k, v in BROKERS.get(a["broker"], {}).items() if k in ("name", "status", "note")}
    a["market_ar"] = MARKETS.get(a["market"], a["market"])
    return a


def get(acc_id: int, user_id: int | None = None) -> dict | None:
    init()
    sql, args = "SELECT * FROM broker_accounts WHERE id=?", (acc_id,)
    if user_id is not None:
        sql, args = sql + " AND user_id=?", (acc_id, user_id)
    return _row(db.q1(sql, args))


def list_for(user_id: int | None = None) -> list[dict]:
    init()
    rows = db.q("SELECT * FROM broker_accounts" + (" WHERE user_id=?" if user_id is not None else "") + " ORDER BY id",
                (user_id,) if user_id is not None else ())
    out = []
    for r in rows:
        a = _row(r)
        a["open_positions"] = db.q1("SELECT COUNT(*) n FROM account_positions WHERE account_id=? AND status='OPEN'", (a["id"],))["n"]
        a["day_pnl"] = round(_day_pnl(a["id"]), 2)
        out.append(a)
    return out


def _keys(b: dict, secret: dict) -> dict:
    """The needed keys, plus the optional ones the person actually filled (e.g. MT5 symbol suffix)."""
    out = {k: _clip(k, secret.get(k, "")) for k in b["needs"]}
    for k in b.get("optional", []):
        v = _clip(k, secret.get(k, "") or "")
        if v and (k != "installer" or (v.startswith("https://") and " " not in v)):
            out[k] = v
    return out


def _risk_like(user_id: int, broker: str) -> str:
    """A new real-broker account starts with the risk settings of this person's own trading account (so a second or a
    funded account trades the same way at once). Hard caps still apply on top (LIVE_MAX_RISK_PCT, prop rules)."""
    if broker != "paper":
        r = db.q1("SELECT risk FROM broker_accounts WHERE user_id=? AND broker!='paper' AND auto_on=1 ORDER BY id LIMIT 1", (user_id,))
        if r and r["risk"]:
            try:
                return json.dumps({**DEFAULT_RISK, **json.loads(r["risk"])})
            except (TypeError, ValueError):
                pass
    return json.dumps(DEFAULT_RISK)


def want_auto(acc_id: int, on: bool = True) -> None:
    """Remember that the person asked for automatic trading on this account: it is switched on by itself as soon as
    the account is connected (verify), if nothing blocks it (_auto_blocker)."""
    db.kv_set(f"auto_wanted:{acc_id}", bool(on))


def create(user_id: int, name: str, market: str, broker: str, mode: str | None = None,
           balance: float | None = None, secret: dict | None = None) -> dict:
    init()
    if market not in MARKETS:
        return {"error": "اختر السوق: فوركس، ذهب ومعادن، كريبتو، ميم، أو Prop"}
    b = BROKERS.get(broker)
    if not b:
        return {"error": "منصة غير معروفة"}
    if market not in b["markets"]:
        return {"error": f"{b['name']} لا يدعم سوق {MARKETS[market]}"}
    if b["status"] == "blocked":
        return {"error": b["note"]}
    mode = mode or b["modes"][0]
    if mode not in b["modes"]:
        return {"error": "نوع الحساب غير متاح لهذه المنصة"}
    if secret:
        secret = _keys(b, secret)
    prop = dict(DEFAULT_PROP, enabled=(market == "prop"))
    try:
        bal = float(balance) if balance else (10_000.0 if broker == "paper" else None)
    except (TypeError, ValueError):
        bal = None
    if bal is not None and (not math.isfinite(bal) or bal < 10 or bal > 1e9):
        return {"error": "الرصيد غير صحيح"}
    with db.tx() as c:
        cur = c.execute("INSERT INTO broker_accounts(user_id,name,market,broker,mode,status,signals_on,auto_on,risk,prop,secret,"
                        "info,balance,start_balance,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (user_id, name.strip()[:40] or b["name"], market, broker, mode,
                         "ready" if broker == "paper" else "new", 1, 0, _risk_like(user_id, broker), json.dumps(prop),
                         _seal(secret) if secret else None, "{}", bal, bal, clock.now()))
    acc_id = cur.lastrowid
    _log(acc_id, "account", None, True, "أُضيف الحساب")
    return get(acc_id)


def update(acc_id: int, user_id: int, **changes) -> dict:
    a = get(acc_id, user_id)
    if not a:
        return {"error": "الحساب غير موجود"}
    sets, args = [], []
    if "name" in changes and changes["name"]:
        sets.append("name=?"); args.append(str(changes["name"])[:40])
    for k in ("signals_on", "auto_on"):
        if k in changes and changes[k] is not None:
            if k == "auto_on" and changes[k]:
                why = _auto_blocker(a)
                if why:
                    return {"error": why}
                if db.kv_get(f"risk_halt:{acc_id}", ""):      # the person restarts the account after a drawdown stop
                    db.kv_set(f"risk_halt:{acc_id}", "")
                    db.kv_set(f"risk_since:{acc_id}", clock.now())
            sets.append(f"{k}=?"); args.append(1 if changes[k] else 0)
    if changes.get("risk"):
        try:
            vals = {k: float(v) for k, v in changes["risk"].items()
                    if k in DEFAULT_RISK and not isinstance(DEFAULT_RISK[k], (str, bool))}
        except (TypeError, ValueError):
            return {"error": "قيمة غير صحيحة في إعدادات المخاطرة"}
        if not all(math.isfinite(v) for v in vals.values()):
            return {"error": "قيمة غير صحيحة في إعدادات المخاطرة"}
        vals = {k: v for k, v in vals.items() if not isinstance(DEFAULT_RISK.get(k), (str, bool))}
        for k in ("min_grade", "allow_scalp"):
            if k in changes["risk"]:
                v = changes["risk"][k]
                vals[k] = (str(v).upper()[:1] if str(v).upper()[:1] in GRADE_RANK else "B") if k == "min_grade" else v in (True, 1, "1", "true")
        r = {**a["risk"], **vals}
        r["min_quality"] = max(0.0, min(100.0, r["min_quality"]))
        r["risk_pct"] = max(0.1, min(3.0, r["risk_pct"]))
        r["max_open"] = int(max(1, min(10, r["max_open"])))
        r["daily_loss_pct"] = max(0.5, min(10.0, r["daily_loss_pct"]))
        sets.append("risk=?"); args.append(json.dumps(r))
    if changes.get("prop"):
        p = {**a["prop"]}
        for k, v in changes["prop"].items():
            if k not in DEFAULT_PROP:
                continue
            if isinstance(DEFAULT_PROP[k], bool):
                p[k] = v in (True, 1, "1", "true", "True")
                continue
            try:
                v = float(v)
            except (TypeError, ValueError):
                return {"error": "قيمة غير صحيحة في قواعد Prop"}
            if not math.isfinite(v):
                return {"error": "قيمة غير صحيحة في قواعد Prop"}
            lo, hi = PROP_RANGES[k]
            p[k] = max(lo, min(hi, v))
        if a["market"] == "prop":
            p["enabled"] = True   # a prop account always keeps its rules
        sets.append("prop=?"); args.append(json.dumps(p))
    if changes.get("balance") and a["broker"] == "paper":
        try:
            bal = float(changes["balance"])
        except (TypeError, ValueError):
            return {"error": "الرصيد غير صحيح"}
        if not math.isfinite(bal) or bal < 10 or bal > 1e9:
            return {"error": "الرصيد غير صحيح"}
        sets += ["balance=?", "start_balance=?"]; args += [bal] * 2
    if not sets:
        return a
    with db.tx() as c:
        c.execute(f"UPDATE broker_accounts SET {', '.join(sets)} WHERE id=?", (*args, acc_id))
    _log(acc_id, "settings", None, True, "عُدّلت الإعدادات", {k: v for k, v in changes.items() if k != "secret"})
    return get(acc_id)


def _clip(key: str, value) -> str:
    """Trim pasted credentials. Tokens (MetaApi JWT) are long: never cut them (a cut token = 'invalid token')."""
    v = "".join(str(value or "").split()) if key.endswith("token") else str(value or "").strip()
    return v[:8192] if key.endswith("token") else v[:256]


def link(acc_id: int, user_id: int, secret: dict) -> dict:
    a = get(acc_id, user_id)
    if not a:
        return {"error": "الحساب غير موجود"}
    need = BROKERS[a["broker"]]["needs"]
    miss = [k for k in need if not str(secret.get(k, "")).strip()]
    if miss:
        return {"error": "ناقص: " + "، ".join(miss)}
    clean = _keys(BROKERS[a["broker"]], secret)
    with db.tx() as c:
        c.execute("UPDATE broker_accounts SET secret=?, status='new', error=NULL WHERE id=?", (_seal(clean), acc_id))
    _log(acc_id, "link", None, True, "حُفظت بيانات الربط (مشفرة)")
    return verify(acc_id)


def unlink(acc_id: int, user_id: int) -> dict:
    a = get(acc_id, user_id)
    if not a:
        return {"error": "الحساب غير موجود"}
    with db.tx() as c:
        c.execute("UPDATE broker_accounts SET secret=NULL, auto_on=0, status='unlinked' WHERE id=?", (acc_id,))
    _log(acc_id, "unlink", None, True, "فُك الربط وحُذفت المفاتيح")
    return get(acc_id)


def delete(acc_id: int, user_id: int) -> dict:
    a = get(acc_id, user_id)
    if not a:
        return {"error": "الحساب غير موجود"}
    with db.tx() as c:
        c.execute("UPDATE account_positions SET status=?, closed_at=? WHERE account_id=? AND status='OPEN'",
                  ("CLOSED_DELETED" if a["broker"] == "paper" else "DETACHED", clock.now(), acc_id))
        c.execute("DELETE FROM broker_accounts WHERE id=?", (acc_id,))
    _log(acc_id, "delete", None, True, "حُذف الحساب (السجل باقٍ)")
    return {"ok": True}


# ------------------------------------------------------------------ verify
def connector(a: dict):
    from . import brokers
    a = dict(a, real_ok=(a.get("mode") == "live" and real_status(a["user_id"]).get("enabled")))
    return brokers.for_account(a, _open(db.q1("SELECT secret FROM broker_accounts WHERE id=?", (a["id"],))["secret"]))


def verify(acc_id: int) -> dict:
    a = get(acc_id)
    if not a:
        return {"error": "الحساب غير موجود"}
    if BROKERS[a["broker"]]["status"] == "planned":
        msg = "هذه المنصة لم تُبنَ بعد: " + BROKERS[a["broker"]]["note"]
        with db.tx() as c:
            c.execute("UPDATE broker_accounts SET status='planned', error=? WHERE id=?", (msg, acc_id))
        return get(acc_id)
    res = connector(a).verify()
    with db.tx() as c:
        if res.get("ok"):
            c.execute("UPDATE broker_accounts SET status='ready', verified_at=?, error=NULL, info=?, balance=COALESCE(?, balance),"
                      " start_balance=COALESCE(start_balance, ?) WHERE id=?",
                      (clock.now(), json.dumps(res.get("info") or {}, ensure_ascii=False), res.get("balance"), res.get("balance"), acc_id))
        else:
            err = res.get("error", "فشل")
            auth = any(w in err for w in ("المفتاح", "صلاحي", "⛔"))   # only a bad/unsafe key switches auto off
            c.execute("UPDATE broker_accounts SET status=?, error=?, verified_at=?, auto_on=CASE WHEN ? THEN 0 ELSE auto_on END, "
                      "info=COALESCE(?, info) WHERE id=?",
                      ("linking" if res.get("linking") else "error", err, clock.now(), 1 if auth else 0,
                       json.dumps(res["info"], ensure_ascii=False) if res.get("info") else None, acc_id))
    _log(acc_id, "verify", None, bool(res.get("ok")), "الاتصال سليم" if res.get("ok") else res.get("error", "فشل"))
    a = get(acc_id)
    if res.get("ok") and a and not a["auto_on"] and db.kv_get(f"auto_wanted:{acc_id}", False):
        why = _auto_blocker(a)
        if why is None:
            with db.tx() as c:
                c.execute("UPDATE broker_accounts SET auto_on=1 WHERE id=?", (acc_id,))
            want_auto(acc_id, False)
            _log(acc_id, "settings", None, True, "🤖 بدأ التنفيذ التلقائي على هذا الحساب (كما طلبت عند إضافته)")
            notify_safe("🤖 بدأ التداول على حسابك الجديد", f"«{a['name']}» متصل الآن، والروبوت يفتح عليه الصفقات بنفس إعداداتك وحدود المخاطرة.")
            a = get(acc_id)
        elif a["mode"] == "live":
            notify_safe("⏳ الحساب متصل لكن التداول الحقيقي مطفأ", f"«{a['name']}»: {why}")
            want_auto(acc_id, False)
    return a


# ------------------------------------------------------------------ risk + prop rules
def _day_pnl(acc_id: int) -> float:
    day0 = clock.now() - (clock.now() % 86400)
    r = db.q1("SELECT COALESCE(SUM(pnl),0) s FROM account_positions WHERE account_id=? AND closed_at>=?", (acc_id, day0))
    return float(r["s"] or 0)


def _auto_blocker(a: dict) -> str | None:
    if a["mode"] == "live":
        if not config.live_trading():
            return config.LIVE_LOCK_MSG
        if a["broker"] not in LIVE_CAPABLE:
            return "هذه المنصة لا تدعم التداول الحقيقي في Aurivex بعد."
        if not real_status(a["user_id"]).get("enabled"):
            return "التداول الحقيقي مطفأ لصاحب هذا الحساب. يفعّله بنفسه من «الحسابات ← التداول الحقيقي»."
        if a["status"] != "ready":
            return "تحقق من اتصال الحساب أولاً (زر «تحقق»)."
        return None
    if a["mode"] not in EXECUTABLE_MODES:
        return "نوع الحساب لا يسمح بالتنفيذ."
    st = BROKERS[a["broker"]]["status"]
    if st not in ("ready", "beta"):
        return "هذه المنصة لا تدعم التنفيذ بعد."
    if a["status"] != "ready":
        return "تحقق من اتصال الحساب أولاً (زر «تحقق»)."
    return None


def _open_risk(acc_id: int) -> float:
    r = db.q1("SELECT COALESCE(SUM(risk_amount),0) s FROM account_positions WHERE account_id=? AND status='OPEN'", (acc_id,))
    return float(r["s"] or 0)


def prop_check(a: dict, sig: dict, lots: float, now: float | None = None, risk_amount: float = 0.0) -> str | None:
    """Strict prop-firm rules. Returns the reason to BLOCK, or None. Unknown data blocks too."""
    p = a["prop"]
    if not p.get("enabled"):
        return None
    now = now or clock.now()
    bal, start = a.get("balance"), a.get("start_balance")
    if not bal or not start:
        return "Prop: الرصيد غير معروف، فلا تنفيذ."
    worst_day = _day_pnl(a["id"]) - _open_risk(a["id"]) - risk_amount   # if every open trade and this one hit the stop
    if worst_day <= -start * p["daily_loss_pct"] / 100 * 0.8:
        return f"Prop: لو ضُربت الوقوف المفتوحة وهذه الصفقة لاقتربت من حد الخسارة اليومي ({p['daily_loss_pct']:g}%)."
    if bal - _open_risk(a["id"]) - risk_amount <= start * (1 - p["max_loss_pct"] / 100 * 0.9):
        return f"Prop: لو ضُربت الوقوف لاقتربت من حد الخسارة الكلي ({p['max_loss_pct']:g}%)."
    if bal <= start * (1 - p["max_loss_pct"] / 100 * 0.9):
        return f"Prop: اقتربت من حد الخسارة الكلي ({p['max_loss_pct']:g}%)."
    if lots > p["max_lots"]:
        return f"Prop: اللوت {lots:g} أكبر من الحد {p['max_lots']:g}."
    n_open = db.q1("SELECT COUNT(*) n FROM account_positions WHERE account_id=? AND status='OPEN'", (a["id"],))["n"]
    if n_open >= p["max_open"]:
        return f"Prop: عدد الصفقات المفتوحة وصل الحد ({p['max_open']})."
    for e in sig.get("news_ahead") or []:
        try:
            if 0 <= float(e.get("ts", 0)) - now <= p["news_block_min"] * 60:
                return "Prop: خبر قوي قريب، التنفيذ ممنوع قبل الأخبار."
        except (TypeError, ValueError):
            return "Prop: وقت الخبر غير معروف، فلا تنفيذ."
    wd, hr = int((now // 86400 + 3) % 7), int(now % 86400 // 3600)   # 0 = Monday (1970-01-01 was a Thursday)
    if p.get("no_weekend") and (wd == 5 or wd == 6 or (wd == 4 and hr >= 19)):
        return "Prop: لا صفقات جديدة قبل عطلة نهاية الأسبوع."
    return None


def risk_check(a: dict, sig: dict) -> str | None:
    r = a["risk"]
    why = engine_check(a, sig, 0.0)
    if why:
        return why
    if r.get("min_quality"):
        q = (risk.quality(sig) or {}).get("score", 0)
        if q < r["min_quality"]:
            return f"جودة الإشارة {q} أقل من حدك {int(r['min_quality'])}."
    apart = sig.get("plan") and (a["broker"] == "paper" or (a.get("info") or {}).get("hedging"))     # the plan's slots are separate trades,
    if not apart and db.q1("SELECT id FROM account_positions WHERE account_id=? AND status='OPEN' AND symbol=?", (a["id"], sig["symbol"])):      # if the account keeps them apart
        return "في الحساب صفقة مفتوحة على نفس الرمز."
    return quality_check(r, sig)


def engine_check(a: dict, sig: dict, new_risk: float) -> str | None:
    """The account risk engine (riskengine.py) on this account's own book. A drawdown stop stays until the person
    switches automatic trading on again."""
    r, key = a["risk"], f"risk_halt:{a['id']}"
    inst = INSTRUMENT_MAP.get(sig["symbol"])
    if not inst:
        return "رمز غير معروف."
    cap = LIVE_MAX_OPEN if a["mode"] == "live" else 99
    lim = riskengine.Limits(max_open=int(min(r["max_open"], cap)), daily_loss_pct=float(r["daily_loss_pct"]))
    if sig.get("plan"):
        lim = replace(lim, max_open=lim.max_open + PLAN_PLACES, max_open_risk_pct=lim.max_open_risk_pct + PLAN_PLACES * LIVE_MAX_RISK_PCT)
    since = float((db.kv_get(f"risk_since:{a['id']}", 0)) or 0)      # results before the person's restart no longer count
    book = riskengine.Book(
        equity=a.get("balance"), halted=db.kv_get(key, "") or "",
        open=[{"symbol": p["symbol"], "direction": p["direction"], "risk": p["risk_amount"]} for p in positions(a["id"], limit=1000)],
        closed=[(p["closed_at"], p["pnl"]) for p in db.q("SELECT closed_at, pnl FROM account_positions WHERE account_id=? AND status!='OPEN' "
                                                         "AND pnl IS NOT NULL AND closed_at>=? ORDER BY closed_at", (a["id"], since))])
    why = riskengine.blocker(book, sig["symbol"], inst.asset_class, sig["direction"], new_risk, lim, clock.now(), INSTRUMENT_MAP)
    if why and why.startswith("توقف كامل") and not book.halted:
        db.kv_set(key, why)
        _log(a["id"], "risk", sig.get("id"), False, why)
        notify_safe("🛑 توقف الحساب لحمايتك", f"«{a['name']}»: {why}")
    return why


def owner_id() -> int | None:
    """The first person of this app. His plan and its wider limits are his decision, not his friend's."""
    return (db.q1("SELECT MIN(id) i FROM users") or {}).get("i")


def executing() -> list[dict]:
    """Accounts that would really take a signal now (automatic trading on and nothing blocking it)."""
    init()
    return [a for a in map(_row, db.q("SELECT * FROM broker_accounts WHERE auto_on=1 AND signals_on=1")) if _auto_blocker(a) is None]


def held_signals() -> set[str] | None:
    """Signals with a position open on an executing account, or an order whose fate at the broker is still unknown.
    None = no account executes, so the caller cannot tell what the person holds."""
    accs = executing()
    # with real money at work, the demo copy's trades must not take the places of real ones
    ids = [a["id"] for a in accs if a["mode"] == "live"] or [a["id"] for a in accs]
    if not ids:
        return None
    q = ",".join("?" * len(ids))
    rows = db.q(f"SELECT signal_id FROM account_positions WHERE status='OPEN' AND account_id IN ({q})", tuple(ids))
    rows += db.q(f"SELECT signal_id FROM exec_log WHERE kind='order' AND ok=0 AND ts>? AND message LIKE '%غير معروفة%' AND account_id IN ({q})",
                 (clock.now() - 86400, *ids))
    return {r["signal_id"] for r in rows}


def ensure_paper_twin() -> list[int]:
    """While real trading is locked, each real account that was trading gets one demo copy: same balance, same risk
    settings, the broker's own contract sizes, smallest lot and spread (brokerscan.costs), and no connection to the
    broker, so it cannot send an order. Created once; if the person deletes it, it stays deleted."""
    if config.live_trading() or not executes_here():
        return []
    init()
    made = []
    for r in db.q("SELECT * FROM broker_accounts WHERE mode='live' AND broker='mt5_cloud' AND auto_on=1 AND status='ready'"):
        if db.kv_get(f"paper_twin:{r['id']}") or not r["balance"]:
            continue
        t = create(r["user_id"], "تجريبي: نسخة من حسابك", r["market"], "paper", balance=r["balance"])
        if t.get("error"):
            log.warning("paper twin not created: %s", t["error"])
            continue
        cur = (json.loads(r["info"] or "{}")).get("currency")
        with db.tx() as c:
            c.execute("UPDATE broker_accounts SET auto_on=1, risk=?, prop=?, info=? WHERE id=?",
                      (r["risk"], r["prop"], json.dumps({"mirror": r["id"], "currency": cur}), t["id"]))
        db.kv_set(f"paper_twin:{r['id']}", t["id"])
        made.append(t["id"])
    return made


def quality_check(r: dict, sig: dict) -> str | None:
    """Accuracy filters for automatic execution (each one is a lesson from real losing trades)."""
    # owner's choice 2026-12-14: scalping from grade B with a 50%+ tested win rate (risk per trade unchanged)
    swr = float((sig.get("stats") or {}).get("win_rate") or 0)
    strong = (sig.get("grade") == "A" and swr >= 0.50) or (sig.get("grade") == "B" and swr >= 0.50)
    if sig.get("timeframe") in SCALP_TFS and not (r.get("allow_scalp") or strong):
        return f"سكالبينج على إطار {sig.get('timeframe')} بدرجة {sig.get('grade')} وفوز {swr:.0%}: يدخل الروبوت السكالبينج بدرجة B فما فوق وفوز 50%+ فقط."
    if GRADE_RANK.get(sig.get("grade"), 0) < GRADE_RANK.get(r.get("min_grade", "B"), 2):
        return f"درجة الاستراتيجية {sig.get('grade')} أقل من الحد {r.get('min_grade', 'B')}."
    wr = float((sig.get("stats") or {}).get("win_rate") or 0)
    if wr < float(r.get("min_wr", 0.45)):
        return f"نسبة فوز الاستراتيجية في الاختبار {wr:.0%} أقل من الحد {float(r.get('min_wr', 0.45)):.0%}."
    reach = (sig.get("timemachine") or {}).get("p_target")
    if reach is not None and reach < float(r.get("min_reach", 0.10)):
        return f"الهدف بعيد: السوق يصله وحده {reach:.0%} فقط من المرات خلال مدة الصفقة."
    hours = float(r.get("cooldown_h", 12))
    if hours > 0:
        since = clock.now() - hours * 3600
        lost = db.q1("SELECT id FROM signals WHERE symbol=? AND strategy=? AND outcome='loss' AND closed_at>=?",
                     (sig["symbol"], sig.get("strategy"), since))
        if lost:
            return f"نفس الاستراتيجية خسرت على هذا الرمز خلال آخر {hours:g} ساعة؛ تهدئة قبل الدخول مجدداً."
    return None


# ------------------------------------------------------------------ executor
def client_id(acc_id: int, signal_id: str) -> str:
    return "AVX" + hashlib.sha1(f"{acc_id}:{signal_id}".encode()).hexdigest()[:24]


def _log(acc_id, kind, signal_id, ok, message, detail=None, cid=None) -> bool:
    try:
        with db.tx() as c:
            c.execute("INSERT INTO exec_log(account_id,ts,kind,signal_id,client_id,ok,message,detail) VALUES(?,?,?,?,?,?,?,?)",
                      (acc_id, clock.now(), kind, signal_id, cid, 1 if ok else 0, message,
                       json.dumps(detail, ensure_ascii=False, default=str) if detail else None))
        return True
    except sqlite3.IntegrityError:   # the UNIQUE index refused a second order for the same (account, signal)
        return False


def history(acc_id: int, limit: int = 100) -> list[dict]:
    return db.q("SELECT * FROM exec_log WHERE account_id=? ORDER BY id DESC LIMIT ?", (acc_id, limit))


def positions(acc_id: int, status: str = "OPEN", limit: int = 100) -> list[dict]:
    if status == "ALL":
        return db.q("SELECT * FROM account_positions WHERE account_id=? ORDER BY id DESC LIMIT ?", (acc_id, limit))
    return db.q("SELECT * FROM account_positions WHERE account_id=? AND status=? ORDER BY id DESC LIMIT ?", (acc_id, status, limit))


def execute(a: dict, sig: dict) -> dict:
    """Place one DEMO order for this signal on this account, or explain why not. Never raises."""
    try:
        return _execute(a, sig)
    except Exception as e:
        log.warning("execute failed", exc_info=True)
        _log(a["id"], "error", sig.get("id"), False, "خطأ داخلي: " + type(e).__name__)
        return {"error": type(e).__name__}


def _execute(a: dict, sig: dict) -> dict:
    sid = sig["id"]
    why = _auto_blocker(a)
    inst = INSTRUMENT_MAP.get(sig["symbol"])
    allowed = MARKET_CLASSES.get(a["market"], set()) & (BROKERS.get(a["broker"], {}).get("classes") or MARKET_CLASSES["all"])
    if not why and (not inst or inst.asset_class not in allowed):
        why = "الإشارة ليست من سوق هذا الحساب."
    if not why and sig.get("plan") and a["user_id"] != owner_id():
        why = PLAN_MSG
    if not why and a["mode"] == "live" and not config.real_money_takes(sig.get("profile")):
        why = config.SCOPE_MSG
    if not why:
        why = risk_check(a, sig)
    size = None
    if not why:
        if not a.get("balance"):
            why = "الرصيد غير معروف. اضغط «تحقق» لتحديثه."
        else:
            rp = a["risk"]["risk_pct"]
            if a["mode"] == "live":
                rp = min(rp, LIVE_MAX_RISK_PCT)
            if a["prop"].get("enabled"):
                rp = min(rp, a["prop"]["risk_cap_pct"])
            size = risk.position_size(sig["symbol"], a["balance"], rp, sig["entry"], sig["stop"])
            if size.get("error"):
                why = size["error"]
    if not why:
        why = engine_check(a, sig, float(size["risk_amount"])) or prop_check(a, sig, size["lots"], risk_amount=size["risk_amount"])
    if why:
        _log(a["id"], "skip", sid, False, why)
        return {"skipped": why}
    cid = client_id(a["id"], sid)
    if not _log(a["id"], "order", sid, True, "يُرسل الأمر…", {"lots": size["lots"], "units": size["units"]}, cid=cid):
        return {"skipped": "أُرسل هذا الأمر من قبل (منع التكرار)."}
    try:
        res = connector(a).place(sig, size, cid)
    except Exception as e:
        res = {"error": f"حالة غير معروفة ({type(e).__name__}). راجع المنصة يدوياً قبل أي إعادة."}
        notify_safe("⚠️ أمر بحالة غير معروفة", f"«{a['name']}» {sig['symbol']}: {res['error']}")
    if not res.get("ok"):
        with db.tx() as c:
            c.execute("UPDATE exec_log SET ok=0, message=? WHERE client_id=? AND kind='order'", ("رُفض: " + res.get("error", ""), cid))
        return {"error": res.get("error")}
    with db.tx() as c:
        c.execute("INSERT INTO account_positions(account_id,signal_id,client_id,symbol,direction,entry,stop,target,qty,lots,"
                  "risk_amount,status,opened_at,broker_ref) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (a["id"], sid, cid, sig["symbol"], sig["direction"], res.get("price") or sig["entry"], res.get("stop") or sig["stop"],
                   res.get("target") or sig["target"], res.get("qty") or size["units"], res.get("lots") or size["lots"], res.get("risk") or size["risk_amount"],
                   "OPEN", clock.now(),
                   res.get("ref")))
        c.execute("UPDATE exec_log SET message=?, detail=? WHERE client_id=? AND kind='order'",
                  ("✅ نُفذ " + ("تجريبياً" if a["mode"] == "paper" else "على حساب " + a["mode"]),
                   json.dumps({**res, "lots": size["lots"]}, default=str), cid))
    _trade_notice(a, sig, size, res)
    return {"ok": True, **res}


def notify_safe(title: str, body: str) -> None:
    try:
        from . import notify
        notify.push("system", title, body)
    except Exception:
        log.warning("notice failed", exc_info=True)


def _trade_notice(a: dict, sig: dict, size: dict, res: dict) -> None:
    """Full notice on Telegram + WhatsApp whenever an order is placed on an account (real ones in red)."""
    try:
        from . import notify
        inst = INSTRUMENT_MAP.get(sig["symbol"])
        real = a["mode"] == "live"
        head = ("🔴 صفقة حقيقية فُتحت" if real else "🧪 صفقة تجريبية فُتحت") + f" على «{a['name']}»"
        body = (f"المنصة: {BROKERS.get(a['broker'], {}).get('name', a['broker'])} ({ {'paper': 'تجريبي داخلي', 'testnet': 'شبكة اختبار', 'demo': 'ديمو', 'live': 'حقيقي'}.get(a['mode'], a['mode']) })\n"
                f"{'🟢 شراء' if sig['direction'] == 1 else '🔴 بيع'} {inst.name_ar if inst else sig['symbol']} ({sig.get('timeframe', '')})\n"
                f"الدخول {res.get('price') or sig['entry']:g} · الوقف {res.get('stop') or sig['stop']:g} · الهدف {res.get('target') or sig['target']:g}\n"
                f"الحجم: {size['lots']:g} لوت / {res.get('qty') or size['units']:g} وحدة · المخاطرة ${size['risk_amount']:g}\n"
                f"السبب: {sig.get('strategy_ar') or sig.get('strategy') or 'إشارة Aurivex'} · الجودة {sig.get('grade', '')}\n"
                + (f"⚠️ {res['warning']}\n" if res.get("warning") else "")
                + "Aurivex لا يضمن الربح. يمكنك إيقاف التنفيذ من «الحسابات».")
        notify.push("trade", head, body, sig["symbol"], sig.get("id"))
    except Exception:
        log.warning("trade notice failed", exc_info=True)


def on_signal(sig: dict) -> list[dict]:
    """Called when a signal is published: send it to every account with auto execution on."""
    out = []
    if not executes_here():
        return out
    from . import settings as _settings
    if not _settings.get().get("robot_on", True):
        return out   # the robot is stopped from the app: signals still arrive, nothing is executed
    try:
        init()
        for r in db.q("SELECT * FROM broker_accounts WHERE auto_on=1 AND signals_on=1"):
            out.append({"account": r["id"], "name": r["name"], **execute(_row(r), sig)})
        routine = (config.LIVE_LOCK_MSG, config.SCOPE_MSG, PLAN_MSG, "أُرسل هذا الأمر من قبل", "ليست من سوق هذا الحساب", "صفقة مفتوحة على نفس الرمز")
        skipped = [o for o in out if (o.get("skipped") or o.get("error")) and not any(x in str(o.get("skipped") or "") for x in routine)]
        key = f"skipnote:{sig['symbol']}"
        if skipped and clock.now() - (db.kv_get(key, 0) or 0) > 6 * 3600:
            db.kv_set(key, clock.now())
            _skip_notice(sig, skipped)
    except Exception:
        log.warning("on_signal failed", exc_info=True)
    return out


def _skip_notice(sig: dict, rows: list[dict]) -> None:
    """Why the robot did NOT enter, in one tidy message (Telegram + WhatsApp)."""
    try:
        from . import notify
        inst = INSTRUMENT_MAP.get(sig["symbol"])
        name = inst.name_ar if inst else sig["symbol"]
        lines = [f"{'شراء' if sig['direction'] == 1 else 'بيع'} {name} ({sig.get('timeframe', '')}) · {sig.get('strategy_ar') or sig.get('strategy', '')}", ""]
        for o in rows[:8]:
            lines.append(f"• «{o.get('name', o['account'])}»: {o.get('skipped') or o.get('error')}")
        lines += ["", "الحماية تعمل كما ضبطتها. تغيّرها من «الحسابات ← التفاصيل ← إعدادات المخاطرة»."]
        notify.push("skip", f"⏭️ لم يدخل الروبوت | {name}", "\n".join(lines), sig["symbol"], sig.get("id"))
    except Exception:
        log.warning("skip notice failed", exc_info=True)


def on_outcome(sig_row: dict, exit_price: float, r_mult: float) -> None:
    """A signal closed: close its positions on paper accounts with the same R (same rules as the ledger).
    Testnet positions are closed by their own stop/target orders at the exchange; sync() reads them."""
    if not executes_here():
        return
    try:
        init()
        for p in db.q("SELECT p.*, b.broker FROM account_positions p JOIN broker_accounts b ON b.id=p.account_id "
                      "WHERE p.signal_id=? AND p.status='OPEN'", (sig_row["id"],)):
            if p["broker"] != "paper":
                continue
            rr = r_mult
            if str(p["broker_ref"] or "").startswith("paper:"):      # broker copy: from its own fill, a sell buys back at the ask
                spread = float(p["broker_ref"][6:]) if p["direction"] == -1 else 0.0
                rr = ((exit_price - p["entry"]) * p["direction"] - spread) / (abs(p["entry"] - p["stop"]) or 1e-12)
            pnl = rr * (p["risk_amount"] or 0)
            with db.tx() as c:
                cur = c.execute("UPDATE account_positions SET status='CLOSED', closed_at=?, exit_price=?, pnl=?, r=? WHERE id=? AND status='OPEN'",
                                (clock.now(), exit_price, pnl, rr, p["id"]))
                if cur.rowcount:
                    c.execute("UPDATE broker_accounts SET balance=balance+? WHERE id=?", (pnl, p["account_id"]))
            _log(p["account_id"], "close", sig_row["id"], True, f"أُغلقت الصفقة: {rr:+.2f}R ({pnl:+.2f}$)")
    except Exception:
        log.warning("on_outcome failed", exc_info=True)


def close_position(acc_id: int, user_id: int, pos_id: int) -> dict:
    a = get(acc_id, user_id)
    p = db.q1("SELECT * FROM account_positions WHERE id=? AND account_id=? AND status='OPEN'", (pos_id, acc_id))
    if not a or not p:
        return {"error": "الصفقة غير موجودة"}
    res = connector(a).close(p)
    if not res.get("ok"):
        _log(acc_id, "close", p["signal_id"], False, "تعذر الإغلاق: " + res.get("error", ""))
        return res
    px = res.get("price") or p["entry"]
    risk_per = abs(p["entry"] - p["stop"]) or 1
    r = (px - p["entry"]) * p["direction"] / risk_per
    pnl = r * (p["risk_amount"] or 0)
    with db.tx() as c:
        cur = c.execute("UPDATE account_positions SET status='CLOSED_MANUAL', closed_at=?, exit_price=?, pnl=?, r=? WHERE id=? AND status='OPEN'",
                        (clock.now(), px, pnl, r, pos_id))
        if cur.rowcount and a["broker"] == "paper":
            c.execute("UPDATE broker_accounts SET balance=balance+? WHERE id=?", (pnl, acc_id))
    _log(acc_id, "close", p["signal_id"], True, f"أغلقتها يدوياً: {r:+.2f}R")
    return {"ok": True, "r": r}


def sync_all() -> int:
    """Read the exchange for testnet positions whose stop or target filled there; close them here.
    Also re-verifies each linked account once an hour (balance, connection). Returns positions closed."""
    n = 0
    if not executes_here():
        return 0
    try:
        init()
        for r in db.q("SELECT * FROM broker_accounts WHERE broker!='paper' AND status IN ('ready','error','new','linking')"):
            try:
                n += _sync_one(_row(r))
            except Exception:
                log.warning("sync failed for account %s", r["id"], exc_info=True)
    except Exception:
        log.warning("sync_all failed", exc_info=True)
    return n


def _adopt_unknown(a: dict, conn) -> int:
    """An order whose reply was lost may still have reached the broker: if it shows up there later, track it
    (so TP1/trailing management and results work) instead of leaving it unmanaged. Never sends anything."""
    n = 0
    rows = db.q("SELECT * FROM exec_log WHERE account_id=? AND kind='order' AND ok=0 AND message LIKE ? AND ts>?",
                (a["id"], "%غير معروفة%", clock.now() - 86400))
    for r in rows:
        cid = r["client_id"]
        if not cid or db.q1("SELECT id FROM account_positions WHERE client_id=?", (cid,)):
            continue
        try:
            found = conn._find(cid)
        except Exception:
            log.warning("adopt lookup failed for %s", cid, exc_info=True)
            continue
        s = found and db.q1("SELECT * FROM signals WHERE id=?", (r["signal_id"],))
        if not s:
            continue
        det = json.loads(r["detail"] or "{}")
        entry = float(found.get("open") or s["entry"])
        lots = float(found.get("volume") or det.get("lots") or 0)
        rp = min(float(a["risk"]["risk_pct"]), LIVE_MAX_RISK_PCT) if a.get("mode") == "live" else float(a["risk"]["risk_pct"])
        with db.tx() as c:
            c.execute("INSERT INTO account_positions(account_id,signal_id,client_id,symbol,direction,entry,stop,target,qty,lots,"
                      "risk_amount,status,opened_at,broker_ref) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (a["id"], r["signal_id"], cid, s["symbol"], s["direction"], entry, float(found.get("sl") or 0) or s["stop"], float(found.get("tp") or 0) or s["target"],
                       det.get("units") or lots, lots, (a.get("balance") or 0) * rp / 100, "OPEN", r["ts"], found.get("pos")))
            c.execute("UPDATE exec_log SET ok=1, message=? WHERE id=?", ("✅ تأكد التنفيذ عند الوسيط (بعد انقطاع الرد)", r["id"]))
        notify_safe("✅ تأكد تنفيذ الأمر", f"«{a['name']}» {s['symbol']}: وُجدت الصفقة عند الوسيط، والروبوت يديرها الآن.")
        n += 1
    return n


def _adopt_strays(a: dict, conn) -> int:
    """A server that dies after an order and before the database is saved leaves a trade nobody manages or counts (EURUSD,
    2026-12-18). Its mark at the broker says which signal it was. Also puts back a trade that was wrongly recorded as closed.
    Never sends anything."""
    known = {p["client_id"][:30] for p in db.q("SELECT client_id FROM account_positions WHERE account_id=? AND client_id IS NOT NULL "
                                               "AND (status='OPEN' OR closed_at>?)", (a["id"], clock.now() - 300))}
    n = 0
    for t in conn.strays(known):
        old = db.q1("SELECT id FROM account_positions WHERE account_id=? AND client_id=?", (a["id"], t["cid"]))
        if old:
            with db.tx() as c:
                c.execute("UPDATE account_positions SET status='OPEN', closed_at=NULL, exit_price=NULL, pnl=NULL, r=NULL WHERE id=?", (old["id"],))
        else:
            sid = next((s["id"] for s in db.q("SELECT id FROM signals WHERE symbol=? ORDER BY published_at DESC LIMIT 300", (t["symbol"],))
                        if client_id(a["id"], s["id"]) == t["cid"]), None)
            risk_amt = t["risk"] if t["risk"] is not None else (a.get("balance") or 0) * LIVE_MAX_RISK_PCT / 100
            with db.tx() as c:
                c.execute("INSERT INTO account_positions(account_id,signal_id,client_id,symbol,direction,entry,stop,target,qty,lots,"
                          "risk_amount,status,opened_at,broker_ref) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (a["id"], sid, t["cid"], t["symbol"], t["direction"], t["price"], t["stop"], t["target"], t["qty"], t["lots"],
                           risk_amt, "OPEN", clock.now(), t["ref"]))
            _log(a["id"], "order", sid, True, "✅ وُجدت الصفقة عند الوسيط، والروبوت يديرها الآن", cid=t["cid"])
        notify_safe("✅ صفقة عادت إلى المتابعة", f"«{a['name']}» {t['symbol']}: الصفقة مفتوحة عند الوسيط، والروبوت يديرها الآن.")
        n += 1
    return n


def _close_expired(a: dict, conn, opens: list[dict]) -> None:
    """The tests close a trade when its time is over (48 candles). A broker position has no such limit, so it stayed open
    for days (USDCAD 1h, Dec 16-21: 120 h, -0.69R instead of +0.09R). Close it here, the same way as the test.
    Real accounts: only while real trading is open, so the lock never causes an order on the person's money."""
    if a["mode"] == "live" and not config.live_trading():
        return
    for p in opens:
        s = db.q1("SELECT status, strategy, closed_at, data FROM signals WHERE id=?", (p["signal_id"],))
        close_by = json.loads(s["data"] or "{}").get("close_by") if s else None
        over = s and (s["status"] == "EXPIRED" or s["status"] == "COMPLETED"
                      and clock.now() - (s["closed_at"] or 0) > 900)      # finished by the rule, missed by a hair at the broker: nobody follows it any more
        if not over and not (close_by and clock.now() >= close_by):       # a trade of one day ends that day, whatever the price feed does
            continue
        res = conn.close(p)
        _log(a["id"], "expire", p["signal_id"], bool(res.get("ok")),
             "انتهت مدة الصفقة، فأغلقها الروبوت" if res.get("ok") else "انتهت مدة الصفقة ولم تُغلق: " + str(res.get("error", "")))


def _sync_one(a: dict) -> int:
    n = 0
    if a.get("status") == "linking" or clock.now() - (a.get("verified_at") or 0) > 3600:
        try:
            was = a.get("status")
            verify(a["id"])
            a = get(a["id"]) or a
            if was == "linking" and a.get("status") == "ready":
                notify_safe("✅ حسابك متصل الآن", f"{a['name']}: الرصيد {a.get('balance')}. فعّل «تنفيذ تلقائي» إذا أردت أن يتداول الروبوت عليه.")
            elif was == "linking" and a.get("status") == "error":
                notify_safe("⚠️ تعذّر ربط الحساب", f"{a['name']}: {a.get('error')}")
        except Exception:
            log.warning("verify failed for %s", a["id"], exc_info=True)
    conn = None
    if a.get("broker") != "paper" and db.q1("SELECT id FROM exec_log WHERE account_id=? AND kind='order' AND ok=0 AND ts>?",
                                             (a["id"], clock.now() - 86400)):
        conn = connector(a)
        if hasattr(conn, "_find"):
            _adopt_unknown(a, conn)
    if a.get("broker") == "mt5_cloud" and a.get("status") == "ready":
        conn = conn or connector(a)
        if hasattr(conn, "strays"):
            _adopt_strays(a, conn)
    opens = positions(a["id"])
    if not opens:
        return 0
    conn = conn or connector(a)
    for p in opens:                       # a scalper signal may take half earlier than the usual 2R
        s = db.q1("SELECT data FROM signals WHERE id=?", (p["signal_id"],))
        d = json.loads(s["data"] or "{}") if s else {}
        p.update(tp1_r=d.get("tp1_r"), exits=d.get("exits"))
    if hasattr(conn, "manage"):
        for note in conn.manage(opens):
            _log(a["id"], "manage", None, True, note)
            try:
                from . import notify as _n
                _n.push("trade", f"🛡️ إدارة الصفقة | {a['name']}", note)
            except Exception:
                log.warning("manage notice failed", exc_info=True)
    _close_expired(a, conn, opens)
    for hit in conn.sync(opens):
        p = next(x for x in opens if x["id"] == hit["id"])
        if hit.get("price") is None:   # stop/target cancelled by hand at the exchange
            with db.tx() as c:
                c.execute("UPDATE account_positions SET status='CLOSED_EXTERNAL', closed_at=? WHERE id=? AND status='OPEN'",
                          (clock.now(), p["id"]))
            _log(a["id"], "close", p["signal_id"], True, "أُغلقت أو أُلغيت يدوياً في المنصة")
            n += 1
            continue
        risk_per = abs(p["entry"] - p["stop"]) or 1
        rr = (hit["price"] - p["entry"]) * p["direction"] / risk_per
        pnl = rr * (p["risk_amount"] or 0)
        if hit.get("profit") is not None and p["risk_amount"]:      # the broker's own result: counts a half closed earlier, swap, commission
            pnl = float(hit["profit"])
            rr = pnl / p["risk_amount"]
        with db.tx() as c:
            c.execute("UPDATE account_positions SET status='CLOSED', closed_at=?, exit_price=?, pnl=?, r=? WHERE id=? AND status='OPEN'",
                      (clock.now(), hit["price"], pnl, rr, p["id"]))
        _log(a["id"], "close", p["signal_id"], True, f"أُغلقت في المنصة: {rr:+.2f}R")
        n += 1
    if n and a.get("broker") != "paper":     # the next lot is sized on the balance after this result, not on one up to an hour old
        try:
            verify(a["id"])
        except Exception:
            log.warning("balance refresh failed for %s", a["id"], exc_info=True)
    return n


# ------------------------------------------------------------------ laptop <-> cloud
DEF_FIELDS = ("id", "user_id", "name", "market", "broker", "mode", "signals_on", "auto_on", "risk", "prop", "secret", "created_at")


def export_defs() -> dict:
    """What the laptop sends to the cloud (inside the encrypted bundle): definitions, sealed keys, switches."""
    init()
    rows = db.q("SELECT " + ", ".join(DEF_FIELDS) + ", balance, start_balance FROM broker_accounts ORDER BY id")
    users = [r["id"] for r in db.q("SELECT id FROM users")]
    return {"accounts": rows, "real": {str(u): db.kv_get(f"real_trading:{u}", {}) or {} for u in users}}


def import_defs(data: dict) -> int:
    """Cloud: apply the laptop's definitions when they changed. Positions, logs and live balances stay the cloud's."""
    init()
    h = hashlib.sha1(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()
    if db.kv_get("acct_import_hash") == h:
        return 0
    for u, st in (data.get("real") or {}).items():
        if not (db.kv_get(f"real_trading:{u}") or {}):   # first time only; afterwards the cloud's switch wins
            db.kv_set(f"real_trading:{u}", st)
    ids = set()
    rows = []
    for r in data.get("accounts", []):
        b = BROKERS.get(r.get("broker"))
        if not b or r.get("market") not in b["markets"] or r.get("mode") not in b["modes"] or b["status"] == "blocked":
            continue   # never import an account the laptop could not have created
        if r.get("mode") == "live" and not (db.kv_get(f"real_trading:{r['user_id']}", {}) or {}).get("enabled"):
            r = dict(r, auto_on=0)
        rows.append(r)
    with db.tx() as c:
        for r in rows:
            ids.add(r["id"])
            if c.execute("SELECT id FROM broker_accounts WHERE id=?", (r["id"],)).fetchone():
                continue   # the cloud's copy wins (phone changes happen there)
            else:
                c.execute("INSERT INTO broker_accounts(id,user_id,name,market,broker,mode,status,signals_on,auto_on,risk,prop,secret,"
                          "info,balance,start_balance,created_at,verified_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)",
                          (r["id"], r["user_id"], r["name"], r["market"], r["broker"], r["mode"],
                           "ready" if r["broker"] == "paper" else "new", r["signals_on"], r["auto_on"], r["risk"], r["prop"],
                           r["secret"], "{}", r["balance"], r["start_balance"], r["created_at"]))
        pass   # additive only: accounts made from the phone live in the cloud and are never deleted by an import
    db.kv_set("acct_import_hash", h)
    return len(ids)


def digest() -> str:
    init()
    a = db.q1("SELECT COALESCE(MAX(id),0) m, COUNT(*) n FROM exec_log")
    p = db.q("SELECT id, status, pnl FROM account_positions ORDER BY id")
    b = db.q("SELECT id, status, balance, auto_on, signals_on FROM broker_accounts ORDER BY id")
    return hashlib.sha1(json.dumps([a, p, b], default=str).encode()).hexdigest()


_cloud = {"ts": 0.0, "m": None}


def cloud_view() -> dict:
    """Laptop: the cloud's account screens (balances, positions, log), read from the phone mirror (cached 2 min)."""
    if executes_here():
        return {}
    if time.time() - _cloud["ts"] < 120 and _cloud["m"] is not None:
        return _cloud["m"]
    m = {}
    try:
        import zlib
        import httpx
        from cryptography.fernet import Fernet
        from . import cloudsync, feed
        repo = db.kv_get(cloudsync.ENGINE_KEY)
        if repo:
            r = httpx.get(f"https://raw.githubusercontent.com/{repo}/main/state/mirror.enc", timeout=20)
            if r.status_code == 200:
                full = json.loads(zlib.decompress(Fernet(feed.key_for(feed.phone_code())).decrypt(r.content)))
                m = dict(full.get("responses", {}), _ts=full.get("ts"))
    except Exception:
        log.info("cloud view unavailable", exc_info=True)
    _cloud.update(ts=time.time(), m=m)
    return m
