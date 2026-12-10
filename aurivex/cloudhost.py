"""Cloud host mode (Render free web service, no card): the whole Aurivex app runs 24/7 in the
cloud and takes over the moment the laptop is off.

Turned on by AURIVEX_CLOUD=1. Needs GH_TOKEN + CLOUD_REPO (the owner's PRIVATE state repo) and
TG_TOKEN. Render's disk is wiped on every restart, so the state lives in the private repo:
- On boot: restore cloud/host.db (accounts, signals, sealed ledger, paper trades) or, the first
  time, build it from the laptop's exports (validations, settings, accounts, Telegram phones).
- Every 10 min: back up cloud/host.db when it changed; pick up new exports from the laptop.
- Standby: while the laptop's heartbeat is fresh, the cloud copy does not scan, watch prices or
  answer Telegram, so nothing is sent twice and the bot is never polled by two machines.
- Keep-awake: Render sleeps a free service after 15 min without visits, so it visits itself.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import sqlite3
import tempfile
import threading
import time

import httpx

log = logging.getLogger("aurivex.cloudhost")
API = "https://api.github.com"
HEARTBEAT_FRESH = 25 * 60
_stand = {"until": 0.0, "value": False, "laptop_ts": 0.0}
_stop = threading.Event()
_shas: dict[str, str] = {}
state = {"restored": None, "last_backup": None, "error": None}


def enabled() -> bool:
    return os.environ.get("AURIVEX_CLOUD") == "1"


def _h(raw: bool = False) -> dict:
    h = {"Authorization": f"Bearer {os.environ.get('GH_TOKEN', '')}", "X-GitHub-Api-Version": "2022-11-28"}
    h["Accept"] = "application/vnd.github.raw+json" if raw else "application/vnd.github+json"
    return h


def _repo() -> str:
    return os.environ.get("CLOUD_REPO", "")


def get_file(path: str) -> tuple[bytes | None, str | None]:
    """(content, sha) of a file in the private repo, or (None, None)."""
    try:
        meta = httpx.get(f"{API}/repos/{_repo()}/contents/{path}", headers=_h(), timeout=30)
        if meta.status_code != 200:
            return None, None
        sha = meta.json().get("sha")
        raw = httpx.get(f"{API}/repos/{_repo()}/contents/{path}", headers=_h(raw=True), timeout=60)
        return (raw.content if raw.status_code == 200 else None), sha
    except Exception as e:
        log.warning("get %s failed: %s", path, type(e).__name__)
        return None, None


def put_file(path: str, data: bytes, message: str, sha: str | None) -> str | None:
    body = {"message": message, "content": base64.b64encode(data).decode()}
    if sha:
        body["sha"] = sha
    try:
        r = httpx.put(f"{API}/repos/{_repo()}/contents/{path}", headers=_h(), json=body, timeout=120)
        if r.status_code in (200, 201):
            return r.json()["content"]["sha"]
        log.warning("put %s -> %s %s", path, r.status_code, r.text[:200])
    except Exception as e:
        log.warning("put %s failed: %s", path, type(e).__name__)
    return None


# ------------------------------------------------------------------ standby (laptop on?)
def standby() -> bool:
    if not enabled():
        return False
    now = time.time()
    if now < _stand["until"]:
        return _stand["value"]
    data, _ = get_file("cloud/heartbeat.json")
    ts = 0.0
    try:
        ts = float(json.loads(data or b"{}").get("ts", 0))
    except Exception:
        pass
    from . import clock
    _stand.update(value=clock.now() - ts < HEARTBEAT_FRESH, until=now + 60, laptop_ts=ts)
    return _stand["value"]


# ------------------------------------------------------------------ state in / out
def _import_exports(force: bool = False) -> bool:
    """Apply the laptop's exports when they changed. Returns True when something was applied."""
    from . import auth, db, notify, settings  # noqa: F401
    changed = False
    for name in ("validations.json", "settings.json", "users.json", "telegram.json"):
        data, sha = get_file(f"cloud/{name}")
        if data is None or (not force and _shas.get(name) == sha):
            continue
        _shas[name] = sha
        obj = json.loads(data.decode("utf-8"))
        if name == "validations.json":
            with db.tx() as c:
                c.execute("DELETE FROM validations")
                for r in obj:
                    c.execute("INSERT INTO validations(key,symbol,timeframe,strategy,objective,grade,passed,data,updated_at) "
                              "VALUES(?,?,?,?,?,?,?,?,?)", (r["key"], r["symbol"], r["timeframe"], r["strategy"],
                                                            r["objective"], r["grade"], r["passed"], r["data"], r["updated_at"]))
        elif name == "settings.json":
            settings.update(obj)
        elif name == "users.json":
            with db.tx() as c:
                for u in obj:
                    c.execute("INSERT INTO users(username, display, pw_hash, salt, created_at) VALUES(?,?,?,?,?) "
                              "ON CONFLICT(username) DO UPDATE SET display=excluded.display, pw_hash=excluded.pw_hash, "
                              "salt=excluded.salt", (u["username"], u["display"], u["pw_hash"], u["salt"], u["created_at"]))
        elif name == "telegram.json":
            cfg = notify.tg_config()
            known = {str(x["id"]): x for x in cfg["chats"]}
            cfg["chats"] = [known.get(str(c), {"id": c, "name": "جوال"}) for c in obj.get("chats", [])]
            notify.tg_save(cfg)
        changed = True
    cfg = notify.tg_config()
    if os.environ.get("TG_TOKEN") and cfg["token"] != os.environ["TG_TOKEN"]:
        cfg["token"] = os.environ["TG_TOKEN"]
        notify.tg_save(cfg)
    return changed


def restore() -> None:
    from . import config, db
    data, sha = get_file("cloud/host.db")
    if data:
        path = config.DB_PATH
        for suffix in ("", "-wal", "-shm"):
            try:
                os.remove(str(path) + suffix)
            except FileNotFoundError:
                pass
        with open(path, "wb") as fh:
            fh.write(data)
        _shas["host.db"] = sha
        log.info("restored host.db (%d bytes)", len(data))
    db.init()
    _import_exports(force=True)
    state["restored"] = time.time()


def _digest() -> str:
    from . import db
    parts = [db.q("SELECT id, status, r_result FROM signals ORDER BY id"), db.q("SELECT seq, hash FROM ledger ORDER BY seq"),
             db.q("SELECT id, status FROM paper_trades ORDER BY id"), db.kv_get("app_settings"), db.kv_get("telegram")]
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def backup(force: bool = False) -> bool:
    from . import config
    d = _digest()
    if not force and state.get("digest") == d:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        snap = os.path.join(tmp, "host.db")
        src = sqlite3.connect(str(config.DB_PATH))
        dst = sqlite3.connect(snap)
        src.backup(dst)
        dst.execute("DELETE FROM sessions")  # never store login sessions in the repo
        dst.commit()
        dst.execute("VACUUM")
        dst.close()
        src.close()
        data = open(snap, "rb").read()
    sha = put_file("cloud/host.db", data, "cloud host backup", _shas.get("host.db"))
    if sha is None:  # sha moved (or first write): fetch and retry once
        _, cur = get_file("cloud/host.db")
        sha = put_file("cloud/host.db", data, "cloud host backup", cur)
    if sha:
        _shas["host.db"] = sha
        state.update(digest=d, last_backup=time.time())
        return True
    return False


# ------------------------------------------------------------------ background
def _loop() -> None:
    tick = 0
    url = os.environ.get("RENDER_EXTERNAL_URL", "")
    while not _stop.is_set():
        try:
            if url:
                httpx.get(url + "/api/status", timeout=20)  # keep the free instance awake
            if tick % 2 == 0:  # every 10 min
                _import_exports()
                backup()
        except Exception as e:
            state["error"] = type(e).__name__
            log.warning("cloud host loop: %s", e)
        tick += 1
        _stop.wait(300)


def start() -> None:
    threading.Thread(target=_loop, name="aurivex-cloudhost", daemon=True).start()


def shutdown() -> None:
    _stop.set()
    try:
        backup()
    except Exception:
        pass
