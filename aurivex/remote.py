"""Phone control with the laptop OFF.

The phone cannot write to GitHub (it holds no key). Instead it posts its change ENCRYPTED (Fernet with the
phone key) to a private, unguessable topic on ntfy.sh, a free public message relay that needs no account.
Whoever runs Aurivex next applies it: the laptop within ~30 seconds, or the cloud scan within ~5 minutes.
Only settings changes travel this way (scanner on/off, markets, styles, strategies, alerts, account size,
quiet hours...). Nothing here can place a trade. ntfy.sh only ever sees encrypted bytes.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time

import httpx

from . import db

log = logging.getLogger("aurivex.remote")
RELAY = "https://ntfy.sh"
KEY_APPLIED = "remote_applied"   # message ids already applied
KEY_PATCH = "remote_patch"       # everything the phones changed, merged (re-applied after each cloud import)
ALLOWED = {"robot_on", "ntfy_push", "scanner_on", "groups", "styles", "strategies", "alerts", "sound", "approach_atr", "min_grade", "min_quality",
           "balance", "risk_pct", "daily_loss_pct", "max_open_risk_pct", "risk_by_quality", "confirm_entry", "quiet", "profile"}


def topic(code: str | None = None) -> str:
    from . import feed
    c = feed.normalize(code or feed.phone_code()).replace("-", "")
    return "aurivex-" + hashlib.sha256(("ctl|" + c).encode()).hexdigest()[:28]


def _merge(base: dict, patch: dict) -> dict:
    out = dict(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = {**out[k], **v}
        else:
            out[k] = v
    return out


def fetch(since: str = "12h") -> list[dict]:
    """Decrypted phone commands from the relay (oldest first)."""
    from cryptography.fernet import Fernet
    from . import feed
    f = Fernet(feed.key_for(feed.phone_code()))
    try:
        r = httpx.get(f"{RELAY}/{topic()}/json", params={"poll": "1", "since": since}, timeout=20)
    except Exception as e:
        log.info("relay unreachable: %s", type(e).__name__)
        return []
    out = []
    for line in r.text.splitlines():
        try:
            m = json.loads(line)
            if m.get("event") != "message":
                continue
            raw = m.get("message", "")
            if m.get("attachment", {}).get("url"):   # ntfy turns messages over 4 KB into an attachment
                raw = httpx.get(m["attachment"]["url"], timeout=20).text
            cmd = json.loads(f.decrypt(raw.strip().encode()))
            cmd["_id"] = m["id"]
            cmd["_time"] = m.get("time", 0)
            out.append(cmd)
        except Exception:
            continue   # not ours / not decryptable: ignore
    out.sort(key=lambda c: c["_time"])
    return out


ACTIONS = {"newcoins_scan", "engine_scan", "alerts_test", "newcoins_add", "newcoins_remove", "wa_add", "wa_clear", "tg_token", "tg_code",
           "acct_patch", "real_set", "pos_close", "acct_create", "acct_link", "acct_unlink", "acct_delete", "acct_verify"}
ACCOUNT_ACTIONS = {"acct_patch", "real_set", "pos_close", "acct_create", "acct_link", "acct_unlink", "acct_delete", "acct_verify",
                   "api_call", "person_add"}
MAX_PEOPLE = 2   # the owner and one friend (the app is private for two people)
# writes a phone may send to the cloud's own API (as the owner) while the PC is off
API_CALL_PREFIXES = ("/api/paper/", "/api/journal", "/api/pricealerts", "/api/telegram/chat/", "/api/telegram/test",
                     "/api/profile", "/api/newcoins/")
_actions: list[dict] = []


def send(cmd: dict) -> bool:
    """Laptop -> cloud: post one ENCRYPTED command on the same relay the phones use."""
    from cryptography.fernet import Fernet
    from . import feed
    from .config import PREVIEW
    if PREVIEW:
        return False
    try:
        from . import clock
        body = Fernet(feed.key_for(feed.phone_code())).encrypt(json.dumps({**cmd, "patch": {}, "ts": clock.now()}).encode())
        r = httpx.post(f"{RELAY}/{topic()}", content=body, timeout=15)
        return r.status_code < 400
    except Exception:
        return False


def take_actions() -> list[dict]:
    out = list(_actions)
    _actions.clear()
    return out


def apply_pending() -> int:
    """Apply new phone commands to the settings (laptop and cloud). Returns how many were applied."""
    from . import notify, settings
    from .config import PREVIEW
    if PREVIEW:
        return 0
    done_list = list(db.kv_get(KEY_APPLIED, []) or [])
    done = set(done_list)
    n = 0
    merged = db.kv_get(KEY_PATCH, {}) or {}
    from . import clock
    for c in fetch():
        if c["_id"] in done:
            continue
        try:   # a command is valid for 30 minutes (the cloud applies it within ~5); never replay older ones
            age = clock.now() - float(c.get("ts") or c.get("_time") or 0)
        except (TypeError, ValueError):
            age = 1e9
        if age > 1800 or age < -300:
            done.add(c["_id"]); done_list.append(c["_id"])
            continue
        if c.get("action") in ACCOUNT_ACTIONS:
            _actions.append({k: v for k, v in c.items() if not k.startswith("_") and k != "patch"})
        elif c.get("action") in ACTIONS:
            _actions.append({"action": c["action"], "symbol": c.get("symbol"),
                             "phone": str(c.get("phone") or "")[:20], "apikey": str(c.get("apikey") or "")[:40],
                             "token": str(c.get("token") or "")[:120],
                             "acct_id": c.get("acct_id"), "fields": c.get("fields") if isinstance(c.get("fields"), dict) else {},
                             "enabled": bool(c.get("enabled")), "phrase": str(c.get("phrase") or "")[:80],
                             "pos_id": c.get("pos_id")})
        patch = {k: v for k, v in (c.get("patch") or {}).items() if k in ALLOWED}
        if patch:
            settings.update(patch)
            merged = _merge(merged, patch)
            n += 1
        done.add(c["_id"]); done_list.append(c["_id"])
    if n:
        db.kv_set(KEY_PATCH, merged)
        notify.push("system", "📲 تغيير من الجوال", f"طُبّق {n} تغيير أرسلته من الجوال على إعدادات Aurivex.", telegram=False)
    db.kv_set(KEY_APPLIED, done_list[-300:])   # oldest dropped first
    return n


def _acc_owner(a: dict):
    from . import db as _db
    try:
        return _db.q1("SELECT user_id FROM broker_accounts WHERE id=?", (int(a.get("acct_id") or 0),))
    except (TypeError, ValueError):
        return None


def apply_account_action(a: dict) -> None:
    """Account commands from a phone or the laptop. Applied ONLY where orders run (the cloud), so ids never diverge.
    Keys travel inside the relay message, encrypted with the phone key, and are sealed again with the vault key."""
    from . import accounts, db as _db, notify
    if not accounts.executes_here():
        return
    try:
        _apply_account_action(a, accounts, _db, notify)
    except Exception as e:   # one bad command must never stop the others
        log.warning("account command failed: %s", type(e).__name__)
        notify.push("system", "⚠️ تعذّر تنفيذ أمر حساب", f"{a.get('action')}: {type(e).__name__}")


def _api_call(a: dict, notify) -> None:
    """Run one whitelisted write on the cloud's own API, as the owner, exactly as the PC would."""
    from fastapi.testclient import TestClient
    from . import api, db as _db
    path, method = str(a.get("path") or ""), str(a.get("method") or "POST").upper()
    if method not in ("POST", "DELETE", "PUT", "PATCH") or not path.startswith(API_CALL_PREFIXES) or ".." in path:
        return
    u = _person(a, _db)
    if not u:
        return
    api.app.dependency_overrides[api.current_user] = lambda: u
    try:
        r = TestClient(api.app).request(method, path, json=a.get("body") if isinstance(a.get("body"), (dict, list)) else None)
        if r.status_code >= 400:
            notify.push("system", "⚠️ أمر من الجوال لم ينجح", f"{path}: {str(r.json().get('detail', r.status_code))[:160]}")
    finally:
        api.app.dependency_overrides.pop(api.current_user, None)


def _person(a: dict, _db):
    """The person a phone command is for. Old phones send no user_id: the owner. A user_id that does not
    exist is refused (never silently put a friend's account in the owner's list)."""
    try:
        uid = int(a.get("user_id") or 0)
    except (TypeError, ValueError):
        return None
    if uid:
        return _db.q1("SELECT id, username, display FROM users WHERE id=?", (uid,))
    return _db.q1("SELECT id, username, display FROM users ORDER BY id LIMIT 1")


def _person_add(a: dict, _db, notify) -> None:
    """The owner adds his friend from the phone (PC off). Max two people. The friend gets no password:
    he uses the phone app only (the owner can give him a laptop password later from the PC)."""
    import re
    import secrets
    from . import clock
    name = str(a.get("username") or "").strip().lower()
    display = str(a.get("display") or "").strip()[:40] or name
    if not re.fullmatch(r"[a-z0-9_.-]{3,24}", name):
        notify.push("system", "⚠️ لم يُضف الشخص", "اسم المستخدم: 3 إلى 24 حرفاً إنجليزياً أو أرقاماً، بلا مسافات.")
        return
    if _db.q1("SELECT id FROM users WHERE username=?", (name,)):
        notify.push("system", "ℹ️ الشخص موجود مسبقاً", f"{display}: يظهر في الجوال باسم «{display}».")
        return
    if _db.q1("SELECT COUNT(*) n FROM users")["n"] >= MAX_PEOPLE:
        notify.push("system", "⚠️ لم يُضف الشخص", "Aurivex خاص بشخصين فقط: أنت وصديقك.")
        return
    with _db.tx() as c:
        c.execute("INSERT INTO users(username, display, pw_hash, salt, created_at) VALUES(?,?,?,?,?)",
                  (name, display, "!" + secrets.token_hex(16), secrets.token_hex(16), clock.now()))
    notify.push("system", "✅ أُضيف صديقك", f"{display}: يختار اسمه في تطبيق الجوال ثم يضيف حسابه.")


def _apply_account_action(a, accounts, _db, notify) -> None:
    act = a.get("action")
    if act == "api_call":
        _api_call(a, notify)
        return
    if act == "person_add":
        _person_add(a, _db, notify)
        return
    if act == "acct_create":
        owner = _person(a, _db)
        if owner is None:
            notify.push("system", "⚠️ لم يُضف الحساب", "صاحب الحساب غير موجود في السحابة بعد. أضف الشخص أولاً ثم أعد المحاولة.")
            return
        r = accounts.create(owner["id"] if owner else 1, str(a.get("name") or ""), str(a.get("market") or ""), str(a.get("broker") or ""),
                            a.get("mode"), a.get("balance"), a.get("secret") if isinstance(a.get("secret"), dict) else None)
        if not r.get("error") and a.get("auto_on"):
            accounts.want_auto(r["id"])     # switched on by itself the moment the account is connected (accounts.verify)
        if not r.get("error") and a.get("secret"):
            r = accounts.verify(r["id"])
        elif not r.get("error") and a.get("auto_on"):     # paper account: nothing to connect
            r = accounts.update(r["id"], owner["id"], auto_on=True) or r
        if r.get("error") and not r.get("id"):
            notify.push("system", "⚠️ لم يُضف الحساب", r["error"])
        elif r.get("status") == "ready":
            notify.push("system", "✅ أُضيف الحساب ومتصل", f"{r['name']}: الرصيد {r.get('balance')}")
        elif r.get("status") == "linking":
            notify.push("system", "⏳ أُضيف الحساب، والربط جارٍ", f"{r['name']}: {r.get('error') or ''}"
                        + ("\nسيبدأ التداول عليه وحده بعد الاتصال." if a.get("auto_on") else ""))
        else:
            notify.push("system", "⚠️ أُضيف الحساب لكن الاتصال لم ينجح", f"{r['name']}: {r.get('error') or r.get('status')}")
        return
    row = _acc_owner(a)
    if act in ("acct_link", "acct_unlink", "acct_delete", "acct_verify") and row:
        aid = int(a["acct_id"])
        if act == "acct_link" and isinstance(a.get("secret"), dict):
            r = accounts.link(aid, row["user_id"], a["secret"])
        elif act == "acct_unlink":
            r = accounts.unlink(aid, row["user_id"])
        elif act == "acct_delete":
            r = accounts.delete(aid, row["user_id"])
        else:
            r = accounts.verify(aid)
        if r.get("error"):
            notify.push("system", "⚠️ أمر الحساب لم ينجح", r["error"])
        return
    if act == "acct_patch" and a.get("acct_id"):
        if row:
            f = {k: v for k, v in (a.get("fields") or {}).items() if k in ("signals_on", "auto_on", "risk", "prop", "name", "balance")}
            r = accounts.update(int(a["acct_id"]), row["user_id"], **f)
            if r.get("error"):
                notify.push("system", "⚠️ لم يُطبّق تغيير الحساب", r["error"])
    elif act == "pos_close" and a.get("pos_id"):
        if row:
            r = accounts.close_position(int(a["acct_id"]), row["user_id"], int(a["pos_id"]))
            notify.push("system", "📲 إغلاق صفقة من الجوال", r.get("error") or "أُغلقت الصفقة كما طلبت.")
    elif act == "real_set":
        # OFF: everyone at once. ON: only with the exact sentence, for the person named (owner by default),
        # and every activation is announced on Telegram so a surprise is seen at once.
        if a.get("enabled"):
            owner = _person(a, _db)
            if owner is None:
                notify.push("system", "⚠️ لم يُفعّل التداول الحقيقي", "الشخص غير موجود في السحابة.")
                return
            r = accounts.set_real(owner["id"], True, str(a.get("phrase") or ""))
            who = owner["display"] or owner["username"]
            notify.push("system", "⚠️ لم يُفعّل التداول الحقيقي" if r.get("error") else f"🔴 فُعّل التداول الحقيقي من الجوال ({who})",
                        r.get("error") or "إذا لم تكن أنت، أوقفه فوراً من «الحسابات».")
        else:
            # the owner's phone (or an old phone, or the laptop) stops EVERYONE; the friend's phone stops only the friend
            first = _db.q1("SELECT id FROM users ORDER BY id LIMIT 1")
            me = _person(a, _db) if a.get("user_id") else None
            if me and first and me["id"] != first["id"]:
                ids = {me["id"]}
            else:
                ids = {r["id"] for r in _db.q("SELECT id FROM users")} | {r["user_id"] for r in _db.q("SELECT DISTINCT user_id FROM broker_accounts")}
            for uid in ids:
                accounts.set_real(uid, False)


def reapply_saved() -> None:
    """Cloud: after importing the laptop's settings, put back what the phones changed since."""
    from . import settings
    p = db.kv_get(KEY_PATCH, {}) or {}
    if p:
        settings.update(p)


def laptop_loop(stop) -> None:
    from . import newcoins, notify
    stop.wait(15)
    while not stop.is_set():
        try:
            apply_pending()
            for a in take_actions():
                if a["action"] == "newcoins_scan":
                    newcoins.scan()
                elif a["action"] == "alerts_test":
                    notify.push("system", "🔔 تجربة تنبيه من الجوال", "وصل أمرك، والتنبيهات تعمل.", telegram=False)
                elif a["action"] == "wa_add" and a.get("phone") and a.get("apikey"):
                    notify.wa_add(a["phone"], a["apikey"])
                elif a["action"] == "wa_clear":
                    notify.wa_clear()
                else:
                    apply_account_action(a)
        except Exception:
            log.debug("remote apply failed", exc_info=True)
        stop.wait(30)


_ = time
