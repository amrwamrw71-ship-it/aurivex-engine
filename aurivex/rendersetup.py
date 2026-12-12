"""One-click cloud host setup from the laptop (Render free web service, no card).

The owner pastes a Render API key into the app (Settings > Run & alerts). This module then:
1. publishes the app CODE (no data, no keys) to the public repo <owner>/aurivex-engine, which
   Render can build without extra GitHub permissions;
2. creates (or updates) the free Render web service "aurivex" from it, with the secrets it needs
   as Render environment variables: the GitHub token for the PRIVATE state repo, the Telegram
   bot token. Secrets go machine to machine; nobody types or sees them.
Keys stay in this computer's database. Never raises: returns {"ok": False, "error": ...}.
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx

from . import cloudsync, config, db, notify

log = logging.getLogger("aurivex.rendersetup")
RENDER = "https://api.render.com/v1"
KEY = "render"
ENGINE_REPO = "aurivex-engine"
SERVICE = "aurivex"


def _gh(args, stdin=None, cwd=None):
    return subprocess.run([cloudsync.gh_exe(), *args], input=stdin, capture_output=True, text=True, encoding="utf-8",
                          cwd=cwd, timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _git(args, cwd):
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd, timeout=180,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def gh_login() -> str | None:
    r = _gh(["api", "user", "--jq", ".login"])
    return r.stdout.strip() if r.returncode == 0 else None


def publish_code(login: str) -> str:
    """Update the app CODE in the engine repo (aurivex/, web/, requirements, workflow), keeping its
    encrypted state/ folder untouched."""
    repo = f"{login}/{ENGINE_REPO}"
    if _gh(["repo", "view", repo]).returncode != 0:
        r = _gh(["repo", "create", ENGINE_REPO, "--public", "--description", "Aurivex engine code (private data is encrypted)"])
        if r.returncode != 0:
            raise RuntimeError("repo create failed: " + r.stderr[:200])
    _gh(["auth", "setup-git"])
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "repo"
        # shallow: the repo history grows with a state commit every 5 minutes; only the tip is needed
        r = _git(["clone", "-q", "--depth", "1", f"https://github.com/{repo}.git", str(t)], tmp)
        if r.returncode != 0:
            t.mkdir()
            _git(["init", "-q", "-b", "main"], str(t))
            _git(["remote", "add", "origin", f"https://github.com/{repo}.git"], str(t))
        for d in ("aurivex", "web", ".github"):
            shutil.rmtree(t / d, ignore_errors=True)
        shutil.copytree(config.ROOT / "aurivex", t / "aurivex", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copytree(config.WEB_DIR, t / "web")
        shutil.copytree(config.ROOT / "deploy" / "engine-repo" / ".github", t / ".github")
        for f in ("requirements.txt", "requirements-cloud.txt"):
            shutil.copy(config.ROOT / f, t / f)
        (t / ".python-version").write_text("3.12\n")
        (t / "README.md").write_text("# Aurivex engine\nCode only. Private data lives here ENCRYPTED (state/*.enc).\n",
                                     encoding="utf-8")
        _git(["add", "-A"], str(t))
        _git(["-c", "user.name=aurivex", "-c", "user.email=aurivex@users.noreply.github.com", "commit", "-qm", "Aurivex engine update"], str(t))
        for _ in range(4):   # the laptop and the cloud also write state/ files: rebase onto them and retry
            r = _git(["push", "-q", "origin", "HEAD:main"], str(t))
            if r.returncode == 0:
                break
            _git(["pull", "-q", "--rebase", "--depth", "20", "origin", "main"], str(t))
        if r.returncode != 0:
            raise RuntimeError("git push failed: " + r.stderr[:200])
    return f"https://github.com/{repo}"


def _env(login: str) -> list[dict]:
    token = _gh(["auth", "token"]).stdout.strip()
    tg = notify.tg_config()["token"] or ""
    return [{"key": "AURIVEX_CLOUD", "value": "1"}, {"key": "AURIVEX_LIGHT", "value": "1"},
            {"key": "CLOUD_REPO", "value": db.kv_get(cloudsync.REPO_KEY) or f"{login}/aurivex-cloud"},
            {"key": "GH_TOKEN", "value": token}, {"key": "TG_TOKEN", "value": tg},
            {"key": "PYTHON_VERSION", "value": "3.12.7"}, {"key": "PYTHONIOENCODING", "value": "utf-8"},
            {"key": "PYTHONPATH", "value": "."}]


def setup(api_key: str | None = None) -> dict:
    cfg = db.kv_get(KEY, {}) or {}
    key = (api_key or cfg.get("api_key") or "").strip()
    if not key:
        return {"ok": False, "error": "مفتاح Render مفقود"}
    h = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    try:
        login = gh_login()
        if not login:
            return {"ok": False, "error": "GitHub غير مسجل على هذا الكمبيوتر"}
        owners = httpx.get(f"{RENDER}/owners", headers=h, timeout=30)
        if owners.status_code == 401:
            return {"ok": False, "error": "مفتاح Render غير صحيح. انسخه كاملاً من Account Settings ← API Keys."}
        owners.raise_for_status()
        owner_id = owners.json()[0]["owner"]["id"]
        code_url = publish_code(login)
        env = _env(login)
        found = httpx.get(f"{RENDER}/services", headers=h, params={"name": SERVICE, "ownerId": owner_id}, timeout=30).json()
        if found:
            sid = found[0]["service"]["id"]
            httpx.put(f"{RENDER}/services/{sid}/env-vars", headers=h, json=env, timeout=30).raise_for_status()
            httpx.post(f"{RENDER}/services/{sid}/deploys", headers=h, json={}, timeout=30).raise_for_status()
            url = found[0]["service"]["serviceDetails"].get("url")
        else:
            body = {"type": "web_service", "name": SERVICE, "ownerId": owner_id, "repo": code_url, "branch": "main",
                    "autoDeployTrigger": "commit", "envVars": env,
                    "serviceDetails": {"runtime": "python", "plan": "free", "region": "frankfurt", "numInstances": 1,
                                       "healthCheckPath": "/api/status",
                                       "envSpecificDetails": {"buildCommand": "pip install -r requirements.txt",
                                                              "startCommand": "python -m aurivex serve --host 0.0.0.0 --port $PORT"}}}
            r = httpx.post(f"{RENDER}/services", headers=h, json=body, timeout=60)
            if r.status_code == 402:
                return {"ok": False, "error": "Render طلب وسيلة دفع لهذا الحساب. الباقة المجانية غير متاحة له."}
            if r.status_code >= 400:
                return {"ok": False, "error": f"Render رفض الإنشاء ({r.status_code}): {r.text[:200]}"}
            svc = r.json()["service"]
            sid, url = svc["id"], svc["serviceDetails"].get("url")
        # the always-on host replaces the 30-minute GitHub schedule (otherwise alerts would come twice)
        _gh(["workflow", "disable", "scan.yml", "-R", db.kv_get(cloudsync.REPO_KEY) or f"{login}/aurivex-cloud"])
        cfg.update(api_key=key, service_id=sid, url=url, owner_id=owner_id)
        db.kv_set(KEY, cfg)
        cloudsync.sync_once()  # make sure the cloud has the latest strategies, accounts and phones
        return {"ok": True, "url": url, "service_id": sid}
    except Exception as e:
        log.warning("render setup failed", exc_info=True)
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}


def refresh_env() -> bool:
    """Telegram token changed on the laptop: give the cloud host the new value and restart it."""
    cfg = db.kv_get(KEY, {}) or {}
    if not cfg.get("service_id") or not cfg.get("api_key"):
        return False
    h = {"Authorization": f"Bearer {cfg['api_key']}", "Accept": "application/json"}
    try:
        login = gh_login()
        httpx.put(f"{RENDER}/services/{cfg['service_id']}/env-vars", headers=h, json=_env(login), timeout=30).raise_for_status()
        httpx.post(f"{RENDER}/services/{cfg['service_id']}/deploys", headers=h, json={}, timeout=30)
        return True
    except Exception:
        log.warning("render env refresh failed", exc_info=True)
        return False


def status() -> dict:
    cfg = db.kv_get(KEY, {}) or {}
    out = {"configured": bool(cfg.get("service_id")), "url": cfg.get("url")}
    if cfg.get("url"):
        try:
            st = httpx.get(cfg["url"] + "/api/status", timeout=15).json()
            out.update(live=True, standby=st.get("standby"), version=st.get("version"))
        except Exception:
            out.update(live=False)
    return out
