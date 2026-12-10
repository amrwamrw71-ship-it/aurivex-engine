"""Phone access from anywhere: a free Cloudflare quick tunnel (no account, no card).

When switched on, Aurivex starts `tools/cloudflared.exe tunnel --url http://127.0.0.1:<port>`.
Cloudflare gives a random https://....trycloudflare.com address that reaches this computer.
The address changes each time Aurivex starts, so it is shown in the app and sent to the paired
Telegram phones automatically. Logging in through it always needs the account password: the
passwordless desktop login only works for a window opened on this computer.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import threading

from . import config, db

log = logging.getLogger("aurivex.tunnel")
_WIN = config.ROOT / "tools" / "cloudflared.exe"
EXE = _WIN if os.name == "nt" else config.ROOT / "tools" / "cloudflared"


def _exe() -> str | None:
    if EXE.exists():
        return str(EXE)
    return shutil.which("cloudflared")  # Linux server: installed system-wide
KEY = "tunnel_enabled"
state = {"url": None, "running": False, "error": None}
_proc: subprocess.Popen | None = None


def available() -> bool:
    return _exe() is not None


def enabled() -> bool:
    return bool(db.kv_get(KEY, False))


def _reader(proc: subprocess.Popen) -> None:
    from . import notify
    pat = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
    for raw in iter(proc.stderr.readline, b""):
        line = raw.decode("utf-8", "replace")
        m = pat.search(line)
        if m and state["url"] != m.group(0):
            state["url"] = m.group(0)
            log.info("tunnel ready: %s", state["url"])
            notify.push("system", "📱 رابط Aurivex للجوال",
                        f"افتح هذا الرابط على جوالك وسجّل الدخول:\n{state['url']}\n(الرابط يتغير كل مرة يُفتح فيها Aurivex، وسأرسله لك هنا.)")
    state.update(running=False)


def start(port: int = 8800) -> None:
    global _proc
    if _proc and _proc.poll() is None:
        return
    if not available() or not enabled():
        return
    try:
        _proc = subprocess.Popen([_exe(), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        state.update(running=True, url=None, error=None)
        threading.Thread(target=_reader, args=(_proc,), daemon=True, name="aurivex-tunnel").start()
    except Exception as e:
        state.update(running=False, error=type(e).__name__)
        log.warning("tunnel failed to start: %s", e)


def stop() -> None:
    global _proc
    if _proc and _proc.poll() is None:
        _proc.terminate()
    _proc = None
    state.update(running=False, url=None)
