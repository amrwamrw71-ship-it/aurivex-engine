"""Phone feed: what the Aurivex phone app (APK) shows, published to the engine repo ENCRYPTED.

- state/feed.enc : Fernet token (key derived from the phone pairing code) of a JSON snapshot:
                   active signals, recent results, alerts, market watch, track record.
- state/ping.json: PLAIN tiny counter {"seq", "ts", "kinds"} so the phone can notice "something new"
                   in the background without decrypting anything (no prices, no symbols).

The pairing code (20 characters, 100 random bits) is shown in the laptop app; the owner and his
friend type it once in the phone app. Key = PBKDF2-HMAC-SHA256(code, salt, 200k) -> Fernet key.
Publishers: the laptop (every minute, only when something changed) and the cloud scan.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import time

from cryptography.fernet import Fernet

from . import clock, db

log = logging.getLogger("aurivex.feed")
CODE_KEY = "phone_code"
SALT = b"aurivex-phone-v1"
ITER = 200_000
B32 = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I: easy to type on a phone
_state = {"digest": None, "last_publish": None, "error": None}


# ------------------------------------------------------------------ pairing code -> key
def new_code() -> str:
    raw = "".join(secrets.choice(B32) for _ in range(20))
    return "-".join(raw[i:i + 4] for i in range(0, 20, 4))


def normalize(code: str) -> str:
    c = "".join(ch for ch in code.upper() if ch in B32)
    return "-".join(c[i:i + 4] for i in range(0, len(c), 4))


def phone_code() -> str:
    """Local (laptop) code; the cloud gets it inside the encrypted state bundle (phone.json)."""
    env = os.environ.get("AURIVEX_PHONE_CODE")
    if env:
        return normalize(env)
    c = db.kv_get(CODE_KEY)
    if not c:
        c = new_code()
        db.kv_set(CODE_KEY, c)
    return c


def key_for(code: str) -> bytes:
    raw = hashlib.pbkdf2_hmac("sha256", normalize(code).replace("-", "").encode(), SALT, ITER, dklen=32)
    return base64.urlsafe_b64encode(raw)


def encrypt(obj: dict, code: str | None = None) -> bytes:
    return Fernet(key_for(code or phone_code())).encrypt(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode())


def decrypt(token: bytes, code: str | None = None) -> dict:
    return json.loads(Fernet(key_for(code or phone_code())).decrypt(token))


# ------------------------------------------------------------------ snapshot
SIG_FIELDS = ("id", "symbol", "name_ar", "timeframe", "strategy_ar", "direction", "entry", "entry_zone", "stop", "target",
              "tp1", "tp2", "rr", "grade", "score", "quality", "published_at", "valid_until", "status", "outcome",
              "r_result", "closed_at", "explanation", "regime")


def _slim(sig: dict) -> dict:
    out = {k: sig.get(k) for k in SIG_FIELDS}
    if out["tp1"] is None:
        out["tp1"] = sig["entry"] + 0.5 * (sig["target"] - sig["entry"])
        out["tp2"] = sig["target"]
    st = sig.get("stats") or {}
    out["stats"] = {k: st.get(k) for k in ("n", "win_rate", "wr_low", "wr_high", "expectancy", "profit_factor")}
    tm = sig.get("timemachine") or {}
    out["tm"] = {k: tm.get(k) for k in ("p_target", "p_stop", "p_neither", "breakeven")} if tm else None
    ag = sig.get("agents") or {}
    out["agents"] = [{"n": a["name_ar"], "v": a["vote"], "r": a["reason"], "m": a.get("mandatory", False)}
                     for a in (ag.get("agree", []) + ag.get("neutral", []) + ag.get("disagree", []))]
    out["uid"] = sig["id"]
    from .config import MIN_RR
    out["legacy"] = (sig.get("rr") or 0) < MIN_RR and sig.get("profile") not in ("high_acc", "scalp")   # old rule, not the book
    out["profile"] = sig.get("profile", "big_rr")
    return out


def _instruments(symbols: set[str]) -> dict:
    import math
    from .config import INSTRUMENT_MAP
    out = {}
    for s in symbols:
        i = INSTRUMENT_MAP.get(s)
        if i:
            out[s] = {"name_ar": i.name_ar, "cls": i.asset_class, "contract": i.contract, "provider": i.provider,
                      "psym": i.provider_symbol, "dec": max(0, int(round(-math.log10(i.pip)))) if i.pip < 1 else 0}
    return out


def build(source: str, include_watch: bool = True, previous: dict | None = None) -> dict:
    from . import notify, settings
    from .watch import signal_rows, track_record
    active = [_slim(s) for s in signal_rows("WHERE status='ACTIVE'", limit=50)]
    closed = [_slim(s) for s in signal_rows("WHERE status!='ACTIVE'", limit=40)]
    alerts = []
    for a in (db.kv_get(notify.FEED_KEY, []) or [])[-60:]:
        if not a.get("title"):
            continue
        uid = hashlib.sha1(f"{source}|{a['id']}|{a['ts']}".encode()).hexdigest()[:12]
        alerts.append({"uid": uid, "ts": a["ts"], "kind": a["kind"], "title": a["title"], "body": a["body"],
                       "symbol": a.get("symbol"), "sid": a.get("signal_id")})
    watch = None
    if include_watch:
        watch = _watch_snapshot()
    if watch is None and previous:
        watch = previous.get("watch")  # keep the last market picture (it carries its own time)
    s = settings.get()
    symbols = {x["symbol"] for x in active + closed}
    if watch:
        for g in watch.get("groups", {}).values():
            symbols |= {x["symbol"] for x in g}
    tr = track_record()
    return {"v": 1, "ts": clock.now(), "source": source, "active": active, "closed": closed, "alerts": alerts,
            "watch": watch, "instruments": _instruments(symbols),
            "track": {k: tr.get(k) for k in ("n", "win_rate", "wr_low", "wr_high", "expectancy", "profit_factor", "total_r")},
            "scanner_on": s["scanner_on"], "min_grade": s["min_grade"]}


def _watch_snapshot() -> dict | None:
    """Top markets per group from the engine's background board (only meaningful on the laptop)."""
    from . import engine
    from .config import WATCH_GROUPS
    from .watch import watch
    if not engine.weather_board.get("items"):
        return None
    groups = {}
    for g in WATCH_GROUPS:
        if g == "all":
            continue
        try:
            items = watch(g)["items"][:6]
        except Exception:
            continue
        groups[g] = [{"symbol": x["symbol"], "name_ar": x.get("name_ar"), "price": x.get("price"),
                      "chg": x.get("change_pct"), "ready": x.get("readiness"), "bias": x.get("bias"),
                      "label": x.get("label"), "status": x.get("status"), "why": (x.get("why") or [])[:3],
                      "n_sig": len(x.get("signals") or [])} for x in items]
    return {"ts": clock.now(), "groups": groups,
            "names": {g: WATCH_GROUPS[g]["name_ar"] for g in groups}}


def carry_over(feed: dict, prev: dict | None) -> None:
    """Cloud side: signals the laptop published that are still valid stay on the phones (marked 'carried':
    the cloud cannot follow them; the laptop finishes their tracking when it runs again)."""
    if not prev:
        return
    now = clock.now()
    have = {s["id"] for s in feed["active"]}
    for s in prev.get("active", []):
        if s["id"] in have or s.get("legacy") or not s.get("valid_until") or s["valid_until"] <= now:
            continue
        if prev.get("source") == "laptop" or s.get("carried"):
            feed["active"].append(dict(s, carried=True))


def digest(feed: dict) -> str:
    """What counts as 'changed' for the phone (prices and watch drift do not wake phones up)."""
    key = [[(s["id"], s["status"]) for s in feed["active"]], [(s["id"], s["status"]) for s in feed["closed"]],
           [a["uid"] for a in feed["alerts"]], feed["scanner_on"]]
    return hashlib.sha1(json.dumps(key).encode()).hexdigest()


def ping_for(feed: dict, prev_seq: int) -> dict:
    kinds = [a["kind"] for a in feed["alerts"][-5:]]
    return {"seq": prev_seq + 1, "ts": feed["ts"], "kinds": kinds, "active": len(feed["active"])}


# ------------------------------------------------------------------ publishers
def publish_files(state_dir: str, source: str = "cloud", include_watch: bool = False) -> bool:
    """Cloud side: write state/feed.enc + state/ping.json when the phone-relevant content changed."""
    prev = None
    fp, pp = os.path.join(state_dir, "feed.enc"), os.path.join(state_dir, "ping.json")
    if os.path.exists(fp):
        try:
            prev = decrypt(open(fp, "rb").read())
        except Exception:
            prev = None
    feed = build(source, include_watch=include_watch, previous=prev)
    carry_over(feed, prev)
    if prev and digest(prev) == digest(feed):
        return False
    seq = 0
    if os.path.exists(pp):
        try:
            seq = int(json.load(open(pp)).get("seq", 0))
        except Exception:
            seq = 0
    with open(fp, "wb") as fh:
        fh.write(encrypt(feed))
    with open(pp, "w") as fh:
        json.dump(ping_for(feed, seq), fh)
    return True


def publish_repo(force: bool = False) -> bool:
    """Laptop side: push the feed to the engine repo through the GitHub CLI (only when changed,
    or every 15 minutes so the market picture and 'last update' stay fresh)."""
    from . import cloudsync
    from .config import PREVIEW
    repo = db.kv_get(cloudsync.ENGINE_KEY)
    if PREVIEW or not repo or not cloudsync.gh_exe():
        return False   # a preview copy must never overwrite the real phone feed
    feed = build("laptop", include_watch=True)
    d = digest(feed)
    stale = not _state["last_publish"] or time.time() - _state["last_publish"] > 900
    if not force and d == _state["digest"] and not stale:
        return False
    r = cloudsync._gh(["api", f"repos/{repo}/contents/state/ping.json", "--jq", ".content"])
    seq = 0
    if r.returncode == 0 and r.stdout.strip():
        try:
            seq = int(json.loads(base64.b64decode(r.stdout.strip())).get("seq", 0))
        except Exception:
            seq = 0
    ok = cloudsync.put_bytes(repo, "state/feed.enc", encrypt(feed), "phone feed")
    if ok and (d != _state["digest"] or force):
        ok = cloudsync.put_bytes(repo, "state/ping.json", json.dumps(ping_for(feed, seq)).encode(), "phone ping")
    if ok:
        _state.update(digest=d, last_publish=time.time(), error=None)
    else:
        _state["error"] = "publish failed"
    return ok


def status() -> dict:
    return {"code": phone_code(), "last_publish": _state["last_publish"], "error": _state["error"]}
