"""Cloud scanner: runs Aurivex's live scan on GitHub Actions (free, no card) every ~30 minutes,
so signals still reach Telegram when the laptop is off.

Division of work (no duplicate alerts):
- While the laptop app runs, it writes cloud/heartbeat.json to the private repo every 10 min.
  The cloud run sees a fresh heartbeat (< 25 min) and does nothing.
- When the laptop is off, the cloud run scans with the SAME validated strategies (exported from
  the laptop's lab to cloud/validations.json), the same agents and the same switches, seals
  signals in its own ledger (cloud/aurivex-cloud.db), and alerts via the same Telegram bot.

Limits (honest): one pass every ~30 min (GitHub's free schedule, may run late), so 5-minute
scalping and the 20-second "get ready" watcher only run on the laptop. The phone screen of the
app also needs the laptop; Telegram works either way.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

log = logging.getLogger("aurivex.cloud")
HEARTBEAT_FRESH = 25 * 60
CLOUD_TFS_SKIP = {"5m"}


# ------------------------------------------------------------------ laptop side: export
def export(out_dir: str) -> dict:
    """Write validations.json + settings.json for the cloud run (laptop side)."""
    from . import db, settings
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows = db.q("SELECT key, symbol, timeframe, strategy, objective, grade, passed, data, updated_at FROM validations WHERE passed=1")
    slim = []
    for r in rows:
        d = json.loads(r["data"])
        r["data"] = json.dumps({k: d[k] for k in ("strategy", "objective", "stats", "gate", "grade", "live_params") if k in d})
        slim.append(r)
    users = db.q("SELECT username, display, pw_hash, salt, created_at FROM users ORDER BY id")
    dyn = db.kv_get("dynamic_coins", []) or []
    files = {"validations.json": json.dumps(slim, ensure_ascii=False, sort_keys=True),
             "users.json": json.dumps(users, ensure_ascii=False, sort_keys=True),
             "dynamic.json": json.dumps(dyn, ensure_ascii=False, sort_keys=True),
             "settings.json": json.dumps(settings.get(), ensure_ascii=False, sort_keys=True)}
    for name, txt in files.items():
        (out / name).write_text(txt, encoding="utf-8")
    return {k: hashlib.sha1(v.encode()).hexdigest() for k, v in files.items()}


# ------------------------------------------------------------------ cloud side: one pass
def _fresh_heartbeat(cdir: Path) -> bool:
    try:
        hb = json.loads((cdir / "heartbeat.json").read_text(encoding="utf-8"))
        return time.time() - float(hb["ts"]) < HEARTBEAT_FRESH
    except Exception:
        return False


def _import_cloud_validations(cdir: Path) -> None:
    """validations.enc is written by the cloud validation run (validate.yml), so the strategy lab no longer
    needs the laptop. A cloud row replaces the laptop's row for the same key when it is newer (also when it
    now FAILS the gate: a strategy that stopped working stops signalling)."""
    from . import db
    p = cdir / "validations-cloud.json"
    if not p.exists():
        return
    rows = json.loads(p.read_text(encoding="utf-8"))
    with db.tx() as c:
        for r in rows:
            old = c.execute("SELECT updated_at FROM validations WHERE key=?", (r["key"],)).fetchone()
            if old and float(old[0] or 0) >= float(r["updated_at"] or 0):
                continue
            c.execute("INSERT INTO validations(key,symbol,timeframe,strategy,objective,grade,passed,data,updated_at) "
                      "VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET objective=excluded.objective, "
                      "grade=excluded.grade, passed=excluded.passed, data=excluded.data, updated_at=excluded.updated_at",
                      (r["key"], r["symbol"], r["timeframe"], r["strategy"], r["objective"], r["grade"], r["passed"],
                       r["data"], r["updated_at"]))


MIN_LAB_BARS = 2000


def validate(state_dir: str, symbols: list[str] | None = None, tfs: list[str] | None = None) -> dict:
    """Cloud strategy lab: walk-forward every strategy on every timeframe of the chosen markets (same gate as
    the laptop) and seal the results into state/validations.enc. Rows from earlier cloud runs for markets not
    re-tested this time are kept."""
    from . import db, engine, vault
    db.init()
    sp = Path(state_dir) / "validations.enc"
    keep = {}
    if sp.exists():
        try:
            keep = {r["key"]: r for r in json.loads(vault.open_files(sp.read_bytes())["validations-cloud.json"])}
        except Exception:
            keep = {}
    if os.environ.get("AURIVEX_LIGHT"):
        raise SystemExit("cloud-validate needs full history: run it without AURIVEX_LIGHT")
    t0 = time.time()
    engine.run_validation(symbols, tfs)
    rows = db.q("SELECT key, symbol, timeframe, strategy, objective, grade, passed, data, updated_at FROM validations")
    bars: dict[tuple[str, str], int] = {}
    for r in rows:
        k = (r["symbol"], r["timeframe"])
        if k not in bars:
            try:
                bars[k] = len(engine.features(*k, max_age=3600))
            except Exception:
                bars[k] = 0
    summary: dict[str, list[int]] = {}
    for r in rows:
        if bars[(r["symbol"], r["timeframe"])] < MIN_LAB_BARS:
            continue           # too little history for a fair test: keep whatever result existed before
        summary.setdefault(f"{r['symbol']} {r['timeframe']}", [0, 0])
        d = json.loads(r["data"])
        r["data"] = json.dumps({k: d[k] for k in ("strategy", "objective", "stats", "gate", "grade", "live_params") if k in d})
        keep[r["key"]] = r
        s = summary[f"{r['symbol']} {r['timeframe']}"]
        s[0] += int(r["passed"])
        s[1] += 1
    blob = json.dumps(sorted(keep.values(), key=lambda r: r["key"]), ensure_ascii=False, sort_keys=True).encode()
    sp.write_bytes(vault.seal_files({"validations-cloud.json": blob}))
    for k in sorted(summary):
        print(f"  {k:14s} passed {summary[k][0]}/{summary[k][1]}  ({bars[tuple(k.split())]} bars)")
    for k, n in sorted(bars.items()):
        if n < MIN_LAB_BARS:
            print(f"  {k[0]:7s}{k[1]:7s} skipped: only {n} bars of history")
    print(f"validated {len(rows)} strategy/market pairs in {time.time() - t0:.0f}s; kept {len(keep)} rows")
    return summary


def _import_state(cdir: Path) -> None:
    from . import db, notify, settings
    vals = json.loads((cdir / "validations.json").read_text(encoding="utf-8")) if (cdir / "validations.json").exists() else []
    with db.tx() as c:
        c.execute("DELETE FROM validations")
        for r in vals:
            c.execute("INSERT INTO validations(key,symbol,timeframe,strategy,objective,grade,passed,data,updated_at) "
                      "VALUES(?,?,?,?,?,?,?,?,?)", (r["key"], r["symbol"], r["timeframe"], r["strategy"], r["objective"],
                                                    r["grade"], r["passed"], r["data"], r["updated_at"]))
    _import_cloud_validations(cdir)
    if (cdir / "dynamic.json").exists():
        mine = db.kv_get("dynamic_coins", []) or []
        theirs = json.loads((cdir / "dynamic.json").read_text(encoding="utf-8"))
        merged = {d["symbol"]: d for d in theirs}
        merged.update({d["symbol"]: d for d in mine})
        db.kv_set("dynamic_coins", list(merged.values())[:8])
        from . import newcoins
        newcoins.load_dynamic()
    if (cdir / "whatsapp.json").exists() and not (db.kv_get("whatsapp", {}) or {}).get("phones"):
        db.kv_set("whatsapp", json.loads((cdir / "whatsapp.json").read_text(encoding="utf-8")))
    if (cdir / "users.json").exists():   # the cloud needs the people to build the phone screens (mirror)
        users = json.loads((cdir / "users.json").read_text(encoding="utf-8"))
        with db.tx() as c:
            for u in users:
                if not c.execute("SELECT id FROM users WHERE username=?", (u["username"],)).fetchone():
                    c.execute("INSERT INTO users(username, display, pw_hash, salt, created_at) VALUES(?,?,?,?,?)",
                              (u["username"], u.get("display"), u["pw_hash"], u["salt"], u.get("created_at") or 0))
                else:
                    c.execute("UPDATE users SET display=?, pw_hash=?, salt=? WHERE username=?",
                              (u.get("display"), u["pw_hash"], u["salt"], u["username"]))
    if (cdir / "accounts.json").exists():
        from . import accounts
        accounts.import_defs(json.loads((cdir / "accounts.json").read_text(encoding="utf-8")))
    if (cdir / "phone.json").exists():
        os.environ["AURIVEX_PHONE_CODE"] = json.loads((cdir / "phone.json").read_text(encoding="utf-8")).get("code", "")
    if (cdir / "settings.json").exists():
        settings.update(json.loads((cdir / "settings.json").read_text(encoding="utf-8")))
    token = os.environ.get("TG_TOKEN", "")
    chats = [c for c in os.environ.get("TG_CHATS", "").split(",") if c.strip()]
    if (cdir / "telegram.json").exists():
        chats = chats or [str(x) for x in json.loads((cdir / "telegram.json").read_text(encoding="utf-8")).get("chats", [])]
    cfg = notify.tg_config()
    tgj = json.loads((cdir / "telegram.json").read_text(encoding="utf-8")) if (cdir / "telegram.json").exists() else {}
    known = {str(x["id"]): x for x in (db.kv_get("cloud_tg_chats", []) or [])}   # phones paired in the cloud
    for c in chats:
        known.setdefault(str(c), {"id": c, "name": "cloud"})
    cfg.update(token=token or cfg.get("token", ""), chats=list(known.values()))
    pinfo = db.kv_get("phone_tg_info", {}) or {}
    if pinfo.get("pair_code"):
        cfg["pair_code"], cfg["bot"] = pinfo["pair_code"], pinfo.get("bot") or cfg.get("bot", "")
    elif tgj.get("pair_code"):
        cfg["pair_code"] = tgj["pair_code"]
    notify.tg_save(cfg)


def _acc_digest() -> str:
    try:
        from . import accounts
        return accounts.digest()
    except Exception:
        return ""


# what the side strategies remember between rounds (open trades, setups already used): losing it repeats or forgets a trade
FOLLOWED = ("sidebot", "ts_strategy", "scalper", "edge_strategies", "gold_london_paper", "orb_paper", "crypto_trend", "daily3_paper",
            "health_alerted", "news_warned", "owner_notes_sent", "learn_paused", "agent_weights")


def _kept(v):
    """Counters that move every round are not a reason to save a new copy of the database."""
    return {k: x for k, x in v.items() if k not in ("skips", "last")} if isinstance(v, dict) else v


def _digest() -> str:
    from . import db
    parts = [json.dumps(db.q("SELECT id, status, r_result FROM signals ORDER BY id")),
             json.dumps(db.q("SELECT seq, hash FROM ledger ORDER BY seq")),
             json.dumps(db.kv_get("pricewatch_state", {}), sort_keys=True),
             json.dumps(db.kv_get("remote_patch", {}), sort_keys=True), json.dumps(db.kv_get("remote_applied", [])),
             json.dumps(db.kv_get("cloud_coins_ts", 0)), json.dumps(db.kv_get("dynamic_coins", []), sort_keys=True),
             json.dumps(db.kv_get("whatsapp", {}), sort_keys=True), json.dumps(db.kv_get("wa_retry", []), sort_keys=True), *(json.dumps(_kept(db.kv_get(k, {})), sort_keys=True, default=str) for k in FOLLOWED),
             json.dumps(db.kv_get("cloud_tg_chats", []), sort_keys=True), _acc_digest(), json.dumps(db.kv_get("phone_tg_info", {}), sort_keys=True), json.dumps((db.kv_get("telegram", {}) or {}).get("offset", 0))]
    return hashlib.sha1("|".join(parts).encode()).hexdigest()


class _Faults(logging.Handler):
    """Every round's output is thrown away (the repository is public), so a part that fails each time went unnoticed. Keep where
    and what kind, never the message: it may hold private numbers. Shown by diag.py."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.seen: dict[str, int] = {}

    def emit(self, rec):
        kind = rec.exc_info[0].__name__ if rec.exc_info and rec.exc_info[0] else "-"
        k = f"{rec.name}:{rec.lineno} {kind}"
        self.seen[k] = self.seen.get(k, 0) + 1

    def store(self) -> None:
        from . import clock, db
        day, kept = time.strftime("%m-%d", time.gmtime(clock.now())), db.kv_get("round_faults", {}) or {}
        d = kept.setdefault(day, {"rounds": 0})
        d["rounds"] += 1
        for k, n in self.seen.items():
            d[k] = d.get(k, 0) + n
        db.kv_set("round_faults", dict(sorted(kept.items())[-3:]))


ROUND_LIMIT_S = 12 * 60      # a normal round takes 1 to 3 minutes


def run(cloud_dir: str) -> int:
    """One round. Whatever happens in it (an error, a connection that never answers), the workflow is told to save the
    database: orders may already have gone out, and a database without them would forget trades that are really open."""
    import threading

    def save() -> None:
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
                fh.write("changed=true\n")

    def stuck() -> None:
        save()
        os._exit(3)
    guard = threading.Timer(ROUND_LIMIT_S, stuck)
    guard.daemon = True
    guard.start()
    faults = _Faults()
    logging.getLogger("aurivex").addHandler(faults)
    try:
        return _round(cloud_dir, faults)
    except Exception:
        log.exception("round failed")
        from . import db
        if db.q1("SELECT 1 x FROM sqlite_master WHERE name='exec_log'"):
            save()
        return 1
    finally:
        logging.getLogger("aurivex").removeHandler(faults)
        guard.cancel()


def _round(cloud_dir: str, faults: _Faults) -> int:
    cdir = Path(cloud_dir)
    if _fresh_heartbeat(cdir) and not os.environ.get("AURIVEX_FORCE") and not os.environ.get("AURIVEX_CLOUD_PRIMARY"):
        print("laptop is running Aurivex (fresh heartbeat): nothing to do")
        return 0
    from . import calendar, clock, config, db, engine, pricewatch, settings
    from .data.market import get_bars
    db.init()
    _import_state(cdir)
    before = _digest()
    actions = []
    try:
        from . import remote
        remote.reapply_saved()
        remote.apply_pending()
        actions = remote.take_actions()
    except Exception:
        log.warning("phone commands failed", exc_info=True)
    _run_actions(actions)
    try:
        if notify_poll():
            pass
    except Exception:
        log.warning("telegram poll failed", exc_info=True)
    clock.sync()
    try:
        calendar.refresh()
    except Exception:
        log.warning("calendar refresh failed", exc_info=True)
    try:
        from . import accounts
        accounts.ensure_paper_twin()     # real trading locked: the same signals go to a demo copy of the account
    except Exception:
        log.warning("paper twin failed", exc_info=True)
    prefs = settings.get()
    wanted = settings.enabled_symbols(prefs) if prefs["scanner_on"] else set()
    try:   # owner 2026-12-18: "the robot must enter every signal it sends" -> no new signals the broker can't trade now
        from . import brokerscan
        offer = brokerscan.offered_open()
        if offer:
            wanted -= {k for k, v in offer.items() if not v.get("broker") or not v.get("open")}
    except Exception:
        log.warning("broker filter failed", exc_info=True)
    active = {r["symbol"] for r in db.q("SELECT DISTINCT symbol FROM signals WHERE status='ACTIVE'")}
    jobs = []
    for inst in config.INSTRUMENTS:
        if inst.symbol in wanted or inst.symbol in active:
            for tf in config.timeframes_for(inst.symbol, engine.LIVE_TFS):
                if tf not in CLOUD_TFS_SKIP or os.environ.get("AURIVEX_CLOUD_TFS") == "all":
                    jobs.append((inst.symbol, tf))
    pairs = sorted({(s, t) for s, t in jobs} | {(s, config.HIGHER_TF[t]) for s, t in jobs})
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:  # download everything in parallel first
        list(ex.map(lambda p: _safe(get_bars, *p), pairs))
    print(f"data: {len(pairs)} series in {time.time() - t0:.1f}s")
    n_pub = 0
    for sym, tf in jobs:
        try:
            n_pub += len(engine.scan_symbol(sym, tf, new=sym in wanted))
        except Exception as e:
            log.warning("scan failed %s %s: %s", sym, tf, type(e).__name__, exc_info=True)
    pricewatch.check_once()
    _owner_note()
    try:
        from . import notify, sidebot   # paper side robot (gold basket scalper), events to Telegram only
        ev = sidebot.run_once(lambda s_, t_: engine.features(s_, t_, max_age=240))
        if ev:
            notify.tg_send("🤖 السكالبر الجانبي (محاكاة): " + ev, silent=True)
    except Exception:
        log.warning("side robot failed", exc_info=True)
    try:
        from . import tslive   # TS strategy (owner's book, 2026-12-17): golden-time liquidity sweeps, markets that passed the backtest
        for ev in tslive.run_once():
            print("TS:", ev)
    except Exception:
        log.warning("TS strategy failed", exc_info=True)
    try:
        from . import orbpaper   # Nasdaq 9:30 opening-range breakout, paper only (owner's ask 2026-12-17)
        for ev in orbpaper.run_once():
            print("ORB:", ev)
    except Exception:
        log.warning("ORB paper failed", exc_info=True)
    try:
        from . import edgelive   # strategies built from scratch 2026-12-17 (research/edge_study.py), markets in data/edge_pass.json
        for ev in edgelive.run_once():
            print("EDGE:", ev)
    except Exception:
        log.warning("edge strategies failed", exc_info=True)
    try:
        from . import cryptotrend   # crypto long-only trend (research/edge3_study.py + edge3_confirm.py 2026-12-18), paper
        for ev in cryptotrend.run_once():
            print("CRYPTO-TREND:", ev)
    except Exception:
        log.warning("crypto trend failed", exc_info=True)
    try:
        from . import goldlondon   # gold London-open breakout 5m, paper only (owner's ask 2026-12-18; did not pass the backtest)
        for ev in goldlondon.run_once():
            print("GOLD-LDN:", ev)
    except Exception:
        log.warning("gold london paper failed", exc_info=True)
    try:
        from . import scalper   # scalping subsystem: setups and their status in data/scalp_setups.json
        for ev in scalper.run_once():
            print("SCALP:", ev)
    except Exception:
        log.warning("scalper failed", exc_info=True)
    try:
        from . import daily3   # morning, noon and afternoon trade on gold / Nasdaq, paper only (owner's ask 2026-12-24)
        for ev in daily3.run_once():
            print("DAILY3:", ev)
    except Exception:
        log.warning("daily3 failed", exc_info=True)
    try:
        from . import notify
        notify.wa_flush()   # WhatsApp messages refused earlier (rate limits) go out now
    except Exception:
        log.warning("whatsapp retry failed", exc_info=True)
    learned = False
    try:
        from . import learning   # once a day: the agents grade each other and re-weight themselves
        learned = learning.maybe_run(lambda s_, t_: engine.features(s_, t_, max_age=3600), engine._resolve)
    except Exception:
        log.warning("learning failed", exc_info=True)
    acc_before = _acc_digest()
    try:
        from . import accounts
        accounts.sync_all()   # testnet stops/targets that filled at the exchange, hourly re-verify
    except Exception:
        log.warning("accounts sync failed", exc_info=True)
    faults.store()
    db.conn().execute("PRAGMA wal_checkpoint(TRUNCATE)")
    changed = _digest() != before or learned
    state_dir = os.environ.get("AURIVEX_STATE_DIR")
    if state_dir:
        try:
            from . import claudelink   # owner <-> Claude messages, sealed both ways
            if claudelink.sync(state_dir):
                changed = True
        except Exception:
            log.warning("claude link failed", exc_info=True)
    if state_dir and learned:
        try:   # public, non-private summary (no symbols, balances or accounts) so the owner can see it ran
            from . import learning
            (Path(state_dir) / "learning.json").write_text(json.dumps(learning.public_summary(), ensure_ascii=False),
                                                           encoding="utf-8")
        except Exception:
            log.warning("learning summary failed", exc_info=True)
    if state_dir and os.environ.get("AURIVEX_PHONE_CODE"):
        try:
            from . import feed
            fed = feed.publish_files(state_dir, source="cloud")
            if fed:
                changed = True
            from . import mirror
            if mirror.due(state_dir, fed or _acc_digest() != acc_before or bool(actions)):
                if mirror.publish_files(state_dir):
                    changed = True
                else:
                    print("phone screens NOT built (no users in the cloud database?)")
        except Exception as e:
            print(f"phone feed failed: {type(e).__name__}")
    print(f"scanned {len(jobs)} market/timeframes, published {n_pub}, state changed: {changed}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"changed={'true' if changed else 'false'}\n")
    return 0


def notify_poll() -> int:
    """Pairing codes and commands sent to the bot while only the cloud runs."""
    from . import db, notify
    n = notify.poll_once()
    db.kv_set("cloud_tg_chats", notify.tg_config()["chats"])
    return n


def _run_actions(actions: list[dict]) -> None:
    """Phone buttons pressed while the PC is off, and the coin monitor every 6 hours (cloud side)."""
    from . import clock, db, newcoins, notify
    want_scan = any(a["action"] == "newcoins_scan" for a in actions) or clock.now() - (db.kv_get("cloud_coins_ts", 0) or 0) > 6 * 3600
    for a in actions:   # each action on its own: one failure never drops the others
        try:
            if a["action"] == "newcoins_remove" and a.get("symbol"):
                newcoins.remove(a["symbol"])
            elif a["action"] == "newcoins_add" and a.get("symbol"):
                row = next((r for r in (newcoins.last().get("rows") or []) if r["symbol"] == a["symbol"]), None)
                if row and row.get("verdict") != "risky":
                    newcoins.add(row)
            elif a["action"] == "wa_add" and a.get("phone") and a.get("apikey"):
                notify.wa_add(a["phone"], a["apikey"])
                notify.wa_welcome(a["phone"], a.get("name", ""))
            elif a["action"] == "wa_clear":
                notify.wa_clear()
            elif a["action"] == "tg_token" and a.get("token"):
                r = notify.tg_set_token(a["token"])
                if r.get("ok"):
                    db.kv_set("phone_tg_info", {"bot": r.get("bot"), "pair_code": r.get("pair_code")})
            elif a["action"] == "tg_code":
                db.kv_set("phone_tg_info", {"bot": notify.tg_config().get("bot"), "pair_code": notify.tg_new_code()})
            elif a["action"] == "alerts_test":
                notify.push("system", "🔔 تجربة تنبيه من الجوال", "وصل أمرك إلى السحابة، والتنبيهات تعمل.")
            elif a["action"] in __import__("aurivex.remote", fromlist=["ACCOUNT_ACTIONS"]).ACCOUNT_ACTIONS:
                from . import remote
                remote.apply_account_action(a)
        except Exception as e:
            print(f"action failed {a}: {type(e).__name__}")
    if want_scan:
        try:
            newcoins.scan()
            db.kv_set("cloud_coins_ts", clock.now())
        except Exception as e:
            print(f"coin monitor failed: {type(e).__name__}")


def _owner_note() -> None:
    """Claude's improvement runs leave a short Arabic note in the engine repo (owner_note.json, public: never
    anything private). The engine delivers it once to the owner's app feed, Telegram and WhatsApp."""
    try:
        from . import db, notify
        p = Path(os.environ.get("AURIVEX_STATE_DIR") or "state") / "owner_note.json"
        if not p.exists():
            return
        n = json.loads(p.read_text(encoding="utf-8"))
        sent = db.kv_get("owner_notes_sent", []) or []
        if not n.get("id") or n["id"] in sent or not n.get("text"):
            return
        notify.push("system", n.get("title") or "🤖 رسالة من Claude", str(n["text"])[:1200])
        db.kv_set("owner_notes_sent", (sent + [n["id"]])[-50:])
    except Exception:
        log.warning("owner note failed", exc_info=True)


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception as e:
        print(f"data failed {a}: {type(e).__name__}")
        return None


if __name__ == "__main__":
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else "cloud"))
