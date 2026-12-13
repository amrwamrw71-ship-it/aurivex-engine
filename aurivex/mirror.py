"""Phone mirror: the phone app runs the SAME screens as the desktop app.

The laptop (or the cloud scan) answers every read-only screen request of the desktop app once, packs the
answers into one JSON, encrypts it with the phone pairing code and publishes it as state/mirror.enc.
The phone app runs the desktop web files unchanged and answers their requests from this mirror; live
prices and charts are fetched directly by the phone. Writes (settings, Telegram, lab runs) stay on the
laptop. Nothing here can place a trade.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time

from . import clock, db

log = logging.getLogger("aurivex.mirror")
_state = {"digest": None, "last": 0.0}

BASE = ["/api/me", "/api/overview", "/api/signals?status=active", "/api/signals?status=closed", "/api/signals?status=all",
        "/api/watch/groups", "/api/watch?group=all", "/api/health", "/api/problems", "/api/calendar?impact=High",
        "/api/calendar?impact=Medium", "/api/calendar?impact=Low", "/api/ledger", "/api/lab", "/api/notrade",
        "/api/newcoins", "/api/settings", "/api/riskstate", "/api/calibration", "/api/instruments", "/api/chat",
        "/api/paper", "/api/journal", "/api/scanner", "/api/engine", "/api/telegram", "/api/whatsapp",
        "/api/alerts?since=0", "/api/quotes", "/api/prices", "/api/users", "/api/reports", "/api/pricealerts", "/api/accounts", "/api/brokers", "/api/invest"]
QUICK = ["الذهب", "الميم", "الكريبتو", "الفوركس", "المؤشرات", "إشارات", "تقرير", "مخاطري", "عملات جديدة", "مساعدة"]
SKIP_LOCAL = {"/api/phone", "/api/phoneapp", "/api/cloudhost", "/api/users"}   # laptop-only panels


def _owner() -> dict | None:
    return db.q1("SELECT id, username, display FROM users ORDER BY id LIMIT 1")


def people() -> list[dict]:
    """The two people of this private app (owner first). The phone asks once "who uses this phone?"."""
    return [{"id": r["id"], "username": r["username"], "display": r["display"] or r["username"]}
            for r in db.q("SELECT id, username, display FROM users ORDER BY id")]


def adopt_cloud_people() -> int:
    """Laptop: a friend added from the phone exists first in the cloud. Copy him here with the SAME id
    (accounts are keyed by user id in the cloud), with an unusable password until the owner sets one."""
    import secrets
    try:
        from . import accounts
        if accounts.executes_here():
            return 0
        cloud = accounts.cloud_view().get("people") or []
    except Exception:
        return 0
    n = 0
    for p in cloud if isinstance(cloud, list) else []:
        try:
            pid, name = int(p.get("id")), str(p.get("username") or "").strip().lower()
        except (TypeError, ValueError, AttributeError):
            continue
        if not name or db.q1("SELECT id FROM users WHERE username=?", (name,)) or db.q1("SELECT id FROM users WHERE id=?", (pid,)):
            continue
        with db.tx() as c:
            c.execute("INSERT INTO users(id, username, display, pw_hash, salt, created_at) VALUES(?,?,?,?,?,?)",
                      (pid, name, str(p.get("display") or name)[:40], "!" + secrets.token_hex(16), secrets.token_hex(16), clock.now()))
        n += 1
    return n


def build() -> dict:
    from fastapi.testclient import TestClient
    from . import api
    from .config import WATCH_GROUPS
    adopt_cloud_people()
    u = _owner()
    if not u:
        return {}
    api.app.dependency_overrides[api.current_user] = lambda: u
    out: dict[str, object] = {}
    try:
        c = TestClient(api.app)
        paths = list(BASE) + [f"/api/watch?group={g}" for g in WATCH_GROUPS if g != "all"]
        for p in paths:
            try:
                r = c.get(p)
                if r.status_code == 200:
                    out[p] = r.json()
            except Exception:
                log.debug("mirror %s failed", p, exc_info=True)
        ids = []
        for key in ("/api/signals?status=active", "/api/signals?status=closed"):
            ids += [s["id"] for s in (out.get(key) or [])[:40] if isinstance(s, dict) and s.get("id")]
        for sid in dict.fromkeys(ids):
            try:
                for suffix in ("", "/timemachine"):
                    r = c.get(f"/api/signals/{sid}{suffix}")
                    if r.status_code == 200:
                        out[f"/api/signals/{sid}{suffix}"] = r.json()
            except Exception:
                pass
        # every person's accounts (the laptop reads these; the phone uses the owner's /api/accounts)
        try:
            from . import accounts as _acc
            for usr in db.q("SELECT id, username, display FROM users"):
                api.app.dependency_overrides[api.current_user] = (lambda x: (lambda: x))(usr)
                r = c.get("/api/accounts")
                if r.status_code == 200:
                    out[f"accounts:{usr['id']}"] = r.json()
                    for a in r.json().get("accounts", []):
                        d = c.get(f"/api/accounts/{a['id']}/detail")
                        if d.status_code == 200:
                            out[f"accounts:{usr['id']}:{a['id']}"] = d.json()
                            if usr["id"] == u["id"]:
                                out[f"/api/accounts/{a['id']}/detail"] = d.json()
            api.app.dependency_overrides[api.current_user] = lambda: u
            _ = _acc
        except Exception:
            log.debug("mirror accounts failed", exc_info=True)
        # ready answers for the chat's quick buttons (without writing them into the laptop's chat history)
        from . import chat
        real_log = chat._log
        chat._log = lambda role, text, cards=None: {"role": role, "ts": clock.now(), "text": text, "cards": cards or []}
        try:
            for q in QUICK:
                try:
                    out["chat:" + q] = {"messages": api.clean(chat.answer(q, u["id"]))}
                except Exception:
                    pass
        finally:
            chat._log = real_log
    finally:
        api.app.dependency_overrides.pop(api.current_user, None)
    out["people"] = people()
    from . import remote as _rm
    return {"v": 1, "ts": clock.now(), "responses": out, "people": out["people"], "remote": _remote(u), "apk": _apk(), "relay": {"url": _rm.RELAY, "topic": _rm.topic()}}


def _apk() -> dict | None:
    """The newest phone app built on the laptop (the phone offers to update when it is newer)."""
    try:
        from .config import ROOT
        g = (ROOT / "mobile" / "android" / "app" / "build.gradle").read_text(encoding="utf-8")
        import re
        v = re.search(r'versionName "([^"]+)"', g).group(1)
        return {"version": v, "path": "/dl/Aurivex-Android.apk"} if (ROOT / "mobile" / "dist" / "Aurivex-Android.apk").exists() else None
    except Exception:
        return None


def _remote(u: dict) -> dict | None:
    """Laptop only: the live link + a phone session, so the phone controls the real app while the laptop runs."""
    if os.environ.get("AURIVEX_CLOUD") or os.environ.get("AURIVEX_STATE_DIR"):
        return None
    try:
        from . import auth, tunnel
        url = tunnel.state.get("url")
        if not url:
            return None
        tok = db.kv_get("phone_session")
        ok = tok and db.q1("SELECT 1 AS x FROM sessions WHERE token=? AND expires_at>?", (tok, time.time() + 86400))
        if not ok:
            tok = auth.session_for_user(u["id"])
            db.kv_set("phone_session", tok)
        return {"url": url, "token": tok}
    except Exception:
        return None


def _digest(m: dict) -> str:
    r = dict(m.get("responses", {}))
    for k in ("/api/quotes", "/api/prices", "/api/health", "/api/engine", "/api/scanner"):
        r.pop(k, None)
    return hashlib.sha1(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()


def encrypted(m: dict) -> bytes:
    """Fernet(phone key) over zlib-compressed JSON (the phone inflates it with DecompressionStream)."""
    import zlib
    from cryptography.fernet import Fernet
    from . import feed
    raw = zlib.compress(json.dumps(m, ensure_ascii=False, separators=(",", ":"), default=str).encode(), 9)
    return Fernet(feed.key_for(feed.phone_code())).encrypt(raw)


def publish_repo(force: bool = False) -> bool:
    """Laptop: push state/mirror.enc when screens changed, or every 10 minutes."""
    from . import cloudsync
    from .config import PREVIEW
    repo = db.kv_get(cloudsync.ENGINE_KEY)
    if PREVIEW or not repo or not cloudsync.gh_exe():
        return False
    if not force and time.time() - _state["last"] < 300:
        return False
    m = build()
    if not m:
        return False
    d = _digest(m)
    if not force and d == _state["digest"] and time.time() - _state["last"] < 600:
        return False
    ok = cloudsync.put_bytes(repo, "state/mirror.enc", encrypted(m), "phone screens")
    if ok:
        _state.update(digest=d, last=time.time())
    return ok


def due(state_dir: str, feed_changed: bool) -> bool:
    """Cloud: rebuild the screens when the feed changed, or every 15 minutes."""
    p = os.path.join(state_dir, "mirror.enc")
    if feed_changed or not os.path.exists(p):
        return True
    try:
        import zlib
        from cryptography.fernet import Fernet
        from . import feed
        m = json.loads(zlib.decompress(Fernet(feed.key_for(feed.phone_code())).decrypt(open(p, "rb").read())))
        return clock.now() - float(m.get("ts", 0)) > 900
    except Exception:
        return True


def publish_files(state_dir: str) -> bool:
    """Cloud: write state/mirror.enc next to the feed."""
    m = build()
    if not m:
        return False
    p = os.path.join(state_dir, "mirror.enc")
    with open(p, "wb") as fh:
        fh.write(encrypted(m))
    return True
