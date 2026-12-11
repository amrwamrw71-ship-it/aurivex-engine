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
ALLOWED = {"scanner_on", "groups", "styles", "strategies", "alerts", "sound", "approach_atr", "min_grade", "min_quality",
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
            cmd = json.loads(f.decrypt(m["message"].encode()))
            cmd["_id"] = m["id"]
            cmd["_time"] = m.get("time", 0)
            out.append(cmd)
        except Exception:
            continue   # not ours / not decryptable: ignore
    out.sort(key=lambda c: c["_time"])
    return out


ACTIONS = {"newcoins_scan", "engine_scan", "alerts_test", "newcoins_add", "newcoins_remove", "wa_add", "wa_clear", "tg_token", "tg_code"}
_actions: list[dict] = []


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
    done = set(db.kv_get(KEY_APPLIED, []) or [])
    n = 0
    merged = db.kv_get(KEY_PATCH, {}) or {}
    for c in fetch():
        if c["_id"] in done:
            continue
        if c.get("action") in ACTIONS:
            _actions.append({"action": c["action"], "symbol": c.get("symbol"),
                             "phone": str(c.get("phone") or "")[:20], "apikey": str(c.get("apikey") or "")[:40],
                             "token": str(c.get("token") or "")[:120]})
        patch = {k: v for k, v in (c.get("patch") or {}).items() if k in ALLOWED}
        if patch:
            settings.update(patch)
            merged = _merge(merged, patch)
            n += 1
        done.add(c["_id"])
    if n:
        db.kv_set(KEY_PATCH, merged)
        notify.push("system", "📲 تغيير من الجوال", f"طُبّق {n} تغيير أرسلته من الجوال على إعدادات Aurivex.", telegram=False)
    db.kv_set(KEY_APPLIED, list(done)[-300:])
    return n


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
        except Exception:
            log.debug("remote apply failed", exc_info=True)
        stop.wait(30)


_ = time
