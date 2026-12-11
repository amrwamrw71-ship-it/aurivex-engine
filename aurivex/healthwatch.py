"""Problem alerts: every 5 minutes check what Aurivex depends on and tell the owner (in-app + phone feed
+ Telegram/WhatsApp, whichever still works) when something breaks — once per problem per 2 hours.

Checks: Telegram delivery, WhatsApp delivery, market data sources (Binance, Yahoo), the scanner itself
(stale cycles), the cloud scanner (last GitHub runs), and the sealed ledger's integrity."""
from __future__ import annotations

import json
import logging
import threading
import time

from . import clock, config, db, engine, ledger, notify, settings

log = logging.getLogger("aurivex.healthwatch")
KEY = "health_alerted"
REPEAT = 2 * 3600
_stop = threading.Event()
problems_now: list[dict] = []


def _cloud_runs() -> list[dict]:
    from . import cloudsync
    repo = db.kv_get(cloudsync.ENGINE_KEY)
    if not repo or not cloudsync.gh_exe():
        return []
    r = cloudsync._gh(["run", "list", "-R", repo, "-L", "4", "--json", "conclusion,createdAt,status"])
    try:
        return json.loads(r.stdout) if r.returncode == 0 else []
    except Exception:
        return []


def check() -> list[dict]:
    """Pure-ish: returns the list of current problems [{key, title, body}]."""
    from .data.providers import HEALTH
    out = []
    d = notify.DELIVERY
    now = clock.now()
    if d["tg_fail"] and (not d["tg_ok"] or d["tg_fail"] > d["tg_ok"]) and now - d["tg_fail"] < 1800:
        out.append({"key": "telegram", "title": "⚠️ تيليجرام لا يرسل",
                    "body": f"آخر محاولة فشلت ({d['tg_error'] or 'لا اتصال'}). تأكد من الإنترنت، أو أعد ربط البوت من «التشغيل والتنبيهات»."})
    if d["wa_fail"] and (not d["wa_ok"] or d["wa_fail"] > d["wa_ok"]) and now - d["wa_fail"] < 1800:
        out.append({"key": "whatsapp", "title": "⚠️ واتساب لا يرسل",
                    "body": "رسائل CallMeBot فشلت. تأكد من رقمك ومفتاحك في «التشغيل والتنبيهات»."})
    names = {"data-api.binance.vision": "Binance (الكريبتو والميم)", "query1.finance.yahoo.com": "Yahoo (الذهب والفوركس والمؤشرات)"}
    off = clock.offset()
    for host, label in names.items():
        h = HEALTH.get(host) or {}
        if h.get("err") and (not h.get("ok") or h["err"] > h["ok"]) and time.time() - h["err"] < 1200:
            out.append({"key": "src:" + host, "title": f"⚠️ مصدر البيانات متعطل: {label}",
                        "body": "Aurivex أوقف الإشارات على هذه الأسواق حتى يعود المصدر، بدل أن يخمّن. سيعود وحده."})
    _ = off
    sc = engine.state["scan"]
    if settings.get()["scanner_on"] and sc.get("last_cycle") and now - sc["last_cycle"] > 4 * config.SCAN_INTERVAL_SECONDS \
            and not engine.state["validation"]["running"]:
        out.append({"key": "scan", "title": "⚠️ الماسح متأخر",
                    "body": f"آخر مسح كان قبل {int((now - sc['last_cycle']) / 60)} دقيقة. إذا استمر، أغلق Aurivex وافتحه من جديد."})
    runs = _cloud_runs()
    done = [r for r in runs if r.get("status") == "completed"]
    if len(done) >= 3 and all(r.get("conclusion") == "failure" for r in done[:3]):
        out.append({"key": "cloud", "title": "⚠️ الماسح السحابي يفشل",
                    "body": "آخر 3 تشغيلات في GitHub فشلت. عندما يكون اللابتوب مطفأ لن تصلك إشارات حتى يُصلح."})
    v = ledger.verify()
    if not v["ok"]:
        out.append({"key": "ledger", "title": "🚨 السجل المختوم تالف",
                    "body": f"الختم مكسور عند القيد {v.get('broken_at')}. لا تعدّل قاعدة البيانات، وراجع آخر نسخة احتياطية."})
    return out


def run_once() -> list[dict]:
    global problems_now
    probs = check()
    problems_now = probs
    alerted = db.kv_get(KEY, {}) or {}
    now = clock.now()
    for p in probs:
        if now - alerted.get(p["key"], 0) > REPEAT:
            notify.push("health", p["title"], p["body"], telegram=True)
            alerted[p["key"]] = now
    for k in list(alerted):
        if not any(p["key"] == k for p in probs) and now - alerted[k] > REPEAT:
            alerted.pop(k)
    db.kv_set(KEY, alerted)
    return probs


def _loop() -> None:
    _stop.wait(120)
    while not _stop.is_set():
        try:
            run_once()
        except Exception:
            log.warning("health check failed", exc_info=True)
        _stop.wait(300)


def start() -> None:
    threading.Thread(target=_loop, name="aurivex-healthwatch", daemon=True).start()
