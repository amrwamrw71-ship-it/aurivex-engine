"""HTTP API + static web app. Run with:  python -m aurivex serve"""
from __future__ import annotations

import json
import logging
import threading
from contextlib import asynccontextmanager

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, auth, calendar, clock, config, db, engine, ledger, notify, paper, risk, settings, watch
from .config import INSTRUMENT_MAP, INSTRUMENTS
from .quant.metrics import summarize
from .strategies import STRATEGIES

log = logging.getLogger("aurivex.api")
COOKIE = "aurivex_session"


@asynccontextmanager
async def lifespan(app: FastAPI):
    from . import cloudhost
    if cloudhost.enabled():
        cloudhost.restore()  # Render's disk is empty on every start: bring the state back first
    db.init()
    try:
        from . import newcoins
        newcoins.load_dynamic()
    except Exception:
        log.warning("dynamic coins not loaded", exc_info=True)
    clock.sync()
    if config.__dict__.get("RUN_ENGINE", True):
        engine.start_background()
        from . import notify, pricewatch, tunnel
        pricewatch.start()
        if config.PREVIEW:
            from . import quotes
            quotes.start()   # preview copy: local only (no Telegram poller, tunnel, GitHub sync)
        elif cloudhost.enabled():
            notify.start_poller()
            cloudhost.start()
        else:
            notify.start_poller()
            import os
            import threading as _th
            from . import healthwatch, newcoins, quotes
            quotes.start()
            healthwatch.start()
            newcoins.start(_th.Event())
            tunnel.start(int(os.environ.get("AURIVEX_PORT", "8800")))
            from . import cloudsync
            cloudsync.start()
    yield
    engine.stop_background()
    from . import tunnel as _t
    _t.stop()
    if cloudhost.enabled():
        cloudhost.shutdown()


app = FastAPI(title="Aurivex", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    path = request.url.path
    if path == "/" or path.startswith("/static/") or path in ("/sw.js", "/manifest.webmanifest"):
        resp.headers["Cache-Control"] = "no-cache"  # always revalidate: every update shows up at once
    return resp


def client_host(request: Request) -> str:
    if request.headers.get("cf-connecting-ip") or request.headers.get("cf-ray"):
        return "remote:" + request.headers.get("cf-connecting-ip", "?")
    return request.client.host if request.client else ""


def current_user(request: Request) -> dict:
    u = auth.user_for(request.cookies.get(COOKIE))
    if not u:
        raise HTTPException(401, "يجب تسجيل الدخول")
    return u


def clean(o):
    """JSON-safe: NaN/inf -> None, numpy -> python."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, float):
        return None if (o != o or o in (float("inf"), float("-inf"))) else o
    if hasattr(o, "item"):
        return clean(o.item())
    return o


# ------------------------------------------------------------------ auth
class LoginIn(BaseModel):
    username: str
    password: str


@app.post("/api/login")
def login(body: LoginIn, request: Request, response: Response):
    token = auth.login(body.username, body.password, client_host(request))
    if not token:
        raise HTTPException(401, "اسم المستخدم أو كلمة المرور غير صحيحة")
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=auth.SESSION_DAYS * 86400)
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request, response: Response):
    tok = request.cookies.get(COOKIE)
    if tok:
        auth.logout(tok)
    response.delete_cookie(COOKIE)
    return {"ok": True}


class SetupIn(BaseModel):
    username: str = Field(..., pattern=r"^[A-Za-z0-9_.-]{3,30}$")
    display: str | None = Field(None, max_length=40)
    password: str = Field(..., min_length=8, max_length=200)


LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


@app.post("/api/setup")
def setup(body: SetupIn, request: Request, response: Response):
    """First-run account creation. Only works while there are NO users, and only from this computer."""
    if auth.has_users():
        raise HTTPException(403, "الحساب الأول موجود مسبقاً. سجّل الدخول.")
    host = client_host(request)
    if host not in LOCAL_HOSTS:
        raise HTTPException(403, "إنشاء الحساب الأول مسموح من هذا الجهاز فقط.")
    auth.create_user(body.username, body.password, body.display or body.username)
    token = auth.login(body.username, body.password, host)
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=auth.SESSION_DAYS * 86400)
    return {"ok": True}


MAX_USERS = 5


@app.get("/api/users")
def users_list(u=Depends(current_user)):
    return db.q("SELECT id, username, display, created_at FROM users ORDER BY id")


@app.post("/api/users")
def users_add(body: SetupIn, u=Depends(current_user)):
    if db.q1("SELECT COUNT(*) n FROM users")["n"] >= MAX_USERS:
        raise HTTPException(400, "وصلت للحد الأقصى من الحسابات")
    if db.q1("SELECT id FROM users WHERE username=?", (body.username.lower(),)):
        raise HTTPException(400, "اسم المستخدم مستخدم مسبقاً")
    auth.create_user(body.username, body.password, body.display or body.username)
    return {"ok": True}


class PasswordIn(BaseModel):
    current: str
    new: str = Field(..., min_length=8, max_length=200)


@app.post("/api/password")
def change_password(body: PasswordIn, request: Request, u=Depends(current_user)):
    if not auth.login(u["username"], body.current, client_host(request)):
        raise HTTPException(400, "كلمة المرور الحالية غير صحيحة")
    auth.set_password(u["username"], body.new)
    return {"ok": True}


# Desktop mode: the launcher makes a fresh random secret on every start, gives it to this server
# (environment) and to the app window it opens. The server listens on 127.0.0.1 only.
class DesktopIn(BaseModel):
    token: str = Field(..., min_length=20, max_length=200)


@app.post("/api/desktop-login")
def desktop_login(body: DesktopIn, request: Request, response: Response):
    import hmac
    import os
    host = client_host(request)
    expected = os.environ.get("AURIVEX_DESKTOP_TOKEN", "")
    if not expected or host not in LOCAL_HOSTS or not hmac.compare_digest(body.token, expected):
        raise HTTPException(403, "دخول سطح المكتب غير متاح")
    uid = auth.ensure_local_owner(os.environ.get("AURIVEX_OWNER_NAME") or None)
    token = auth.session_for_user(uid)
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=auth.SESSION_DAYS * 86400)
    return {"ok": True}


class ProfileIn(BaseModel):
    display: str = Field(..., min_length=1, max_length=40)


@app.post("/api/profile")
def profile(body: ProfileIn, u=Depends(current_user)):
    with db.tx() as c:
        c.execute("UPDATE users SET display=? WHERE id=?", (body.display.strip(), u["id"]))
    return {"ok": True}


@app.get("/api/me")
def me(u=Depends(current_user)):
    return u


@app.get("/api/status")
def status():
    import os
    from . import cloudhost
    return {"version": __version__, "has_users": auth.has_users(), "clock_offset": round(clock.offset(), 1),
            "cloud": cloudhost.enabled(), "standby": cloudhost.standby() if cloudhost.enabled() else False,
            "desktop": bool(os.environ.get("AURIVEX_DESKTOP_TOKEN"))}


@app.get("/api/learning")
def learning_report(user=Depends(current_user)):
    """The team's daily self-learning report: learned agent weights, walk-forward test, paused strategies."""
    from . import learning
    return {"report": db.kv_get("learn_report", {}) or {}, "weights": learning.weights()}


# --------------------------------------------------------------- overview
def _signal_rows(where: str, args: tuple = (), limit: int = 100) -> list[dict]:
    rows = db.q(f"SELECT * FROM signals {where} ORDER BY published_at DESC LIMIT ?", args + (limit,))
    out = []
    for r in rows:
        d = json.loads(r.pop("data"))
        d.update({k: r[k] for k in ("status", "closed_at", "exit_price", "r_result", "outcome", "ledger_hash")})
        from .risk import quality
        d["quality"] = quality(d)
        out.append(d)
    return out


def weather_cached() -> list[dict]:
    """Never blocks: the engine refreshes the weather board in the background."""
    return [dict(x) for x in engine.weather_board["items"]]


def ledger_track_record() -> dict:
    closed = db.q("SELECT r_result FROM signals WHERE status IN ('COMPLETED','EXPIRED') ORDER BY closed_at")
    return summarize([c["r_result"] for c in closed])


@app.get("/api/overview")
def overview(u=Depends(current_user)):
    w = weather_cached()
    counts = {k: sum(1 for x in w if x.get("status") == k) for k in ("good", "caution", "bad", "closed")}
    return clean({
        "weather": w, "weather_counts": counts, "weather_updated": engine.weather_board["updated"],
        "next_news": calendar.upcoming(hours=36, min_impact="High", back_hours=0.5)[:4],
        "active": _signal_rows("WHERE status='ACTIVE'"),
        "recent_closed": _signal_rows("WHERE status!='ACTIVE'", limit=10),
        "track_record": ledger_track_record(),
        "paper": paper.summary(u["id"]),
        "engine": engine.state, "validated": db.q1("SELECT COUNT(*) n FROM validations WHERE passed=1")["n"],
        "now": clock.now(),
    })


@app.get("/api/calendar")
def calendar_list(impact: str = "Medium", u=Depends(current_user)):
    if impact not in ("Low", "Medium", "High"):
        raise HTTPException(400, "مستوى غير معروف")
    calendar.refresh()
    return clean({"events": calendar.upcoming(hours=24 * 8, min_impact=impact, back_hours=24 * 3),
                  "rules": {"high_before": calendar.HIGH_BEFORE, "high_after": calendar.HIGH_AFTER}})


@app.get("/api/instruments")
def instruments(u=Depends(current_user)):
    import math
    return [{"symbol": i.symbol, "name_ar": i.name_ar, "name_en": i.name_en, "asset_class": i.asset_class,
             "decimals": max(0, int(round(-math.log10(i.pip)))) if i.pip < 1 else 0} for i in INSTRUMENTS]


@app.get("/api/scanner")
def scanner(u=Depends(current_user)):
    w = weather_cached()
    vals = db.q("SELECT symbol, timeframe, strategy, grade FROM validations WHERE passed=1")
    by_sym: dict[str, list] = {}
    for v in vals:
        by_sym.setdefault(v["symbol"], []).append(v)
    active = {}
    for s in db.q("SELECT symbol FROM signals WHERE status='ACTIVE'"):
        active[s["symbol"]] = active.get(s["symbol"], 0) + 1
    for x in w:
        x["validated"] = [{"tf": v["timeframe"], "strategy": STRATEGIES[v["strategy"]].name_ar, "grade": v["grade"]}
                          for v in by_sym.get(x["symbol"], [])]
        x["active_signals"] = active.get(x["symbol"], 0)
        score = {"good": 3, "caution": 1, "bad": 0, "closed": -1, "unknown": -1}[x.get("status", "unknown")]
        score += len(x["validated"]) * 0.5 + x["active_signals"] * 2
        x["opportunity"] = round(score, 1)
    return clean(sorted(w, key=lambda x: -x["opportunity"]))


@app.get("/api/chart/{symbol}/{tf}")
def chart(symbol: str, tf: str, u=Depends(current_user)):
    if symbol not in INSTRUMENT_MAP or tf not in config.TIMEFRAMES:
        raise HTTPException(404)
    f = engine.features(symbol, tf, max_age=120).tail(500)
    t = [int(x.timestamp()) for x in f.index]  # unit-safe (pandas may store us or ns)

    def series(col):
        return [{"time": a, "value": float(b)} for a, b in zip(t, f[col]) if pd.notna(b)]

    candles = [{"time": a, "open": float(o), "high": float(h), "low": float(l), "close": float(c)}
               for a, o, h, l, c in zip(t, f["open"], f["high"], f["low"], f["close"])]
    sigs = _signal_rows("WHERE symbol=? AND timeframe=?", (symbol, tf), limit=50)
    return clean({"candles": candles, "ema20": series("ema20"), "ema50": series("ema50"), "ema200": series("ema200"),
                  "signals": sigs, "weather": engine.weather(symbol, tf if tf in ("1h", "4h", "1d") else "1h")})


@app.get("/api/signals")
def signals(status: str = "all", u=Depends(current_user)):
    if status == "active":
        return clean(_signal_rows("WHERE status='ACTIVE'"))
    if status == "closed":
        return clean(_signal_rows("WHERE status!='ACTIVE'", limit=300))
    return clean(_signal_rows("", limit=300))


@app.get("/api/signals/{sid}")
def signal(sid: str, u=Depends(current_user)):
    rows = _signal_rows("WHERE id=?", (sid,), 1)
    if not rows:
        raise HTTPException(404)
    return clean(rows[0])


@app.get("/api/notrade")
def notrade(u=Depends(current_user)):
    rows = db.q("SELECT * FROM no_trade ORDER BY created_at DESC LIMIT 60")
    for r in rows:
        r["data"] = json.loads(r["data"])
        r["name_ar"] = INSTRUMENT_MAP[r["symbol"]].name_ar if r["symbol"] in INSTRUMENT_MAP else r["symbol"].replace("USD", "")
        r["strategy_ar"] = STRATEGIES[r["strategy"]].name_ar if r["strategy"] in STRATEGIES else r["strategy"]
    return clean(rows)


# --------------------------------------------------------------- watch (رصد)
@app.get("/api/watch")
def watch_group(group: str = "gold", u=Depends(current_user)):
    if group not in config.WATCH_GROUPS:
        raise HTTPException(404, "مجموعة غير معروفة")
    return clean(watch.watch(group))


@app.get("/api/watch/groups")
def watch_groups(u=Depends(current_user)):
    return [{"id": k, "name_ar": v["name_ar"], "count": len(config.group_symbols(k))} for k, v in config.WATCH_GROUPS.items()]


@app.get("/api/signals/{sid}/size")
def signal_size(sid: str, u=Depends(current_user)):
    rows = _signal_rows("WHERE id=?", (sid,), 1)
    if not rows:
        raise HTTPException(404)
    s = settings.get()
    from . import extras
    k = extras.quality_factor(rows[0]) if s.get("risk_by_quality", True) else 1.0
    out = risk.suggest(rows[0]["symbol"], rows[0]["entry"], rows[0]["stop"], s["balance"], s["risk_pct"] * k)
    out.update(balance=s["balance"], account_risk=s["risk_pct"] * k, quality_factor=k)
    return clean(out)


@app.get("/api/signals/{sid}/stage")
def signal_stage(sid: str, u=Depends(current_user)):
    """Trade companion: where this trade stands now (wait / enter / at TP1 / closed / cancelled)."""
    from . import pricewatch
    rows = _signal_rows("WHERE id=?", (sid,), 1)
    if not rows:
        raise HTTPException(404)
    s = rows[0]
    st = (db.kv_get(pricewatch.STATE_KEY, {}) or {}).get(sid, {})
    live = pricewatch.last_prices.get(s["symbol"], {}).get("price")
    if s["status"] != "ACTIVE":
        stage = "closed"
    elif st.get("cancel_sent"):
        stage = "cancelled"
    elif st.get("manage_sent"):
        stage = "tp1"
    elif st.get("cls") == "in_zone" or st.get("entries"):
        stage = "enter"
    else:
        stage = "wait"
    return clean({"stage": stage, "price": live, "cls": st.get("cls")})


@app.get("/api/signals/{sid}/timemachine")
def signal_timemachine(sid: str, u=Depends(current_user)):
    rows = _signal_rows("WHERE id=?", (sid,), 1)
    if not rows:
        raise HTTPException(404)
    return clean(watch.time_machine_for(rows[0]) or {})


# --------------------------------------------------------------- switches + alerts
@app.get("/api/settings")
def settings_get(u=Depends(current_user)):
    from .strategies import STRATEGIES
    s = settings.get()
    return {"settings": s,
            "groups": [{"id": g, "name_ar": config.WATCH_GROUPS[g]["name_ar"], "count": len(config.group_symbols(g))}
                       for g in settings.SCAN_GROUPS],
            "strategies": [{"id": k, "name_ar": v.name_ar, "idea_ar": v.idea_ar} for k, v in STRATEGIES.items()],
            "alert_kinds": settings.ALERT_KINDS}


@app.post("/api/settings")
def settings_set(body: dict, u=Depends(current_user)):
    return {"settings": settings.update(body)}


@app.get("/api/alerts")
def alerts(since: int = 0, u=Depends(current_user)):
    items = notify.feed_since(since)
    return {"items": items[-30:], "last": items[-1]["id"] if items else since}


class TokenIn(BaseModel):
    token: str = Field(..., min_length=20, max_length=200)


@app.get("/api/telegram")
def telegram_get(u=Depends(current_user)):
    return notify.tg_public()


@app.post("/api/telegram/token")
def telegram_token(body: TokenIn, u=Depends(current_user)):
    r = notify.tg_set_token(body.token)
    if not r["ok"]:
        raise HTTPException(400, r["error"])
    return r


@app.post("/api/telegram/code")
def telegram_code(u=Depends(current_user)):
    return {"pair_code": notify.tg_new_code()}


@app.post("/api/telegram/test")
def telegram_test(u=Depends(current_user)):
    n = notify.tg_send("🔔 Aurivex: تجربة إشعار. إذا وصلتك هذه الرسالة بصوت، فالتنبيهات تعمل.")
    if not n:
        raise HTTPException(400, "لم تصل الرسالة. تأكد من الرمز ومن ربط جوال واحد على الأقل.")
    return {"sent": n}


@app.delete("/api/telegram/chat/{chat_id}")
def telegram_remove(chat_id: str, u=Depends(current_user)):
    notify.tg_remove_chat(chat_id)
    return {"ok": True}


class GroupsIn(BaseModel):
    groups: list[str] = Field(default_factory=list, max_length=6)


@app.post("/api/telegram/chat/{chat_id}/groups")
def telegram_groups(chat_id: str, body: GroupsIn, u=Depends(current_user)):
    """Which markets this phone gets alerts for (empty = all)."""
    if not notify.tg_set_groups(chat_id, body.groups):
        raise HTTPException(404)
    return {"ok": True}


# --------------------------------------------------------------- v1.4: reports, price alerts, ledger print
@app.get("/api/reports")
def reports(u=Depends(current_user)):
    from . import extras
    return clean({"week": extras.strategy_report(7), "month": extras.strategy_report(30),
                  "corr": extras.correlations(), "cot": extras.gold_cot()})


class PriceAlertIn(BaseModel):
    symbol: str
    price: float = Field(..., gt=0)
    note: str = Field("", max_length=80)


@app.get("/api/pricealerts")
def pricealerts(u=Depends(current_user)):
    from . import extras
    return extras.price_alerts()


@app.post("/api/pricealerts")
def pricealert_add(body: PriceAlertIn, u=Depends(current_user)):
    from . import extras
    if body.symbol not in INSTRUMENT_MAP:
        raise HTTPException(404, "سوق غير معروف")
    return extras.add_price_alert(body.symbol, body.price, body.note)


@app.delete("/api/pricealerts/{aid}")
def pricealert_remove(aid: int, u=Depends(current_user)):
    from . import extras
    extras.remove_price_alert(aid)
    return {"ok": True}


@app.get("/api/ledger/print")
def ledger_print(u=Depends(current_user)):
    """A printable page of the sealed ledger: open it and choose «Save as PDF»."""
    import datetime as _dt
    import html as _h
    from fastapi.responses import HTMLResponse
    tr, v = ledger_track_record(), ledger.verify()
    rows = db.q("SELECT symbol, timeframe, strategy, direction, entry, stop, target, rr, grade, status, outcome, published_at, data, ledger_hash "
                "FROM signals ORDER BY published_at DESC LIMIT 500")
    body = []
    for r in rows:
        d = json.loads(r["data"])
        when = _dt.datetime.utcfromtimestamp(r["published_at"]).strftime("%Y-%m-%d %H:%M")
        res = "نشطة" if r["status"] == "ACTIVE" else ("ربح" if r["outcome"] == "win" else "خسارة") + f" {float(d.get('r_result') or 0):+.2f}R"
        body.append(f"<tr><td>{when}</td><td>{_h.escape(d.get('name_ar', r['symbol']))}</td><td>{r['timeframe']}</td><td>{'شراء' if r['direction'] == 1 else 'بيع'}</td>"
                    f"<td>{r['entry']:.6g}</td><td>{r['stop']:.6g}</td><td>{r['target']:.6g}</td><td>1:{r['rr']}</td><td>{r['grade']}</td><td>{res}</td>"
                    f"<td class='h'>{(r['ledger_hash'] or '')[:12]}</td></tr>")
    page = f"""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>سجل Aurivex المختوم</title>
<style>body{{font-family:Tajawal,Segoe UI,Tahoma,sans-serif;margin:24px;color:#111}}h1{{margin:0}}table{{width:100%;border-collapse:collapse;font-size:12px;margin-top:14px}}
td,th{{border-bottom:1px solid #ddd;padding:5px;text-align:start}}th{{background:#f4f1e6}}.h{{font-family:Consolas,monospace;color:#777}}.btn{{padding:8px 16px;border-radius:10px;border:0;background:#C9A227;font-weight:700}}
@media print{{.btn{{display:none}}}}</style></head><body>
<button class="btn" onclick="print()">حفظ PDF / طباعة</button>
<h1>سجل Aurivex المختوم</h1><p>السلسلة: {'سليمة ✓' if v.get('ok') else 'تحتاج فحصاً'} · {tr.get('n', 0)} إشارة مغلقة · فوز {float(tr.get('win_rate') or 0):.0%} · صافي {float(tr.get('total_r') or 0):+.1f}R · {_dt.datetime.utcnow():%Y-%m-%d}</p>
<table><tr><th>الوقت (UTC)</th><th>السوق</th><th>الإطار</th><th>الاتجاه</th><th>الدخول</th><th>الوقف</th><th>الهدف</th><th>R:R</th><th>الدرجة</th><th>النتيجة</th><th>البصمة</th></tr>{''.join(body)}</table>
<p style="color:#777;font-size:11px">تحليل آلي وليس نصيحة استثمارية. كل سطر مختوم في سلسلة SHA-256 لا تُعدَّل.</p></body></html>"""
    return HTMLResponse(page)


@app.post("/api/alerts/test")
def alerts_test(u=Depends(current_user)):
    return notify.push("system", "🔔 تجربة تنبيه", "هكذا يظهر التنبيه مع الصوت داخل التطبيق.", telegram=False)


# --------------------------------------------------------------- live prices + pro chart data
@app.get("/api/quotes")
def quotes_all(u=Depends(current_user)):
    from . import quotes
    return clean(quotes.snapshot())


@app.get("/api/candles/{symbol}/{tf}")
def candles(symbol: str, tf: str, n: int = 800, u=Depends(current_user)):
    """Raw OHLCV for the analysis chart (indicators are drawn in the browser) + Aurivex levels."""
    from .data.market import get_bars
    if symbol not in INSTRUMENT_MAP or tf not in config.TIMEFRAMES:
        raise HTTPException(404)
    df = get_bars(symbol, tf).tail(max(100, min(3000, n)))
    t = [int(x.timestamp()) for x in df.index]
    rows = [{"time": a, "open": float(o), "high": float(h), "low": float(lo), "close": float(c), "volume": float(v or 0)}
            for a, o, h, lo, c, v in zip(t, df["open"], df["high"], df["low"], df["close"], df["volume"])]
    sigs = _signal_rows("WHERE symbol=? AND (status='ACTIVE' OR timeframe=?)", (symbol, tf), limit=30)
    return clean({"candles": rows, "signals": sigs, "tf": tf})


# --------------------------------------------------------------- new coin monitor
@app.get("/api/newcoins")
def newcoins_get(u=Depends(current_user)):
    from . import newcoins
    return clean({**newcoins.last(), "dynamic": db.kv_get(newcoins.KEY_DYNAMIC, []) or [], "max": newcoins.MAX_DYNAMIC})


@app.post("/api/newcoins/scan")
def newcoins_scan(u=Depends(current_user)):
    from . import newcoins
    return clean(newcoins.scan(auto_add=True))


class CoinIn(BaseModel):
    symbol: str = Field(..., max_length=30)


@app.post("/api/newcoins/add")
def newcoins_add(body: CoinIn, u=Depends(current_user)):
    from . import newcoins
    row = next((r for r in newcoins.last().get("rows", []) if r["symbol"] == body.symbol), None)
    if not row:
        raise HTTPException(404, "العملة غير موجودة في آخر فحص")
    if row["verdict"] == "risky":
        raise HTTPException(400, "هذه العملة صُنّفت «خطرة». لا أدخلها النظام لحمايتك.")
    return {"ok": newcoins.add(row)}


@app.post("/api/newcoins/remove")
def newcoins_remove(body: CoinIn, u=Depends(current_user)):
    from . import newcoins
    return {"ok": newcoins.remove(body.symbol)}


# --------------------------------------------------------------- chat
class ChatIn(BaseModel):
    text: str = Field(..., max_length=300)


@app.get("/api/chat")
def chat_get(u=Depends(current_user)):
    from . import chat
    return clean({"messages": chat.history(), "alerts": notify.feed_since(0)[-60:]})


@app.post("/api/chat")
def chat_post(body: ChatIn, u=Depends(current_user)):
    from . import chat
    return clean({"messages": chat.answer(body.text, u["id"])})


# --------------------------------------------------------------- WhatsApp + problems
class WaIn(BaseModel):
    phone: str = Field(..., min_length=6, max_length=20)
    apikey: str = Field(..., min_length=3, max_length=40)
    name: str | None = Field(None, max_length=30)


@app.get("/api/whatsapp")
def wa_get(u=Depends(current_user)):
    return {**notify.wa_public(), "delivery": {k: v for k, v in notify.DELIVERY.items() if k.startswith("wa")}}


@app.post("/api/whatsapp")
def wa_post(body: WaIn, request: Request, u=Depends(current_user)):
    if client_host(request) not in LOCAL_HOSTS:
        raise HTTPException(403, "هذا الإعداد من الكمبيوتر فقط")
    notify.wa_add(body.phone, body.apikey, body.name or "")
    n = notify.wa_welcome(body.phone, body.name or "")
    return {"ok": True, "sent": n}


@app.delete("/api/whatsapp")
def wa_delete(request: Request, u=Depends(current_user)):
    if client_host(request) not in LOCAL_HOSTS:
        raise HTTPException(403, "هذا الإعداد من الكمبيوتر فقط")
    notify.wa_clear()
    return {"ok": True}


@app.get("/api/problems")
def problems(u=Depends(current_user)):
    from . import healthwatch
    return {"problems": healthwatch.problems_now}


def _download_links() -> list[dict]:
    """Where a phone can fetch the app file right now: the public tunnel link, or the home Wi-Fi."""
    import os
    import socket
    from . import tunnel
    out = []
    if tunnel.state.get("url"):
        out.append({"kind": "tunnel", "url": tunnel.state["url"] + "/dl/Aurivex-Android.apk"})
    if os.environ.get("AURIVEX_LAN") == "1" or os.environ.get("AURIVEX_HOST") == "0.0.0.0":
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                ip = info[4][0]
                if not ip.startswith(("127.", "169.254.")):
                    out.append({"kind": "lan", "url": f"http://{ip}:{os.environ.get('AURIVEX_PORT', '8800')}/dl/Aurivex-Android.apk"})
                    break
        except Exception:
            pass
    return out


@app.get("/api/phoneapp")
def phoneapp(u=Depends(current_user)):
    from . import cloudsync, feed
    repo = db.kv_get(cloudsync.ENGINE_KEY)
    apk = config.ROOT / "mobile" / "dist" / "Aurivex-Android.apk"
    tg = notify.tg_config()
    return {"code": feed.phone_code(), "repo": repo, "apk": apk.exists(),
            "apk_mb": round(apk.stat().st_size / 1e6, 1) if apk.exists() else None,
            "apk_built": apk.stat().st_mtime + clock.offset() if apk.exists() else None,
            "apk_path": str(apk), "tg_phones": len(tg["chats"]) if tg["token"] else 0,
            "dl": _download_links(),
            "last_publish": (feed._state["last_publish"] or 0) + clock.offset() if feed._state["last_publish"] else None,
            "error": feed._state["error"]}


@app.post("/api/phoneapp/publish")
def phoneapp_publish(u=Depends(current_user)):
    from . import feed
    return {"ok": feed.publish_repo(force=True)}


@app.get("/dl/Aurivex-Android.apk")
def phoneapp_download():
    apk = config.ROOT / "mobile" / "dist" / "Aurivex-Android.apk"
    if not apk.exists():
        raise HTTPException(404, "not built yet")
    return FileResponse(apk, media_type="application/vnd.android.package-archive", filename="Aurivex-Android.apk")


@app.post("/api/phoneapp/send")
def phoneapp_send(request: Request, u=Depends(current_user)):
    """The owner presses this on the laptop: the bot sends the app file to the linked phones."""
    if client_host(request) not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "من الكمبيوتر فقط")
    apk = config.ROOT / "mobile" / "dist" / "Aurivex-Android.apk"
    if not apk.exists():
        raise HTTPException(404, "ملف التطبيق غير موجود بعد")
    n = notify.tg_send_file(str(apk), "📲 تطبيق Aurivex للجوال. اضغط الملف ثم «تثبيت». بعد الفتح اكتب رمز الجوال الظاهر في الكمبيوتر.")
    if not n:
        raise HTTPException(502, "لم يُرسل: تأكد أن بوت تيليجرام مربوط بجوالك")
    return {"sent": n}


@app.get("/api/riskstate")
def riskstate(u=Depends(current_user)):
    """'Your risk now' panel: account limits + what the open signals bet on (currencies/buckets)."""
    from .agents import legs, MAX_ACTIVE
    st = paper.risk_state(u["id"])
    act = db.q("SELECT symbol, direction FROM signals WHERE status='ACTIVE'")
    load: dict[str, int] = {}
    for s in act:
        if s["symbol"] not in INSTRUMENT_MAP:
            continue  # a coin the monitor removed
        for k, v in legs(s["symbol"], INSTRUMENT_MAP[s["symbol"]].asset_class, s["direction"]).items():
            load[k] = load.get(k, 0) + v
    st.update(active_signals=len(act), max_active=MAX_ACTIVE,
              exposure=[{"leg": k, "net": v} for k, v in sorted(load.items(), key=lambda kv: -abs(kv[1])) if v])
    return clean(st)


@app.get("/api/calibration")
def calibration(u=Depends(current_user)):
    """Is the quality grade honest? Expected win rate (lab, out-of-sample) vs the real sealed results."""
    rows = db.q("SELECT grade, strategy, data, outcome, r_result FROM signals WHERE status IN ('COMPLETED','EXPIRED')")
    by: dict[str, dict] = {}
    for r in rows:
        exp = json.loads(r["data"]).get("stats", {}).get("win_rate")
        for key in ("grade:" + (r["grade"] or "?"), "strategy:" + r["strategy"]):
            b = by.setdefault(key, {"n": 0, "wins": 0, "exp": [], "r": 0.0})
            b["n"] += 1
            b["wins"] += r["outcome"] == "win"
            b["r"] += r["r_result"] or 0
            if exp is not None:
                b["exp"].append(exp)
    out = []
    from .strategies import STRATEGIES
    for k, b in by.items():
        kind, name = k.split(":", 1)
        out.append({"kind": kind, "name": name, "name_ar": STRATEGIES[name].name_ar if kind == "strategy" and name in STRATEGIES else f"الدرجة {name}",
                    "n": b["n"], "actual": b["wins"] / b["n"], "expected": sum(b["exp"]) / len(b["exp"]) if b["exp"] else None,
                    "total_r": b["r"]})
    out.sort(key=lambda x: (x["kind"], x["name"]))
    return clean({"rows": out, "closed": len(rows)})


@app.get("/api/health")
def health(u=Depends(current_user)):
    """Data sources and services: is everything Aurivex depends on working right now?"""
    from . import cloudhost, pricewatch, tunnel
    from .data.providers import HEALTH
    names = {"data-api.binance.vision": "Binance (كريبتو وميم)", "query1.finance.yahoo.com": "Yahoo (ذهب، فوركس، مؤشرات)"}
    now = clock.now()
    srcs = []
    for host, label in names.items():
        h = HEALTH.get(host, {})
        last_ok = h.get("ok")
        status = "ok" if last_ok and (not h.get("err") or h["ok"] >= h["err"]) else ("down" if h.get("err") else "idle")
        off = clock.offset()  # HEALTH uses this PC's clock; the UI uses corrected time
        srcs.append({"name": label, "status": status, "last_ok": last_ok + off if last_ok else None,
                     "error": h.get("error"), "calls": h.get("calls", 0)})
    cal_ts = db.kv_get("calendar_updated") or None
    sc = engine.state["scan"]
    tg = notify.tg_public()
    return clean({
        "sources": srcs,
        "engine": {"last_cycle": sc.get("last_cycle"), "duration": sc.get("last_duration"), "errors": sc.get("errors", []),
                   "standby": sc.get("standby", False), "stale": bool(sc.get("last_cycle") and now - sc["last_cycle"] > 3 * config.SCAN_INTERVAL_SECONDS)},
        "calendar": {"events": db.q1("SELECT COUNT(*) n FROM events WHERE ts > ?", (now,))["n"], "updated": cal_ts},
        "telegram": {"configured": tg["configured"], "phones": len(tg["chats"]), "polling": tg["polling"]},
        "pricewatch": {"tracked": len(pricewatch.last_prices)},
        "tunnel": {"url": tunnel.state.get("url"), "running": tunnel.state.get("running")},
        "cloud": {"host": cloudhost.enabled()},
        "ledger": ledger.verify(),
        "now": now})


@app.get("/api/prices")
def prices(u=Depends(current_user)):
    from . import pricewatch
    return pricewatch.last_prices


@app.get("/api/phone")
def phone_info(request: Request, u=Depends(current_user)):
    """How to open Aurivex from a phone on the same Wi-Fi."""
    import os
    import socket
    ips = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith(("127.", "169.254.")) and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    lan = db.kv_get("lan_enabled", False)
    port = request.url.port or 8800
    from . import tunnel
    return {"lan_enabled": bool(lan), "urls": [f"http://{ip}:{port}" for ip in ips], "username": u["username"],
            "tunnel": {"available": tunnel.available(), "enabled": tunnel.enabled(), **tunnel.state},
            "listening_lan": os.environ.get("AURIVEX_LAN") == "1"}


class LanIn(BaseModel):
    enabled: bool


@app.post("/api/phone/lan")
def phone_lan(body: LanIn, request: Request, u=Depends(current_user)):
    host = client_host(request)
    if host not in LOCAL_HOSTS:
        raise HTTPException(403, "هذا الإعداد من الكمبيوتر فقط")
    db.kv_set("lan_enabled", bool(body.enabled))
    return {"ok": True, "restart": True}


@app.post("/api/phone/tunnel")
def phone_tunnel(body: LanIn, request: Request, u=Depends(current_user)):
    import os
    from . import tunnel
    if client_host(request) not in LOCAL_HOSTS:
        raise HTTPException(403, "هذا الإعداد من الكمبيوتر فقط")
    db.kv_set(tunnel.KEY, bool(body.enabled))
    if body.enabled:
        tunnel.start(int(os.environ.get("AURIVEX_PORT", "8800")))
    else:
        tunnel.stop()
    return {"ok": True}


class RenderIn(BaseModel):
    key: str | None = Field(None, max_length=200)


@app.get("/api/cloudhost")
def cloudhost_status(u=Depends(current_user)):
    from . import rendersetup
    return rendersetup.status()


@app.post("/api/cloudhost/setup")
def cloudhost_setup(body: RenderIn, request: Request, u=Depends(current_user)):
    from . import rendersetup
    if client_host(request) not in LOCAL_HOSTS:
        raise HTTPException(403, "هذا الإعداد من الكمبيوتر فقط")
    r = rendersetup.setup(body.key)
    if not r["ok"]:
        raise HTTPException(400, r["error"])
    return r


class LocalPwIn(BaseModel):
    new: str = Field(..., min_length=8, max_length=200)


@app.post("/api/password/local")
def local_password(body: LocalPwIn, request: Request, u=Depends(current_user)):
    """On the computer itself (desktop mode), set the phone password without the old one."""
    import os
    host = client_host(request)
    if host not in LOCAL_HOSTS or not os.environ.get("AURIVEX_DESKTOP_TOKEN"):
        raise HTTPException(403, "هذا الإعداد من الكمبيوتر فقط")
    auth.set_password(u["username"], body.new)
    return {"ok": True}


# --------------------------------------------------------------- lab
@app.get("/api/lab")
def lab(u=Depends(current_user)):
    rows = db.q("SELECT key, symbol, timeframe, strategy, objective, grade, passed, data, updated_at FROM validations")
    out = []
    for r in rows:
        d = json.loads(r["data"])
        out.append({"key": r["key"], "symbol": r["symbol"], "name_ar": INSTRUMENT_MAP[r["symbol"]].name_ar if r["symbol"] in INSTRUMENT_MAP else r["symbol"].replace("USD", ""),
                    "timeframe": r["timeframe"], "strategy": r["strategy"], "strategy_ar": STRATEGIES[r["strategy"]].name_ar,
                    "grade": r["grade"], "passed": bool(r["passed"]), "stats": d["stats"], "gate": d["gate"],
                    "live_params": d["live_params"], "objective": r["objective"], "updated_at": r["updated_at"]})
    out.sort(key=lambda x: (not x["passed"], x["grade"], -x["stats"]["expectancy"]))
    return clean({"rows": out, "state": engine.state["validation"],
                  "strategies": {k: {"name_ar": v.name_ar, "idea_ar": v.idea_ar} for k, v in STRATEGIES.items()}})


@app.get("/api/lab/detail")
def lab_detail(key: str, u=Depends(current_user)):
    r = db.q1("SELECT data FROM validations WHERE key=?", (key,))
    if not r:
        raise HTTPException(404)
    return clean(json.loads(r["data"]))


class LabRun(BaseModel):
    objective: str = Field("precision", pattern="^(precision|expectancy)$")


@app.post("/api/lab/run")
def lab_run(body: LabRun, u=Depends(current_user)):
    if engine.state["validation"]["running"]:
        return {"ok": False, "message": "الاختبار يعمل حالياً"}
    db.kv_set("objective", body.objective)
    threading.Thread(target=engine.run_validation, kwargs={"objective": body.objective}, daemon=True).start()
    return {"ok": True}


# --------------------------------------------------------------- ledger
@app.get("/api/ledger")
def ledger_list(u=Depends(current_user)):
    return clean({"verify": ledger.verify(), "entries": ledger.recent(150), "track_record": ledger_track_record()})


# --------------------------------------------------------------- paper
@app.get("/api/paper")
def paper_get(u=Depends(current_user)):
    return clean(paper.summary(u["id"]))


class TakeIn(BaseModel):
    signal_id: str
    risk_pct: float | None = Field(None, gt=0, le=5)


@app.post("/api/paper/take")
def paper_take(body: TakeIn, u=Depends(current_user)):
    r = paper.take(u["id"], body.signal_id, body.risk_pct)
    if "error" in r:
        raise HTTPException(400, r["error"])
    return r


class CloseIn(BaseModel):
    price: float


@app.post("/api/paper/close/{trade_id}")
def paper_close(trade_id: int, body: CloseIn, u=Depends(current_user)):
    r = paper.close_manual(u["id"], trade_id, body.price)
    if "error" in r:
        raise HTTPException(400, r["error"])
    return r


class PaperSettings(BaseModel):
    risk_pct: float | None = Field(None, gt=0, le=5)
    prop: dict | None = None
    reset_balance: float | None = Field(None, gt=0)


@app.post("/api/paper/settings")
def paper_settings(body: PaperSettings, u=Depends(current_user)):
    return clean(paper.update_settings(u["id"], body.risk_pct, body.prop, body.reset_balance))


# --------------------------------------------------------------- journal (real trades)
class JournalIn(BaseModel):
    symbol: str
    direction: int = Field(..., ge=-1, le=1)
    entry: float
    stop: float | None = None
    target: float | None = None
    exit: float | None = None
    lots: float | None = None
    risk_pct: float | None = None
    opened_at: str
    closed_at: str | None = None
    pnl: float | None = None
    signal_id: str | None = None
    notes: str | None = Field(None, max_length=2000)


@app.get("/api/journal")
def journal_list(u=Depends(current_user)):
    rows = db.q("SELECT * FROM journal WHERE user_id=? ORDER BY opened_at DESC", (u["id"],))
    for r in rows:
        r["mistakes"] = json.loads(r["mistakes"] or "[]")
    pnl = [r["pnl"] for r in rows if r["pnl"] is not None]
    wins = sum(1 for p in pnl if p > 0)
    counts: dict[str, int] = {}
    for r in rows:
        for m in r["mistakes"]:
            k = m.split(":")[0]
            counts[k] = counts.get(k, 0) + 1
    return clean({"rows": rows, "total_pnl": sum(pnl), "n": len(pnl), "win_rate": wins / len(pnl) if pnl else 0,
                  "mistake_counts": counts})


@app.post("/api/journal")
def journal_add(body: JournalIn, u=Depends(current_user)):
    if body.symbol not in INSTRUMENT_MAP:
        raise HTTPException(400, "رمز غير معروف")
    history = db.q("SELECT * FROM journal WHERE user_id=?", (u["id"],))
    entry = body.model_dump()
    mistakes = risk.detect_mistakes(entry, history)
    with db.tx() as c:
        c.execute("INSERT INTO journal(user_id,symbol,direction,entry,stop,target,exit,lots,risk_pct,opened_at,closed_at,pnl,"
                  "signal_id,notes,mistakes,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (u["id"], body.symbol, body.direction, body.entry, body.stop, body.target, body.exit, body.lots,
                   body.risk_pct, body.opened_at, body.closed_at, body.pnl, body.signal_id, body.notes,
                   json.dumps(mistakes, ensure_ascii=False), clock.now()))
    return {"ok": True, "mistakes": mistakes}


@app.delete("/api/journal/{jid}")
def journal_delete(jid: int, u=Depends(current_user)):
    with db.tx() as c:
        c.execute("DELETE FROM journal WHERE id=? AND user_id=?", (jid, u["id"]))
    return {"ok": True}


# --------------------------------------------------------------- risk tools
class SizeIn(BaseModel):
    symbol: str
    balance: float = Field(..., gt=0)
    risk_pct: float = Field(..., gt=0, le=10)
    entry: float
    stop: float


@app.post("/api/risk/size")
def risk_size(body: SizeIn, u=Depends(current_user)):
    if body.symbol not in INSTRUMENT_MAP:
        raise HTTPException(400, "رمز غير معروف")
    return risk.position_size(body.symbol, body.balance, body.risk_pct, body.entry, body.stop)


class RuinIn(BaseModel):
    win_rate: float = Field(..., gt=0, lt=1)
    avg_win_r: float = Field(..., gt=0)
    avg_loss_r: float = Field(1.0, gt=0)
    risk_pct: float = Field(..., gt=0, le=20)


@app.post("/api/risk/ruin")
def risk_ruin(body: RuinIn, u=Depends(current_user)):
    return risk.ruin(body.win_rate, body.avg_win_r, body.avg_loss_r, body.risk_pct)


# --------------------------------------------------------------- engine control
@app.post("/api/engine/scan")
def engine_scan(u=Depends(current_user)):
    if engine.state["scan"]["running"]:
        return {"ok": False, "message": "المسح يعمل حالياً"}
    threading.Thread(target=engine.scan_all, daemon=True).start()
    return {"ok": True}


# --------------------------------------------------------------- unified accounts (demo first)
class AccIn(BaseModel):
    name: str = Field("", max_length=40)
    market: str
    broker: str
    mode: str | None = None
    balance: float | None = Field(None, gt=0, lt=1e9)
    secret: dict | None = None
    auto_on: bool = False      # start trading on it by itself once it is connected


class AccPatch(BaseModel):
    name: str | None = Field(None, max_length=40)
    signals_on: bool | None = None
    auto_on: bool | None = None
    risk: dict | None = None
    prop: dict | None = None
    balance: float | None = Field(None, gt=0, lt=1e9)


class LinkIn(BaseModel):
    secret: dict


class RealIn(BaseModel):
    enabled: bool
    phrase: str = Field("", max_length=80)


def _to_cloud(cmd: dict, done: str) -> dict:
    """Laptop with the cloud as the engine: send the change to the cloud (encrypted relay); it applies in ~5 min."""
    from . import remote
    if not remote.send(cmd):
        raise HTTPException(502, "تعذّر إرسال الأمر للسحابة. تأكد من الإنترنت وحاول مرة أخرى.")
    return {"ok": True, "queued": True, "message": done}


def _acc_or_400(r: dict):
    if isinstance(r, dict) and r.get("error"):
        raise HTTPException(400, r["error"])
    return clean(r)


@app.get("/api/brokers")
def brokers_get(u=Depends(current_user)):
    from . import accounts
    return {"brokers": accounts.BROKERS, "markets": accounts.MARKETS}


@app.get("/api/accounts")
def accounts_get(u=Depends(current_user)):
    from . import accounts, growth
    rows = accounts.list_for(u["id"])
    real = accounts.real_status(u["id"])
    cv = accounts.cloud_view()   # cloud first: the 24/7 cloud owns accounts, balances, positions and logs
    snap = cv.get(f"accounts:{u['id']}")
    try:
        plan = growth.plan(u["id"])
    except Exception:            # the accounts screen must open even if the plan cannot be computed
        log.warning("growth plan failed", exc_info=True)
        plan = None
    if snap and isinstance(snap.get("accounts"), list):
        plan = snap.get("growth")
        rows = [dict(a, from_cloud=True) for a in snap["accounts"]]
        real = snap.get("real") or real
    from . import settings as _st
    st = _st.get()
    return clean({"accounts": rows, "growth": plan, "real": real, "cloud_exec": not accounts.executes_here(),
                  "robot_on": st.get("robot_on", True), "ntfy_push": st.get("ntfy_push", False), "alerts": st.get("alerts", {}),
                  "alert_kinds": _st.ALERT_KINDS, "ntfy_topic": notify.ntfy_topic(),
                  "cloud_ts": cv.get("_ts") if cv else None})


@app.post("/api/accounts")
def accounts_post(body: AccIn, u=Depends(current_user)):
    from . import accounts
    if not accounts.executes_here():
        return _to_cloud({"action": "acct_create", "user_id": u["id"], "name": body.name, "market": body.market,
                          "broker": body.broker, "mode": body.mode, "balance": body.balance, "secret": body.secret or None,
                          "auto_on": body.auto_on},
                         "أُرسل للسحابة: يظهر الحساب خلال 5 دقائق تقريباً")
    r = accounts.create(u["id"], body.name, body.market, body.broker, body.mode, body.balance, body.secret or None)
    if not r.get("error") and body.auto_on:
        accounts.want_auto(r["id"])
    if not r.get("error") and body.secret:
        r = accounts.verify(r["id"])
    elif not r.get("error") and body.auto_on:
        r = accounts.update(r["id"], u["id"], auto_on=True) or r
    return _acc_or_400(r)


@app.patch("/api/accounts/{acc_id}")
def accounts_patch(acc_id: int, body: AccPatch, u=Depends(current_user)):
    from . import accounts
    if not accounts.executes_here():
        return _to_cloud({"action": "acct_patch", "acct_id": acc_id, "fields": body.model_dump(exclude_none=True)},
                         "أُرسل للسحابة: يُطبَّق خلال 5 دقائق تقريباً")
    return _acc_or_400(accounts.update(acc_id, u["id"], **body.model_dump(exclude_none=True)))


@app.delete("/api/accounts/{acc_id}")
def accounts_delete(acc_id: int, u=Depends(current_user)):
    from . import accounts
    if not accounts.executes_here():
        return _to_cloud({"action": "acct_delete", "acct_id": acc_id}, "أُرسل للسحابة: يُحذف خلال 5 دقائق")
    return _acc_or_400(accounts.delete(acc_id, u["id"]))


@app.post("/api/accounts/{acc_id}/link")
def accounts_link(acc_id: int, body: LinkIn, u=Depends(current_user)):
    from . import accounts
    if not accounts.executes_here():
        return _to_cloud({"action": "acct_link", "acct_id": acc_id, "secret": body.secret}, "أُرسلت المفاتيح مشفّرة للسحابة")
    return _acc_or_400(accounts.link(acc_id, u["id"], body.secret))


@app.post("/api/accounts/{acc_id}/unlink")
def accounts_unlink(acc_id: int, u=Depends(current_user)):
    from . import accounts
    if not accounts.executes_here():
        return _to_cloud({"action": "acct_unlink", "acct_id": acc_id}, "أُرسل للسحابة: يُفك الربط خلال 5 دقائق")
    return _acc_or_400(accounts.unlink(acc_id, u["id"]))


@app.post("/api/accounts/{acc_id}/verify")
def accounts_verify(acc_id: int, u=Depends(current_user)):
    from . import accounts
    if not accounts.executes_here():
        return _to_cloud({"action": "acct_verify", "acct_id": acc_id}, "السحابة تتحقق من الاتصال الآن")
    if not accounts.get(acc_id, u["id"]):
        raise HTTPException(404, "الحساب غير موجود")
    return _acc_or_400(accounts.verify(acc_id))


@app.get("/api/accounts/{acc_id}/detail")
def accounts_detail(acc_id: int, u=Depends(current_user)):
    from . import accounts
    c = accounts.cloud_view().get(f"accounts:{u['id']}:{acc_id}")
    if c and not accounts.get(acc_id, u["id"]):
        return clean(c)   # made from the phone: exists only in the cloud
    a = accounts.get(acc_id, u["id"])
    if not a:
        raise HTTPException(404, "الحساب غير موجود")
    out = {"account": a, "open": accounts.positions(acc_id), "closed": accounts.positions(acc_id, "ALL", 50),
           "log": accounts.history(acc_id, 80)}
    c = accounts.cloud_view().get(f"accounts:{u['id']}:{acc_id}")
    if c:   # the cloud's live view (where orders run); keep the laptop's own definition
        out.update(open=c.get("open", []), closed=c.get("closed", []), log=c.get("log", []))
        a.update({k: c["account"][k] for k in ("balance", "status", "error", "verified_at", "info") if k in c.get("account", {})})
    return clean(out)


@app.post("/api/accounts/{acc_id}/close/{pos_id}")
def accounts_close(acc_id: int, pos_id: int, u=Depends(current_user)):
    from . import accounts, remote
    if not accounts.executes_here():   # the position lives in the cloud: ask the cloud to close it
        if not accounts.get(acc_id, u["id"]):
            raise HTTPException(404, "الحساب غير موجود")
        if not remote.send({"action": "pos_close", "acct_id": acc_id, "pos_id": pos_id}):
            raise HTTPException(502, "تعذّر إرسال الأمر للسحابة. حاول بعد قليل.")
        return {"ok": True, "queued": True}
    return _acc_or_400(accounts.close_position(acc_id, u["id"], pos_id))


@app.get("/api/invest")
def invest_get(u=Depends(current_user)):
    from . import invest
    return clean(invest.desk())


@app.get("/api/memecheck")
def memecheck_get(q: str, u=Depends(current_user)):
    from . import memecheck
    return _acc_or_400(memecheck.check(q[:80]))


@app.post("/api/real")
def real_post(body: RealIn, u=Depends(current_user)):
    from . import accounts
    if body.enabled and body.phrase.strip() != accounts.REAL_PHRASE:
        raise HTTPException(400, f"لتفعيل التداول الحقيقي اكتب الجملة كما هي: «{accounts.REAL_PHRASE}»")
    if not accounts.executes_here():
        accounts.set_real(u["id"], body.enabled, body.phrase)   # the laptop's own view
        return _to_cloud({"action": "real_set", "user_id": u["id"], "enabled": body.enabled, "phrase": body.phrase},
                         "أُرسل للسحابة")
    return _acc_or_400(accounts.set_real(u["id"], body.enabled, body.phrase))


@app.get("/api/engine")
def engine_status(u=Depends(current_user)):
    return clean({"state": engine.state, "clock_offset": clock.offset(), "scan_interval": config.SCAN_INTERVAL_SECONDS,
                  "telegram": bool(notify.tg_config()["token"] and notify.tg_config()["chats"])})


@app.exception_handler(HTTPException)
async def http_err(request: Request, exc: HTTPException):
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


# --------------------------------------------------------------- web app
app.mount("/static", StaticFiles(directory=str(config.WEB_DIR)), name="static")


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(config.WEB_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js")
def sw():
    return FileResponse(config.WEB_DIR / "sw.js", media_type="application/javascript")


@app.get("/")
def index():
    return FileResponse(config.WEB_DIR / "index.html")
