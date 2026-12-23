"""One MetaTrader 5 terminal per linked MT5 account, side by side on the same free Windows runner.

Any account added from the phone (another Headway account, a funded/prop-firm account, the friend's account, any
MT5 broker) is picked up on the next engine round: this module writes its login file on the runner's own disk,
copies a ready terminal for it, starts it with the Aurivex bridge EA, and restarts it if it stops. The EA keeps
every account in its own folder Common\\Files\\aurivex\\<login>\\, so the engine talks to each account separately
(aurivex/mt5file.py). Removed accounts have their terminal stopped.

    python -m aurivex.mt5fleet sync <db> <bridge_root>            start / restart / stop terminals
    python -m aurivex.mt5fleet scan <db> <bridge_root> <state>    broker symbol catalog per account (public, no account data)

Terminals: MT5 cannot find an unknown server by its name (tested 2026-12-18: the official MetaQuotes build never
connected to Headway-Real), so each broker needs its OWN installer, which carries its server list. Headway uses
C:\\MT5 (installed by the workflow); brokers in KNOWN below (installer links checked on the runner) and any broker
whose download link the person pasted when adding the account ("installer") are installed here the first time they
are needed. Nothing private is printed: accounts appear only by their public tag (mt5file.who).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

from .mt5file import STARTED, STATUS, FileBridge, who

HOME = os.environ.get("AURIVEX_MT5_HOME", "C:\\")
TEMPLATES = {"headway": os.path.join(HOME, "MT5")}   # others: <HOME>\\MT5T\\<family>
CDN = "https://download.mql5.com/cdn/web/"
# server name prefix -> the broker's own MT5 installer (each link answered on the GitHub runner, 2026-12-18)
KNOWN = {
    "exness": CDN + "exness.technologies.ltd/mt5/exness5setup.exe",
    "icmarkets": CDN + "raw.trading.ltd/mt5/icmarkets5setup.exe",
    "xm": CDN + "xm.global.limited/mt5/xmglobal5setup.exe",
    "tradeview": CDN + "tradeview.ltd/mt5/tradeview5setup.exe",
    "fundednext": CDN + "fundednext.ltd/mt5/fundednext5setup.exe",
    "metaquotes": CDN + "metaquotes.software.corp/mt5/mt5setup.exe",
}
FLEET_DIR = os.path.join(HOME, "MT5A")
STALE = 90             # status older than this = the terminal/EA is not working
GRACE = 240            # never restart a terminal younger than this (login + first sync take time)
SCAN_EVERY = 540


def family(server: str, installer: str = "") -> str:
    """Which terminal build this account needs: 'headway', a KNOWN broker, 'url-<hash>' for a pasted download link,
    or 'unknown' (no installer known: the person is asked for the link)."""
    srv = "".join(ch for ch in str(server or "").lower() if ch.isalnum())
    forced = os.environ.get("FLEET_FORCE_FAMILY", "")
    if forced in KNOWN:                                   # test runs only: install this broker's build
        return forced
    if srv.startswith("headway"):
        return "headway"
    link = str(installer or "").strip()
    if link.startswith("https://"):
        return "url-" + hashlib.sha256(link.encode()).hexdigest()[:8]
    for k in KNOWN:
        if srv.startswith(k):
            return k
    return "unknown"


def template(fam: str) -> str:
    return TEMPLATES.get(fam) or os.path.join(HOME, "MT5T", fam)


def installer_url(fam: str, a: dict) -> str | None:
    if fam in KNOWN:
        return KNOWN[fam]
    if fam.startswith("url-"):
        return str(a.get("installer") or "").strip()
    return None


def accounts(db_path: str) -> list[dict]:
    """Every MT5 account with full login data, lowest id first (the first one is the main account)."""
    os.environ["AURIVEX_DB"] = db_path
    from aurivex import accounts as acc, db
    db.init()
    acc.init()
    out = []
    for r in db.q("SELECT id, secret, status FROM broker_accounts WHERE broker IN ('mt5_cloud','mt5') "
                  "AND secret IS NOT NULL ORDER BY id"):
        s = acc._open(r["secret"])
        login = "".join(ch for ch in str(s.get("login") or "") if ch.isdigit())
        if login and s.get("password") and s.get("server"):
            out.append({"id": r["id"], "login": login, "password": str(s["password"]), "server": str(s["server"]).strip(),
                        "who": who(login), "family": family(s["server"], s.get("installer", "")),
                        "installer": str(s.get("installer") or "").strip()})
    seen, uniq = set(), []
    for a in out:              # the same login twice (re-added) = one terminal
        if a["login"] not in seen:
            seen.add(a["login"])
            uniq.append(a)
    return uniq


def ini_text(a: dict) -> str:
    return ("[Common]\n" f"Login={a['login']}\n" f"Password={a['password']}\n" f"Server={a['server']}\n"
            "KeepPrivate=1\nNewsEnable=0\nCertInstall=1\n[Experts]\nAllowLiveTrading=1\nAllowDllImport=0\nEnabled=1\nAccount=0\nProfile=0\n"
            "[StartUp]\nExpert=AurivexBridge\nSymbol=EURUSD\nPeriod=H1\n")


class Windows:
    """The few OS calls the fleet needs (replaced by a fake in tests)."""

    def processes(self) -> dict[str, int]:
        """{terminal64.exe path (lower case): pid}"""
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "Get-Process terminal64 -ErrorAction SilentlyContinue | ForEach-Object { \"$($_.Id)|$($_.Path)\" }"],
                                 capture_output=True, text=True, timeout=60).stdout
        except Exception:
            return {}
        res = {}
        for ln in out.splitlines():
            if "|" in ln:
                pid, path = ln.strip().split("|", 1)
                if pid.isdigit() and path:
                    res[os.path.normcase(path)] = int(pid)
        return res

    def kill(self, pid: int) -> None:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=60)
        time.sleep(2)

    def start(self, exe: str, ini: str) -> None:
        flags = 0x00000008 | 0x00000200      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP: outlives this step
        subprocess.Popen([exe, "/portable", f"/config:{ini}"], cwd=os.path.dirname(exe), creationflags=flags,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)

    def install(self, dest: str, url: str) -> bool:
        script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "deploy", "mt5-bridge", "install-generic.ps1")
        try:
            subprocess.run(["pwsh", "-NoProfile", "-File", script, "-Dest", dest, "-Url", url], timeout=900,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            return False
        return os.path.exists(os.path.join(dest, "MQL5", "Experts", "AurivexBridge.ex5"))

    def copy_template(self, src: str, dst: str) -> None:
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("logs", "*.log"), dirs_exist_ok=True)


def _note(root: str, a: dict, why: str) -> None:
    """Tell the connector (verify) why this account has no terminal, so the person gets a clear message."""
    folder = os.path.join(root, "aurivex", a["login"])
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "aurivex_fleet_note.txt"), "w", encoding="latin-1") as fh:
            fh.write(why)
    except OSError:
        pass


def _exe(a: dict) -> str:
    return os.path.join(FLEET_DIR, a["who"], "terminal64.exe")


def _status_age(root: str, a: dict) -> float:
    st = FileBridge(os.path.join(root, "aurivex", a["login"])).status()
    if not st or (st.get("account") or {}).get("login") != a["login"]:
        return 1e9
    return float(st.get("age", 1e9))


def sync(db_path: str, root: str, os_=None, now=time.time, temp: str | None = None) -> list[str]:
    """Bring the running terminals in line with the linked accounts. Returns one public line per account."""
    os_ = os_ or Windows()
    temp = temp or os.path.join(os.environ.get("RUNNER_TEMP") or os.environ.get("TEMP") or ".", "aurivex-mt5")
    os.makedirs(temp, exist_ok=True)
    memo_p = os.path.join(temp, "fleet.json")
    try:
        memo = json.load(open(memo_p, encoding="utf-8"))
    except Exception:
        memo = {}
    accs = accounts(db_path)
    procs = os_.processes()
    lines, keep = [], set()
    for a in accs:
        h = a["who"]
        keep.add(h)
        fam = a["family"]
        tpl = template(fam)
        if not os.path.exists(os.path.join(tpl, "MQL5", "Experts", "AurivexBridge.ex5")):
            url, tried, ok = installer_url(fam, a), memo.get("_tried_" + fam), False
            if url and (tried is None or now() - float(tried) > 3600):
                memo["_tried_" + fam] = now()
                ok = os_.install(tpl, url)
            if not ok:
                lines.append(f"account {h} ({fam}): no MT5 terminal for this broker on the runner"
                             + ("" if url else " (no installer link known)"))
                _note(root, a, "nobroker" if not url else "installfail")
                continue
        exe = _exe(a)
        if not os.path.exists(exe):
            os_.copy_template(tpl, os.path.dirname(exe))
        ini = os.path.join(temp, h + ".ini")
        text = ini_text(a)
        digest = hashlib.sha256(text.encode()).hexdigest()
        with open(ini, "w", encoding="utf-16") as fh:
            fh.write(text)
        pid = procs.get(os.path.normcase(exe))
        m = memo.get(h, {})
        age = _status_age(root, a)
        why = None
        if pid is None:
            why = "started"
        elif m.get("digest") and m["digest"] != digest:
            why = "restarted (new login data)"
        elif age > STALE and now() - float(m.get("started") or 0) > GRACE * min(8, 2 ** int(m.get("silent") or 0)):
            why = "restarted (bridge silent)"      # waits longer after each silent restart (bad login: no busy loop)
        if why:
            if pid is not None:
                os_.kill(pid)
            os_.start(exe, ini)
            silent = why.endswith("(bridge silent)")
            m = {"digest": digest, "started": now(), "silent": int(m.get("silent") or 0) + 1 if silent else 0,
                 "first": m.get("first") if silent and m.get("first") else now()}
            folder = os.path.join(root, "aurivex", a["login"])
            os.makedirs(folder, exist_ok=True)
            try:
                os.remove(os.path.join(folder, "aurivex_fleet_note.txt"))
            except OSError:
                pass
            with open(os.path.join(folder, STARTED), "w", encoding="latin-1") as fh:
                fh.write(str(int(m["first"])))      # since when this login has been tried (verify: bad login data)
        if age <= STALE and m.get("silent"):
            m = dict(m, silent=0, first=now())
        memo[h] = m
        lines.append(f"account {h} ({fam}): {why or ('ok' if age <= STALE else 'starting')}")
    for h in list(memo):           # accounts that were unlinked or deleted: stop their terminal
        if h not in keep and not h.startswith("_"):
            pid = procs.get(os.path.normcase(os.path.join(FLEET_DIR, h, "terminal64.exe")))
            if pid is not None:
                os_.kill(pid)
            memo.pop(h, None)
            lines.append(f"account {h}: stopped (no longer linked)")
    with open(memo_p, "w", encoding="utf-8") as fh:
        json.dump(memo, fh)
    return lines


def scan(db_path: str, root: str, state_dir: str, force: bool = False) -> list[str]:
    """Each logged-in account's broker catalog -> state/broker-<who>.json; the main account also -> state/broker.json."""
    from . import brokerscan
    out = []
    accs = accounts(db_path)
    for i, a in enumerate(accs):
        dest = os.path.join(state_dir, f"broker-{a['who']}.json")
        try:
            fresh = time.time() - float(json.load(open(dest, encoding="utf-8")).get("updated") or 0) < SCAN_EVERY
        except Exception:
            fresh = False
        if fresh and not force:
            continue
        b = FileBridge(os.path.join(root, "aurivex", a["login"]))
        st = b.status() or {}
        if (st.get("account") or {}).get("connected") != "1" or st.get("age", 1e9) > 30:
            continue
        items = brokerscan.catalog(b)
        if not items:
            continue
        s = brokerscan.summarize(items)
        s["who"] = a["who"]
        body = json.dumps(s, ensure_ascii=False, indent=1, sort_keys=True)
        with open(dest, "w", encoding="utf-8") as fh:
            fh.write(body)
        out.append(dest)
        if i == 0:
            p = os.path.join(state_dir, "broker.json")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(body)
            out.append(p)
            try:
                brokerscan.costs(b, s["ours"], os.path.join(state_dir, "broker-costs.json"))
            except Exception:
                print("cost sample failed")
    return out


def ready(db_path: str, root: str) -> bool:
    """True once every linked account's terminal reports a live, connected login (used at start-up)."""
    accs = accounts(db_path)
    for a in accs:
        st = FileBridge(os.path.join(root, "aurivex", a["login"])).status() or {}
        if (st.get("account") or {}).get("connected") != "1" or st.get("age", 1e9) > 30:
            return False
    return bool(accs)


def add_test_accounts() -> int:
    """Test runs only (throw-away database): add the accounts in env FLEET_TEST_ACCOUNTS (a JSON list of
    {name, market, mode, login, password, server}) as the first person's accounts, auto-trading off."""
    from aurivex import accounts as acc, db
    db.init()
    acc.init()
    uid = (db.q1("SELECT id FROM users ORDER BY id LIMIT 1") or {"id": 1})["id"]
    n = 0
    for t in json.loads(os.environ.get("FLEET_TEST_ACCOUNTS") or "[]"):
        r = acc.create(uid, str(t.get("name") or "test"), t.get("market", "forex"), "mt5_cloud", t.get("mode", "demo"), None,
                       {k: t.get(k, "") for k in ("login", "password", "server")})
        n += int(not r.get("error"))
    return n


def main_root(db_path: str, root: str) -> str:
    """Bridge folder of the main (first) account, for the public status page and older tools."""
    accs = accounts(db_path)
    return os.path.join(root, "aurivex", accs[0]["login"]) if accs else root


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "sync":
        for ln in sync(sys.argv[2], sys.argv[3]):
            print(ln, flush=True)
        sys.exit(0)
    if len(sys.argv) >= 4 and sys.argv[1] == "ready":
        sys.exit(0 if ready(sys.argv[2], sys.argv[3]) else 1)
    if len(sys.argv) >= 2 and sys.argv[1] == "addtest":
        print(f"test accounts added: {add_test_accounts()}")
        sys.exit(0)
    if len(sys.argv) >= 5 and sys.argv[1] == "scan":
        print("\n".join(os.path.basename(p) for p in scan(sys.argv[2], sys.argv[3], sys.argv[4], "--force" in sys.argv)))
        sys.exit(0)
    print(__doc__)
    sys.exit(2)
