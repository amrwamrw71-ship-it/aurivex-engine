"""Laptop side of the cloud scanner: every 10 minutes, while Aurivex runs on this computer,
tell the private GitHub repo "the laptop is on" (heartbeat) and keep the cloud copy of the
validated strategies, the switches and the Telegram setup in step. Uses the official GitHub CLI
(tools/gh) signed in by the owner. Never raises; does nothing until a cloud repo is set up."""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import clock, config, db

log = logging.getLogger("aurivex.cloudsync")
REPO_KEY = "cloud_repo"
HASH_KEY = "cloud_hashes"
INTERVAL = 600
_stop = threading.Event()
_thread: threading.Thread | None = None
status = {"last_ok": None, "error": None}


def gh_exe() -> str | None:
    local = config.ROOT / "tools" / "gh" / "bin" / "gh.exe"
    return str(local) if local.exists() else shutil.which("gh")


def _gh(args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([gh_exe(), *args], input=stdin, capture_output=True, text=True, encoding="utf-8",
                          timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def put_file(repo: str, path: str, content: str, message: str) -> bool:
    sha = ""
    r = _gh(["api", f"repos/{repo}/contents/{path}", "--jq", ".sha"])
    if r.returncode == 0:
        sha = r.stdout.strip()
    body = {"message": message, "content": base64.b64encode(content.encode("utf-8")).decode()}
    if sha:
        body["sha"] = sha
    r = _gh(["api", "-X", "PUT", f"repos/{repo}/contents/{path}", "--input", "-"], stdin=json.dumps(body))
    if r.returncode != 0:
        log.warning("cloud sync %s failed: %s", path, r.stderr[:200])
    return r.returncode == 0


ENGINE_KEY = "engine_repo"


def put_bytes(repo: str, path: str, data: bytes, message: str) -> bool:
    sha = ""
    r = _gh(["api", f"repos/{repo}/contents/{path}", "--jq", ".sha"])
    if r.returncode == 0:
        sha = r.stdout.strip()
    body = {"message": message, "content": base64.b64encode(data).decode()}
    if sha:
        body["sha"] = sha
    r = _gh(["api", "-X", "PUT", f"repos/{repo}/contents/{path}", "--input", "-"], stdin=json.dumps(body))
    if r.returncode != 0:
        log.warning("cloud sync %s failed: %s", path, r.stderr[:200])
    return r.returncode == 0


def _sync_private() -> bool:
    """Private-repo mode (the 30-minute scanner in <owner>/aurivex-cloud): plain files, private repo."""
    repo = db.kv_get(REPO_KEY)
    if not repo:
        return False
    from . import cloud, notify
    ok = put_file(repo, "cloud/heartbeat.json", json.dumps({"ts": clock.now()}), "laptop heartbeat")
    hashes = db.kv_get(HASH_KEY, {}) or {}
    with tempfile.TemporaryDirectory() as tmp:
        new = cloud.export(tmp)
        tg = notify.tg_config()
        chats_txt = json.dumps({"chats": [str(x["id"]) for x in tg["chats"]]})
        Path(tmp, "telegram.json").write_text(chats_txt, encoding="utf-8")
        new["telegram.json"] = hashlib.sha1(chats_txt.encode()).hexdigest()
        for name, h in new.items():
            if hashes.get(name) != h and put_file(repo, f"cloud/{name}", Path(tmp, name).read_text(encoding="utf-8"), f"sync {name}"):
                hashes[name] = h
    tok_h = hashlib.sha1((tg["token"] or "").encode()).hexdigest()
    if tg["token"] and hashes.get("tg_token") != tok_h and _gh(["secret", "set", "TG_TOKEN", "-R", repo], stdin=tg["token"]).returncode == 0:
        hashes["tg_token"] = tok_h
    db.kv_set(HASH_KEY, hashes)
    status.update(last_ok=clock.now() if ok else status["last_ok"], error=None if ok else "heartbeat failed")
    return ok


def sync_once() -> bool:
    """Heartbeat (plain timestamp) + encrypted bundle of strategies, switches, accounts and phones,
    to the code repo where the 5-minute scan runs. Secrets: STATE_KEY (vault key) and TG_TOKEN."""
    repo = db.kv_get(ENGINE_KEY)
    if not gh_exe():
        return False
    if not repo:
        return _sync_private()
    from . import cloud, notify, vault
    ok = put_bytes(repo, "state/heartbeat.json", json.dumps({"ts": clock.now()}).encode(), "laptop heartbeat")
    hashes = db.kv_get(HASH_KEY, {}) or {}
    with tempfile.TemporaryDirectory() as tmp:
        cloud.export(tmp)
        tg = notify.tg_config()
        Path(tmp, "telegram.json").write_text(json.dumps({"chats": [str(x["id"]) for x in tg["chats"]], "pair_code": tg.get("pair_code", "")}), encoding="utf-8")
        from . import feed
        Path(tmp, "phone.json").write_text(json.dumps({"code": feed.phone_code()}), encoding="utf-8")
        Path(tmp, "whatsapp.json").write_text(json.dumps(db.kv_get("whatsapp", {}) or {}), encoding="utf-8")
        from . import accounts
        Path(tmp, "accounts.json").write_text(json.dumps(accounts.export_defs(), default=str), encoding="utf-8")
        files = {n: Path(tmp, n).read_bytes() for n in ("validations.json", "settings.json", "users.json", "telegram.json",
                                                          "phone.json", "dynamic.json", "whatsapp.json", "accounts.json")}
    h = hashlib.sha1(b"".join(files[n] for n in sorted(files))).hexdigest()
    if hashes.get("bundle") != h and put_bytes(repo, "state/bundle.enc", vault.seal_files(files), "sync state"):
        hashes["bundle"] = h
    key_h = hashlib.sha1(vault.local_key().encode()).hexdigest()
    if hashes.get("state_key") != key_h and _gh(["secret", "set", "STATE_KEY", "-R", repo], stdin=vault.local_key()).returncode == 0:
        hashes["state_key"] = key_h
    tok_h = hashlib.sha1((tg["token"] or "").encode()).hexdigest()
    if tg["token"] and hashes.get("tg_token") != tok_h and _gh(["secret", "set", "TG_TOKEN", "-R", repo], stdin=tg["token"]).returncode == 0:
        hashes["tg_token"] = tok_h
    db.kv_set(HASH_KEY, hashes)
    status.update(last_ok=clock.now() if ok else status["last_ok"], error=None if ok else "heartbeat failed")
    return ok


def _loop() -> None:
    while not _stop.is_set():
        try:
            sync_once()
        except Exception as e:
            status["error"] = type(e).__name__
            log.warning("cloud sync failed", exc_info=True)
        _stop.wait(INTERVAL)


# Cloud first (owner, 2026-12-11): the free cloud scan is the one source for the phones and Telegram,
# every 5 minutes, whether the PC is on or off. The PC app stays a full local terminal.
CLOUD_PRIMARY = True


def _feed_loop() -> None:
    """Phone feed: check every minute, publish only when the phone-relevant content changed."""
    from . import feed
    _stop.wait(20)
    while not _stop.is_set():
        if not CLOUD_PRIMARY:
            try:
                feed.publish_repo()
            except Exception:
                log.warning("phone feed failed", exc_info=True)
            try:
                from . import mirror
                mirror.publish_repo()
            except Exception:
                log.warning("phone screens failed", exc_info=True)
        _stop.wait(60)


def start() -> None:
    global _thread
    from .config import PREVIEW
    if PREVIEW or (_thread and _thread.is_alive()):
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="aurivex-cloudsync", daemon=True)
    _thread.start()
    threading.Thread(target=_feed_loop, name="aurivex-phone-feed", daemon=True).start()
    from . import remote
    threading.Thread(target=remote.laptop_loop, args=(_stop,), name="aurivex-phone-control", daemon=True).start()


def stop_and_release() -> None:
    """On shutdown: tell the cloud right away that the laptop is off."""
    _stop.set()
    repo = db.kv_get(ENGINE_KEY)
    if gh_exe() and not repo and db.kv_get(REPO_KEY):
        try:
            put_file(db.kv_get(REPO_KEY), "cloud/heartbeat.json", json.dumps({"ts": 0}), "laptop off")
        except Exception:
            pass
    if repo and gh_exe():
        try:
            put_bytes(repo, "state/heartbeat.json", json.dumps({"ts": 0}).encode(), "laptop off")
        except Exception:
            pass
