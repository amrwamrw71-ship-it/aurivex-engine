"""Alerts: an in-app feed (desktop toast + sound) and Telegram (free, rings on any phone).

Telegram setup, all from the app:
  1. The owner makes a bot with @BotFather and pastes its token in Settings > Alerts.
  2. The app shows a 6-digit pairing code. Each person (the owner, the friend) sends that code to
     the bot from their phone, and is paired. Nobody else can receive alerts or send commands.
  3. Paired phones can also ask the bot: الذهب / الميم / الفوركس / الكريبتو / إشارات / تقرير /
     تشغيل / إيقاف — the phone becomes a remote control while the computer runs Aurivex.

Tokens stay in this computer's database only. Every function here never raises.
"""
from __future__ import annotations

import logging
import secrets
import threading
import time

import httpx

from . import clock, config, db, settings

log = logging.getLogger("aurivex.notify")
TG = "https://api.telegram.org/bot{token}/{method}"
FEED_KEY = "alerts_feed"
TG_KEY = "telegram"
_feed_lock = threading.Lock()


# ------------------------------------------------------------------ telegram config
def tg_config() -> dict:
    c = db.kv_get(TG_KEY, {}) or {}
    c.setdefault("token", config.TELEGRAM_BOT_TOKEN or "")
    c.setdefault("bot", "")
    c.setdefault("chats", [{"id": x, "name": "env"} for x in config.TELEGRAM_CHAT_IDS])
    c.setdefault("pair_code", "")
    c.setdefault("offset", 0)
    return c


def tg_save(c: dict) -> None:
    db.kv_set(TG_KEY, c)


def tg_set_groups(chat_id: str, groups: list[str]) -> bool:
    c = tg_config()
    for x in c["chats"]:
        if str(x["id"]) == str(chat_id):
            x["groups"] = [g for g in groups if g in ("gold", "forex", "crypto", "meme", "indices")]
            tg_save(c)
            return True
    return False


def tg_public() -> dict:
    c = tg_config()
    return {"configured": bool(c["token"]), "bot": c["bot"],
            "chats": [{"id": str(x["id"]), "name": x["name"], "groups": x.get("groups") or []} for x in c["chats"]],
            "pair_code": c["pair_code"], "polling": _poller_alive()}


def _call(method: str, token: str | None = None, http_timeout: float = 15, **params) -> dict | None:
    token = token or tg_config()["token"]
    if not token:
        return None
    try:
        r = httpx.post(TG.format(token=token, method=method), json=params, timeout=http_timeout)
        return r.json()
    except Exception as e:
        log.warning("telegram %s failed: %s", method, type(e).__name__)
        return None


def tg_set_token(token: str) -> dict:
    token = token.strip()
    me = _call("getMe", token=token)
    if not me or not me.get("ok"):
        return {"ok": False, "error": "الرمز غير صحيح. انسخه كاملاً من رسالة @BotFather."}
    c = tg_config()
    c.update(token=token, bot=me["result"].get("username", ""), pair_code=f"{secrets.randbelow(900000) + 100000}")
    tg_save(c)
    tg_setup_menu(token)
    start_poller()
    return {"ok": True, "bot": c["bot"], "pair_code": c["pair_code"]}


def tg_new_code() -> str:
    c = tg_config()
    c["pair_code"] = f"{secrets.randbelow(900000) + 100000}"
    tg_save(c)
    return c["pair_code"]


def tg_remove_chat(chat_id: str) -> None:
    c = tg_config()
    c["chats"] = [x for x in c["chats"] if str(x["id"]) != str(chat_id)]
    tg_save(c)


DELIVERY = {"tg_ok": None, "tg_fail": None, "tg_error": "", "wa_ok": None, "wa_fail": None, "wa_error": ""}


def _greeting() -> str:
    """Time-of-day greeting in the owner's time zone (Yemen / Saudi, UTC+3)."""
    h = int(((clock.now() + 3 * 3600) % 86400) // 3600)
    return "صباح الخير ☀️" if 4 <= h < 12 else ("مساء الخير 🌇" if h < 18 else "مساء النور 🌙")


def welcome_banner(name: str = "", channel: str = "telegram") -> str:
    """Part 1 of the welcome: the celebration."""
    who = f" يا {name}" if name else ""
    ch = "تيليجرام" if channel == "telegram" else "واتساب"
    return ("🎉🎊🎉🎊🎉🎊🎉🎊🎉\n"
            f"✨🏆 أهلاً وسهلاً بك في Aurivex{who}! 🏆✨\n"
            "🎉🎊🎉🎊🎉🎊🎉🎊🎉\n\n"
            f"{_greeting()}\n"
            f"🔗 تم ربط {ch} بنجاح ✅\n"
            "🥇 أنت الآن عضو في فريق Aurivex الخاص\n"
            "📡 عيوننا على الذهب والفوركس والكريبتو والميم 24 ساعة\n"
            "☁️ والسحابة تعمل حتى وجوالك وكمبيوترك مغلقان\n\n"
            "🔔 من الآن تصلك التنبيهات هنا بصوت!")


def welcome_text(name: str = "", channel: str = "telegram") -> str:
    """Part 2 of the welcome: the guide (what arrives, the rules, the commands)."""
    cmds = ("\n⌨️ اضغط الأزرار أسفل المحادثة، أو اكتب:\n"
            "• الذهب · الفوركس · الكريبتو · الميم\n"
            "• إشارات ← التوصيات النشطة\n"
            "• تقرير ← نتائج السجل المختوم\n"
            "• حالة · إيقاف · تشغيل ← الماسح\n"
            "• مساعدة ← كل الأوامر\n") if channel == "telegram" else \
           "\n📲 للتحكم والأوامر: افتح تطبيق Aurivex على جوالك.\n"
    return ("📖 دليلك السريع\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "📡 ماذا يصلك؟\n"
            "🟢🔴 توصية جديدة: الدخول، الوقف، TP1، TP2، واللوت المناسب لرصيدك\n"
            "⏳ «استعد» عندما يقترب السعر من الدخول\n"
            "✅ «ادخل الآن» عندما يصل السعر\n"
            "🎯 TP1: أغلق النصف وانقل الوقف للدخول\n"
            "📊 النتيجة: ربح أو خسارة مختومة في السجل\n"
            "⛔ الإلغاء إذا بطلت شروط التوصية\n"
            "📰 تحذير قبل الأخبار القوية · 🔔 جلسات لندن ونيويورك\n"
            "☀️ ملخص صباحي · 🗓️ تقرير الأسبوع\n\n"
            "🛡️ قواعدك الثابتة:\n"
            "• الوقف 1R، وTP1 عند 2R، وTP2 من 3 إلى 4R\n"
            "• لا توصية إلا بعد نجاح الاستراتيجية في المختبر و21 وكيلاً\n"
            "• Aurivex لا ينفذ صفقات: أنت تقرر وتنفذ بيدك\n"
            + cmds +
            "\n💡 نصيحة: ابدأ بالتداول التجريبي، وخاطر بـ 1% فقط لكل صفقة.\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🚀 بالتوفيق، وأهلاً بك في فريق Aurivex!")


def welcome_live() -> str:
    """Part 4: a live first look, from the local database only (fast, never raises)."""
    try:
        from . import watch
        act = watch.signal_rows("WHERE status='ACTIVE'", limit=20)
        closed = watch.signal_rows("WHERE status!='ACTIVE'", limit=500)
    except Exception:
        act, closed = [], []
    wins = sum(1 for s in closed if (s.get("r_result") or 0) > 0)
    lines = ["📍 نظرة أولى على السوق الآن", "━━━━━━━━━━━━━━━━━━"]
    if act:
        lines.append(f"🔥 توصيات نشطة الآن: {len(act)}")
        for s in act[:3]:
            lines.append(f"{'🟢 شراء' if s.get('direction') == 1 else '🔴 بيع'} {s.get('name_ar', s.get('symbol', ''))} ({s.get('timeframe', '')})")
        lines.append("اكتب «إشارات» لترى التفاصيل كاملة.")
    else:
        lines.append("😌 لا توصية نشطة الآن، والماسح يراقب وسيرسل لك فور ظهور فرصة.")
    if closed:
        lines.append(f"📒 السجل المختوم: {len(closed)} إشارة مغلقة، منها {wins} رابحة.")
    lines.append("━━━━━━━━━━━━━━━━━━")
    lines.append("⚠️ التداول فيه مخاطرة، ولا توجد توصية مضمونة.")
    return "\n".join(lines)


# Buttons under the chat, so a phone taps instead of typing. Each label ends in a word _handle knows.
KEYBOARD = {"keyboard": [[{"text": "🥇 الذهب"}, {"text": "💱 الفوركس"}],
                         [{"text": "₿ الكريبتو"}, {"text": "🐸 الميم"}],
                         [{"text": "📡 إشارات"}, {"text": "📊 تقرير"}],
                         [{"text": "✅ حالة"}, {"text": "❓ مساعدة"}]],
            "resize_keyboard": True, "is_persistent": True}
BOT_COMMANDS = [{"command": "gold", "description": "🥇 رصد الذهب"},
                {"command": "forex", "description": "💱 رصد الفوركس"},
                {"command": "crypto", "description": "₿ رصد الكريبتو"},
                {"command": "meme", "description": "🐸 رصد عملات الميم"},
                {"command": "signals", "description": "📡 التوصيات النشطة"},
                {"command": "report", "description": "📊 تقرير السجل المختوم"},
                {"command": "status", "description": "✅ حالة المحرك"},
                {"command": "help", "description": "❓ كل الأوامر"}]
DICE_LINES = {1: "🎯 بداية متواضعة، والقادم أجمل!", 2: "🎯 قريب! الصبر مفتاح الأرباح.",
              3: "🎯 في المنتصف، مثل السوق قبل الاختراق.", 4: "🎯 رمية جميلة، حظك يبتسم!",
              5: "🎯 قريب جداً من الهدف، مثل TP1!", 6: "🎯🏆 في المنتصف تماماً! هذا هو TP2!"}


def _strip_label(text: str) -> str:
    """'🥇 الذهب' -> 'الذهب': drop the emoji a keyboard button starts with."""
    t = text.strip().lstrip("/").strip()
    while t and not (t[0].isalnum()):
        t = t[1:].lstrip()
    return t or text.strip()


def tg_setup_menu(token: str | None = None) -> bool:
    """Set the bot's '/' menu with Arabic descriptions. Safe to call many times."""
    res = _call("setMyCommands", token=token, commands=BOT_COMMANDS)
    return bool(res and res.get("ok"))


def tg_welcome(chat_id, name: str = "", pause: float = 3.5) -> int:
    """The big welcome ceremony for a newly paired Telegram phone. Returns how many parts arrived."""
    from .config import PREVIEW
    c = tg_config()
    if PREVIEW or not c["token"]:
        return 0
    sent = 0
    tg_setup_menu(c["token"])
    for e in ("🎉", "🏆"):   # big animated emoji (Telegram plays a single emoji as an animation)
        r = _call("sendMessage", token=c["token"], chat_id=chat_id, text=e)
        sent += bool(r and r.get("ok"))
    r = _call("sendMessage", token=c["token"], chat_id=chat_id, text=welcome_banner(name, "telegram"),
              reply_markup=KEYBOARD)
    sent += bool(r and r.get("ok"))
    # The welcome game: a dart throw; its result picks a line.
    _call("sendMessage", token=c["token"], chat_id=chat_id, text="🎮 لعبة الترحيب: لنرمِ سهم الحظ معاً!")
    d = _call("sendDice", token=c["token"], chat_id=chat_id, emoji="🎯")
    if d and d.get("ok"):
        sent += 1
        val = ((d.get("result") or {}).get("dice") or {}).get("value", 6)
        time.sleep(pause)   # let the dart land first
        _call("sendMessage", token=c["token"], chat_id=chat_id, text=DICE_LINES.get(val, DICE_LINES[6]))
    g = _call("sendMessage", token=c["token"], chat_id=chat_id, text=welcome_text(name, "telegram"),
              reply_markup=KEYBOARD)
    if g and g.get("ok"):
        sent += 1
        mid = (g.get("result") or {}).get("message_id")
        if mid:   # pin the guide so it is always one tap away
            _call("pinChatMessage", token=c["token"], chat_id=chat_id, message_id=mid, disable_notification=True)
    r = _call("sendMessage", token=c["token"], chat_id=chat_id, text=welcome_live(), reply_markup=KEYBOARD)
    sent += bool(r and r.get("ok"))
    if sent:
        DELIVERY["tg_ok"] = clock.now()
    return sent


def wa_welcome(phone: str | None = None, name: str = "") -> int:
    """The welcome for WhatsApp, in three messages, only to the phone that was just linked."""
    n = 0
    for part in (welcome_banner(name, "whatsapp"), welcome_text(name, "whatsapp"), welcome_live()):
        n += wa_send(part, only_phone=phone)
    return n


def tg_send(text: str, chat_id=None, silent: bool = False, group: str | None = None) -> int:
    from .config import PREVIEW
    c = tg_config()
    if PREVIEW or not c["token"]:
        return 0
    targets = [chat_id] if chat_id else [x["id"] for x in c["chats"]
                                          if not group or not x.get("groups") or group in x["groups"]]
    sent = 0
    for chat in targets:
        res = _call("sendMessage", token=c["token"], chat_id=chat, text=text, disable_web_page_preview=True,
                    disable_notification=bool(silent))
        ok = bool(res and res.get("ok"))
        sent += ok
        if ok:
            DELIVERY["tg_ok"] = clock.now()
        else:
            DELIVERY.update(tg_fail=clock.now(), tg_error=(res or {}).get("description", "لا اتصال") if isinstance(res, dict) else "لا اتصال")
    return sent


def tg_send_file(path: str, caption: str) -> int:
    """Send a file (the phone app) through the bot to every linked phone. Pressed by the owner from the laptop."""
    from .config import PREVIEW
    c = tg_config()
    if PREVIEW or not c["token"] or not c["chats"]:
        return 0
    sent = 0
    import os
    for x in c["chats"]:
        try:
            with open(path, "rb") as fh:
                r = httpx.post(f"https://api.telegram.org/bot{c['token']}/sendDocument",
                               data={"chat_id": x["id"], "caption": caption},
                               files={"document": (os.path.basename(path), fh, "application/vnd.android.package-archive")}, timeout=120)
            ok = r.status_code == 200 and r.json().get("ok")
        except Exception:
            ok = False
        sent += bool(ok)
    return sent


# ------------------------------------------------------------------ WhatsApp (CallMeBot, free, personal use)
WA_KEY = "whatsapp"


def wa_config() -> dict:
    c = db.kv_get(WA_KEY, {}) or {}
    c.setdefault("enabled", False)
    c.setdefault("phones", [])  # [{"phone": "+9665...", "apikey": "...", "name": "..."}]
    return c


def wa_public() -> dict:
    c = wa_config()
    return {"enabled": c["enabled"], "phones": [{"phone": p["phone"][:4] + "•••" + p["phone"][-3:], "name": p.get("name", "")}
                                                for p in c["phones"]]}


def wa_add(phone: str, apikey: str, name: str = "") -> None:
    c = wa_config()
    phone = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
    c["phones"] = [p for p in c["phones"] if p["phone"] != phone] + [{"phone": phone, "apikey": apikey.strip(), "name": name}]
    c["enabled"] = True
    db.kv_set(WA_KEY, c)


def wa_clear() -> None:
    db.kv_set(WA_KEY, {"enabled": False, "phones": []})


def _digits(phone: str) -> str:
    return "".join(ch for ch in (phone or "") if ch.isdigit())


def _wa_one(phone: dict, text: str) -> bool:
    try:
        r = httpx.get("https://api.callmebot.com/whatsapp.php",
                      params={"phone": phone["phone"], "text": text[:1500], "apikey": phone["apikey"]}, timeout=20)
        ok = r.status_code == 200 and "error" not in r.text.lower()[:300]
    except Exception as e:
        ok, r = False, None
        DELIVERY["wa_error"] = type(e).__name__
    if ok:
        DELIVERY["wa_ok"] = clock.now()
    else:
        DELIVERY.update(wa_fail=clock.now(), wa_error=(r.text[:120] if r is not None else DELIVERY["wa_error"]))
    return ok


WA_RETRY_KEY = "wa_retry"
WA_RETRY_MAX, WA_RETRY_HOURS = 30, 24


def _wa_queue(phone: str, text: str) -> None:
    """WhatsApp is the owner's only channel while travelling: a message refused now (CallMeBot rate limits) is
    kept and retried on the next rounds for up to a day."""
    q = db.kv_get(WA_RETRY_KEY, []) or []
    q.append({"phone": phone, "text": text, "ts": clock.now(), "tries": 1})
    db.kv_set(WA_RETRY_KEY, q[-WA_RETRY_MAX:])


def wa_flush(limit: int = 5, pause: float = 2.0) -> int:
    """Retry queued WhatsApp messages (oldest first, a few per round, spaced out). Returns how many went out."""
    from .config import PREVIEW
    c = wa_config()
    q = [m for m in (db.kv_get(WA_RETRY_KEY, []) or []) if clock.now() - m["ts"] < WA_RETRY_HOURS * 3600]
    if PREVIEW or not c["enabled"] or not q:
        db.kv_set(WA_RETRY_KEY, q)
        return 0
    phones = {_digits(p["phone"]): p for p in c["phones"]}
    keep, sent = [], 0
    for i, m in enumerate(q):
        p = phones.get(_digits(m["phone"]))
        if not p:
            continue
        if i >= limit:
            keep.append(m)
            continue
        if i:
            time.sleep(pause)
        if _wa_one(p, m["text"]):
            sent += 1
        else:
            keep.append({**m, "tries": m.get("tries", 1) + 1})
    db.kv_set(WA_RETRY_KEY, keep)
    return sent


def wa_send(text: str, only_phone: str | None = None) -> int:
    from .config import PREVIEW
    c = wa_config()
    if PREVIEW or not c["enabled"]:
        return 0
    sent = 0
    for p in c["phones"]:
        if only_phone and _digits(p["phone"]) != _digits(only_phone):
            continue
        if _wa_one(p, text):
            sent += 1
        else:
            _wa_queue(p["phone"], text)
    return sent


# ------------------------------------------------------------------ feed + dispatch
def ntfy_topic() -> str:
    import hashlib
    from . import feed
    return "aurivex-alerts-" + hashlib.sha256(("alerts|" + feed.normalize(feed.phone_code()).replace("-", "")).encode()).hexdigest()[:24]


def ntfy_send(title: str, body: str, kind: str = "") -> bool:
    """Push to the ntfy phone app (free, no account): rings with Aurivex closed, like Telegram."""
    from .config import PREVIEW
    if PREVIEW:
        return False
    try:
        prio = 4 if kind in ("in_zone", "trade", "new_signal", "health") else 3
        r = httpx.post("https://ntfy.sh/", json={"topic": ntfy_topic(), "title": title[:180], "message": body[:3500],
                                                 "priority": prio, "tags": ["chart_with_upwards_trend"]}, timeout=10)
        return r.status_code < 400
    except Exception:
        return False


def push(kind: str, title: str, body: str, symbol: str | None = None, signal_id: str | None = None,
         telegram: bool = True) -> dict:
    s = settings.get()
    with _feed_lock:
        feed = db.kv_get(FEED_KEY, []) or []
        nid = (feed[-1]["id"] + 1) if feed else 1
        item = {"id": nid, "ts": clock.now(), "kind": kind, "title": title, "body": body,
                "symbol": symbol, "signal_id": signal_id}
        feed = (feed + [item])[-150:]
        db.kv_set(FEED_KEY, feed)
    from .cloudsync import CLOUD_PRIMARY
    import os as _os
    if CLOUD_PRIMARY and not _os.environ.get("AURIVEX_STATE_DIR") and kind not in ("health",):
        telegram = False   # the cloud sends the alerts; the PC only shows them on its own screen
    if telegram and s["alerts"].get(kind, True):
        from . import extras
        quiet = extras.quiet_now(s) and kind not in ("in_zone", "health")
        tg_send(f"{title}\n{body}", silent=quiet, group=extras.group_of(symbol))
        if s.get("ntfy_push") and not quiet:
            ntfy_send(title, body, kind)
        if kind in ("new_signal", "in_zone", "manage", "cancel", "outcome", "system", "health", "price", "trade", "skip") and not quiet:
            wa_send(f"{title}\n{body}")
    return item


def feed_since(since: int = 0) -> list[dict]:
    return [x for x in (db.kv_get(FEED_KEY, []) or []) if x["id"] > since]


def _fmt(v: float) -> str:
    """Plain decimals everywhere (0.000001870, never 1.87e-06)."""
    v = float(v)
    a = abs(v)
    if a == 0:
        return "0"
    if a < 1:
        import math
        dec = min(12, max(4, -int(math.floor(math.log10(a))) + 3))
        return f"{v:.{dec}f}"
    return f"{v:,.5g}" if a < 100 else f"{v:,.2f}"


# ------------------------------------------------------------------ alert kinds
def lot_line(sig: dict) -> str:
    from . import risk
    s = settings.get()
    from . import extras
    k = extras.quality_factor(sig) if s.get("risk_by_quality", True) else 1.0
    r = risk.suggest(sig["symbol"], float(sig["entry"]), float(sig["stop"]), s["balance"], s["risk_pct"] * k)
    note = "" if k == 1.0 else f" (مخاطرة {s['risk_pct'] * k:g}% لأن جودتها أقل من 80)"
    return "" if "error" in r else f"\n📦 الحجم المقترح: {r['text_ar']}{note}"


TF_AR = {"1m": "دقيقة", "5m": "5 دقائق", "15m": "15 دقيقة", "30m": "30 دقيقة", "1h": "ساعة", "4h": "4 ساعات",
         "1d": "يوم", "1w": "أسبوع"}
LINE = "━━━━━━━━━━━━━━"


def _local(ts: float) -> str:
    """Owner's time zone (Yemen / Saudi, UTC+3)."""
    return time.strftime("%d/%m %H:%M", time.gmtime(ts + 3 * 3600))


def _size(sig: dict) -> dict:
    from . import extras, risk
    s = settings.get()
    k = extras.quality_factor(sig) if s.get("risk_by_quality", True) else 1.0
    r = risk.suggest(sig["symbol"], float(sig["entry"]), float(sig["stop"]), s["balance"], s["risk_pct"] * k)
    r["balance"] = s["balance"]
    return r


def entry_steps(sig: dict, price: float | None = None) -> str:
    """The 'how to enter' block, in numbered steps a beginner can follow on his platform."""
    inst = config.INSTRUMENT_MAP.get(sig["symbol"])
    cls = inst.asset_class if inst else ""
    buy = sig["direction"] == 1
    z = sig.get("entry_zone") or [sig["entry"], sig["entry"]]
    mid = (z[0] + z[1]) / 2
    tp1, tp2 = tp_levels(sig)
    platform = "MT5 (FxPro أو Vantage)" if cls in ("forex", "metal", "commodity", "index") else "Binance أو Bybit"
    sym = sig["symbol"] if cls in ("forex", "metal", "commodity", "index") else (inst.provider_symbol if inst else sig["symbol"])
    if price is not None and z[0] <= price <= z[1]:
        order = f"اضغط {'Buy (شراء)' if buy else 'Sell (بيع)'} الآن بسعر السوق"
    elif price is not None and ((buy and price > z[1]) or (not buy and price < z[0])):
        order = f"ضع أمراً معلّقاً {'Buy Limit' if buy else 'Sell Limit'} عند {_fmt(mid)}"
    elif price is not None:
        order = f"ضع أمراً معلّقاً {'Buy Stop' if buy else 'Sell Stop'} عند {_fmt(mid)}"
    else:
        order = f"ادخل {'شراء' if buy else 'بيع'} عندما يكون السعر بين {_fmt(z[0])} و {_fmt(z[1])}"
    sz = _size(sig)
    if sz.get("error"):
        size_txt = "احسب الحجم بحيث لا تخسر أكثر من 1% عند الوقف"
    elif sz["kind"] == "lots":
        size_txt = f"{sz['lots']:.2f} لوت"
    else:
        size_txt = f"{sz['units']:,.4g} {'عملة' if cls in ('crypto', 'meme') else 'وحدة'} (≈ ${sz['value']:,.0f})"
    lines = [f"📍 كيف تدخل:",
             f"1️⃣ افتح {platform} واختر {sym}",
             f"2️⃣ {order}",
             f"3️⃣ الحجم: {size_txt}",
             f"4️⃣ اكتب الوقف SL = {_fmt(sig['stop'])} والهدف TP = {_fmt(tp2)}"]
    if cls in ("crypto", "meme") and not buy:
        lines.append("ℹ️ البيع في Spot غير ممكن؛ هذه للعقود فقط (مخاطرة أعلى). المبتدئ يتجاهلها.")
    lines += [LINE, "🎯 خطة الخروج:",
              f"• TP1 = {_fmt(tp1)} ← أغلق نصف الصفقة وانقل الوقف إلى سعر الدخول",
              f"• TP2 = {_fmt(tp2)} ← الهدف الكامل",
              f"• 🛑 إذا وصل {_fmt(sig['stop'])} تخرج بخسارة محسوبة"
              + (f" (≈ ${sz['risk_amount']:,.2f} من رصيد ${sz['balance']:,.0f})" if not sz.get("error") else "")]
    if sz.get("too_big"):
        lines.append("⚠️ رصيدك صغير على هذه الصفقة: أصغر حجم يخاطر بأكثر من نسبتك. الأفضل تجاوزها.")
    return "\n".join(lines)


def _broker_note(symbol: str) -> str:
    """Say up front when the owner's MT5 broker doesn't offer the symbol, so a signal the robot can't enter there
    isn't mistaken for a missed trade (e.g. FLOKI, BONK, PEPE are not on Headway)."""
    try:
        import os
        from . import brokerscan
        m = brokerscan.offered_open(os.environ.get("AURIVEX_STATE_DIR") or "state")
        if m and symbol in m and not m[symbol].get("broker"):
            return "ℹ️ هذا الرمز غير موجود عند وسيطك (MT5)، فلن يدخله الروبوت على حسابك. الإشارة للمتابعة فقط."
    except Exception:
        pass
    return ""


def signal(sig: dict, price: float | None = None) -> None:
    buy = sig["direction"] == 1
    st = sig.get("stats") or {}
    tm = sig.get("timemachine") or {}
    vu = sig.get("valid_until")
    q = __import__("aurivex.risk", fromlist=["quality"]).quality(sig)["score"]
    z = sig.get("entry_zone") or [sig["entry"], sig["entry"]]
    if price is None:
        status = ""
    elif z[0] <= price <= z[1]:
        status = f"✅ السعر الآن {_fmt(price)} داخل منطقة الدخول: يمكنك الدخول الآن."
    else:
        status = f"⏳ السعر الآن {_fmt(price)}: انتظر وصوله إلى {_fmt(z[0])}–{_fmt(z[1])}، وسأرسل لك «ادخل الآن»."
    body = "\n".join(x for x in [
        f"{'🟢 شراء' if buy else '🔴 بيع'} {sig['name_ar']} · إطار {TF_AR.get(sig['timeframe'], sig['timeframe'])}",
        status,
        LINE,
        entry_steps(sig, price),
        LINE,
        (f"⏳ صالحة حتى {_local(vu)} بتوقيتك. إذا لم يصل السعر للمنطقة قبلها فلا تدخل." if vu else ""),
        f"📊 الجودة {q}/100 · نجحت {st.get('win_rate', 0):.0%} من {st.get('n', 0)} صفقة في الاختبار · العائد 1:{sig['rr']}"
        + (f" · السوق وحده {tm['p_target']:.0%}" if tm.get("p_target") is not None else ""),
        f"🧠 السبب: {sig.get('strategy_ar', '')}",
        _broker_note(sig["symbol"]),
        "⚠️ تحليل آلي وليس نصيحة استثمارية. لا تخاطر بأكثر من 1–2% في الصفقة.",
    ] if x)
    push("new_signal", f"Aurivex | {'🟢 شراء' if buy else '🔴 بيع'} {sig['name_ar']}", body, sig["symbol"], sig["id"])


def approach(sig: dict, price: float) -> None:
    z = sig["entry_zone"]
    push("approach", f"⏳ استعد | {sig['name_ar']} يقترب من الدخول",
         f"{'شراء' if sig['direction'] == 1 else 'بيع'} {sig['name_ar']} ({sig['timeframe']})\n"
         f"السعر الآن {_fmt(price)}، ومنطقة الدخول {_fmt(z[0])} – {_fmt(z[1])}.\n"
         f"جهّز الصفقة: الوقف {_fmt(sig['stop'])} والهدف {_fmt(sig['target'])}.", sig["symbol"], sig["id"])


def in_zone(sig: dict, price: float) -> None:
    push("in_zone", f"✅ ادخل الآن | {'شراء' if sig['direction'] == 1 else 'بيع'} {sig['name_ar']}",
         f"السعر {_fmt(price)} داخل منطقة الدخول.\n{LINE}\n" + entry_steps(sig, price)
         + "\nإذا ابتعد السعر عن المنطقة كثيراً، لا تطارده.", sig["symbol"], sig["id"])


def tp_levels(sig: dict) -> tuple[float, float]:
    tp1 = sig.get("tp1") or sig["entry"] + 0.5 * (sig["target"] - sig["entry"])
    return float(tp1), float(sig.get("tp2") or sig["target"])


def cancel(sig: dict, price: float) -> None:
    push("cancel", f"⛔ أُلغيت التوصية | {sig['name_ar']}",
         f"كسر السعر ({_fmt(price)}) مستوى الإلغاء {_fmt(sig['stop'])} قبل الدخول، فشروط التوصية لم تعد قائمة.\n"
         f"لا تدخل هذه الصفقة.", sig["symbol"], sig["id"])


def manage(sig: dict, price: float) -> None:
    tp1, tp2 = tp_levels(sig)
    push("manage", f"🎯 TP1 تحقق | {sig['name_ar']}",
         f"{'شراء' if sig['direction'] == 1 else 'بيع'} {sig['name_ar']} ({sig['timeframe']}) وصل TP1 ({_fmt(tp1)}). السعر الآن {_fmt(price)}.\n"
         f"الإدارة: أغلق نصف الصفقة الآن، وانقل الوقف إلى سعر الدخول {_fmt(sig['entry'])} فيصير الباقي بلا خسارة.\n"
         f"TP2 (الهدف الكامل): {_fmt(tp2)}.", sig["symbol"], sig["id"])


def loss_reasons(s: dict) -> list[str]:
    """Plain reasons a signal lost, from what was known when it was published (no hindsight)."""
    import json as _json
    d = s.get("data")
    d = _json.loads(d) if isinstance(d, str) else (d or s)
    st, tm = d.get("stats") or {}, d.get("timemachine") or {}
    out = []
    if d.get("timeframe") in ("1m", "5m", "15m", "30m"):
        out.append(f"إطار سريع ({d.get('timeframe')}): الضوضاء فيه أعلى والوقف أقرب، فيُضرب أسهل.")
    if (d.get("grade") or "") in ("C", "X"):
        out.append(f"درجة الاستراتيجية {d.get('grade')}: نتائجها التاريخية ضعيفة الثقة.")
    wr = st.get("win_rate")
    if wr is not None and wr < 0.45:
        out.append(f"نسبة فوزها التاريخية {wr:.0%}: الخسارة متوقعة في أكثر من نصف الصفقات (مع ربح أكبر عند الفوز).")
    if (d.get("rr") or 0) >= 3:
        out.append(f"الهدف بعيد (1:{d.get('rr')}): كلما بعد الهدف قلّت نسبة الوصول إليه.")
    if tm.get("p_target") is not None and tm["p_target"] < 0.15:
        out.append(f"آلة الزمن قدّرت وصول السعر للهدف وحده بـ {tm['p_target']:.0%} فقط.")
    if d.get("regime") in ("range", "quiet"):
        out.append(f"السوق كان {'متذبذباً بلا اتجاه' if d.get('regime') == 'range' else 'هادئاً'}، وهذا يضعف الاندفاعات.")
    if config.INSTRUMENT_MAP.get(d.get("symbol", ""), None) and config.INSTRUMENT_MAP[d["symbol"]].asset_class == "meme":
        out.append("عملات الميم أكثر الأسواق عشوائية.")
    return out or ["حركة سوق طبيعية ضد الصفقة: حتى الاستراتيجية الجيدة تخسر بعض الصفقات."]


def outcome(s: dict, status: str, out: str, r: float) -> None:
    icon = "✅ ربح" if out == "win" else "❌ خسارة"
    name = config.INSTRUMENT_MAP[s["symbol"]].name_ar if s["symbol"] in config.INSTRUMENT_MAP else s["symbol"]
    how = "وصل الهدف" if out == "win" and status == "COMPLETED" else "ضرب الوقف" if status == "COMPLETED" else "انتهت مدتها"
    body = f"أُغلقت الإشارة: {how} بنتيجة {r:+.2f}R."
    if out != "win":
        body += "\n" + LINE + "\n🔍 لماذا خسرت:\n" + "\n".join("• " + x for x in loss_reasons(s)[:5])
        body += "\n" + LINE + "\nالتنفيذ التلقائي يمنع هذه الحالات الآن حسب إعدادات كل حساب."
    push("outcome", f"Aurivex | {icon} {name} ({s['timeframe']})", body, s["symbol"], s["id"])


def news_warning(s: dict, e: dict) -> None:
    push("news", f"⚠️ خبر قوي بعد {e['minutes']} دقيقة",
         f"{e['title_ar']} ({e['currency_ar']}).\nلديك إشارة نشطة على {s['symbol']} ({s['timeframe']}). "
         f"فكّر في تقليل المخاطرة أو نقل الوقف.", s["symbol"], s["id"])


# ------------------------------------------------------------------ bot poller (pairing + phone commands)
_poll_thread: threading.Thread | None = None
_poll_stop = threading.Event()

HELP = ("أوامر Aurivex من جوالك:\n"
        "• الذهب • الفوركس • الكريبتو • الميم • المؤشرات: رصد المجموعة\n"
        "• إشارات: الإشارات النشطة الآن\n• تقرير: الأداء والسجل المختوم\n"
        "• تشغيل / إيقاف: الماسح\n• حالة: هل المحرك يعمل؟\n• رمز الجوال: رمز التطبيق لتعطيه لصديقك (لك فقط)\n"
        "يعمل من السحابة حتى والكمبيوتر مغلق (الرد قد يتأخر حتى 5 دقائق).")
GROUP_WORDS = {"الذهب": "gold", "ذهب": "gold", "gold": "gold", "الفوركس": "forex", "فوركس": "forex", "forex": "forex",
               "الكريبتو": "crypto", "كريبتو": "crypto", "crypto": "crypto", "الميم": "meme", "ميم": "meme", "meme": "meme",
               "المؤشرات": "indices", "مؤشرات": "indices", "indices": "indices"}


def _poller_alive() -> bool:
    return bool(_poll_thread and _poll_thread.is_alive())


def _handle(chat_id, name: str, text: str) -> None:
    c = tg_config()
    paired = any(str(x["id"]) == str(chat_id) for x in c["chats"])
    t = _strip_label(text)
    if not paired:
        if c["pair_code"] and t == c["pair_code"]:
            c["chats"].append({"id": chat_id, "name": name or str(chat_id)})
            tg_save(c)
            if not tg_welcome(chat_id, name):
                tg_send(welcome_banner(name, "telegram") + "\n\n" + welcome_text(name, "telegram"), chat_id)
            push("system", "📱 جوال جديد مرتبط", f"{name} يستقبل التنبيهات الآن.", telegram=False)
        else:
            _call("sendMessage", chat_id=chat_id, text="أرسل رمز الربط الذي يظهر في تطبيق Aurivex (الإعدادات ← التنبيهات والجوال).")
        return
    from . import engine, watch  # late import: avoid cycles
    low = t.lower()
    if low in ("start", "help", "مساعدة", "اوامر", "أوامر"):
        _call("sendMessage", chat_id=chat_id, text=HELP, reply_markup=KEYBOARD)
    elif low in GROUP_WORDS:
        res = watch.watch(GROUP_WORDS[low])
        tg_send(watch.format_watch(res, top=5)[:3900], chat_id)
    elif t in ("إشارات", "اشارات", "signals"):
        act = watch.signal_rows("WHERE status='ACTIVE'")
        if not act:
            tg_send("لا توجد إشارة معتمدة الآن. الماسح يعمل وسأرسل لك فور ظهور فرصة.", chat_id)
        for s in act[:8]:
            z = s.get("entry_zone") or [s["entry"], s["entry"]]
            tg_send(f"{'🟢 شراء' if s['direction'] == 1 else '🔴 بيع'} {s['name_ar']} ({s['timeframe']})\n"
                    f"الدخول {_fmt(z[0])}–{_fmt(z[1])} | الوقف {_fmt(s['stop'])} | الهدف {_fmt(s['target'])}", chat_id)
    elif t in ("تقرير", "report"):
        tg_send(watch.report_text()[:3900], chat_id)
    elif t in ("تشغيل", "شغل", "on"):
        settings.update({"scanner_on": True})
        tg_send("▶️ الماسح يعمل الآن.", chat_id)
    elif t in ("إيقاف", "ايقاف", "وقف", "off"):
        settings.update({"scanner_on": False})
        tg_send("⏸ أوقفت الماسح. لن تصلك إشارات جديدة حتى ترسل «تشغيل».", chat_id)
    elif t.replace("ـ", "") in ("رمز الجوال", "رمز التطبيق", "phone code"):
        # the owner (the first phone paired with the bot) gets the phone-app code to give his friend; no PC needed
        if c["chats"] and str(c["chats"][0]["id"]) == str(chat_id):
            from . import feed
            tg_send("رمز تطبيق الجوال (لك ولصديقك فقط):\n" + feed.phone_code() +
                    "\n\nأعطه لصديقك ليكتبه مرة واحدة في تطبيق Aurivex على جواله. لا تنشره لأي شخص آخر.", chat_id)
        else:
            tg_send("هذا الأمر لصاحب التطبيق فقط. اطلب الرمز منه.", chat_id)
    elif t in ("حالة", "status"):
        sc = engine.state["scan"]
        on = settings.get()["scanner_on"]
        tg_send(f"المحرك يعمل ✅\nالماسح: {'يعمل' if on else 'متوقف'}\n"
                f"آخر مسح: {time.strftime('%H:%M', time.gmtime(sc['last_cycle'])) + ' UTC' if sc['last_cycle'] else 'لم يكتمل بعد'}", chat_id)
    else:
        from . import claudelink, cryptotrend, daily3, edgelive, goldlondon, orbpaper, scalper, sidebot, tslive   # side-robot / TS words first; other free text goes to Claude
        ans = sidebot.command(t) or tslive.command(t) or orbpaper.command(t) or edgelive.command(t) or goldlondon.command(t) or cryptotrend.command(t) or daily3.command(t) or scalper.command(t)
        if ans:
            tg_send(ans, chat_id)
        elif not claudelink.receive(chat_id, text):
            tg_send("لم أفهم. " + HELP, chat_id)


def _poll_loop() -> None:
    while not _poll_stop.is_set():
        c = tg_config()
        from . import cloudhost
        if not c["token"] or cloudhost.standby():  # only one machine may poll the bot
            _poll_stop.wait(30)
            continue
        res = _call("getUpdates", token=c["token"], http_timeout=40, offset=c["offset"], timeout=25,
                    allowed_updates=["message"])
        if not res or not res.get("ok"):
            _poll_stop.wait(10)
            continue
        for u in res.get("result", []):
            c = tg_config()
            c["offset"] = u["update_id"] + 1
            tg_save(c)
            m = u.get("message") or {}
            if m.get("text") and m.get("chat", {}).get("type") == "private":
                try:
                    _handle(m["chat"]["id"], m["chat"].get("first_name", ""), m["text"])
                except Exception:
                    log.warning("telegram command failed", exc_info=True)


def _media_of(m: dict) -> dict | None:
    """The largest photo, or the video / document / voice in a Telegram message."""
    if m.get("photo"):
        p = m["photo"][-1]
        return {"kind": "photo", "file_id": p["file_id"], "size": p.get("file_size", 0), "name": "photo.jpg"}
    for kind in ("video", "document", "voice", "animation"):
        if m.get(kind):
            x = m[kind]
            return {"kind": kind, "file_id": x["file_id"], "size": x.get("file_size", 0),
                    "name": x.get("file_name") or f"{kind}.{'mp4' if kind in ('video', 'animation') else 'ogg' if kind == 'voice' else 'bin'}"}
    return None


def poll_once() -> int:
    """Cloud: read the bot's new messages once (pairing codes and commands), answer them."""
    c = tg_config()
    if not c["token"]:
        return 0
    res = _call("getUpdates", token=c["token"], http_timeout=20, offset=c["offset"], timeout=0, allowed_updates=["message"])
    n = 0
    for u in (res or {}).get("result", []) if (res or {}).get("ok") else []:
        c = tg_config()
        c["offset"] = u["update_id"] + 1
        tg_save(c)
        m = u.get("message") or {}
        if m.get("chat", {}).get("type") == "private" and not m.get("text") and _media_of(m):
            from . import claudelink   # photo / video / file for Claude (owner only)
            if claudelink.receive_media(m["chat"]["id"], _media_of(m), m.get("caption") or ""):
                n += 1
            continue
        if m.get("text") and m.get("chat", {}).get("type") == "private":
            try:
                _handle(m["chat"]["id"], m["chat"].get("first_name", ""), m["text"])
                n += 1
            except Exception:
                log.warning("telegram command failed", exc_info=True)
    return n


def start_poller() -> None:
    global _poll_thread
    from .cloudsync import CLOUD_PRIMARY
    if CLOUD_PRIMARY:
        return   # cloud first: the cloud reads the bot (pairing and commands) every 5 minutes
    if _poller_alive() or not tg_config()["token"]:
        return
    _poll_stop.clear()
    _poll_thread = threading.Thread(target=_poll_loop, name="aurivex-telegram", daemon=True)
    _poll_thread.start()


def stop_poller() -> None:
    _poll_stop.set()
