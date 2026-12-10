"""SQLite storage (zero-cost, single file). Swap for PostgreSQL later via the same functions."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, display TEXT,
  pw_hash TEXT NOT NULL, salt TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS validations (
  key TEXT PRIMARY KEY, symbol TEXT, timeframe TEXT, strategy TEXT, objective TEXT,
  grade TEXT, passed INTEGER, data TEXT, updated_at REAL);
CREATE TABLE IF NOT EXISTS signals (
  id TEXT PRIMARY KEY, symbol TEXT, timeframe TEXT, strategy TEXT, direction INTEGER,
  entry REAL, stop REAL, target REAL, rr REAL, score REAL, grade TEXT,
  bar_time TEXT, published_at REAL, expires_bars INTEGER,
  status TEXT, closed_at REAL, exit_price REAL, r_result REAL, outcome TEXT,
  data TEXT, ledger_hash TEXT);
CREATE INDEX IF NOT EXISTS ix_signals_status ON signals(status);
CREATE TABLE IF NOT EXISTS no_trade (
  id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, timeframe TEXT, strategy TEXT,
  bar_time TEXT, direction INTEGER, score REAL, data TEXT, created_at REAL,
  UNIQUE(symbol, timeframe, strategy, bar_time));
CREATE TABLE IF NOT EXISTS ledger (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, ref TEXT, payload TEXT,
  prev_hash TEXT, hash TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS paper_accounts (
  user_id INTEGER PRIMARY KEY, balance REAL, start_balance REAL, risk_pct REAL,
  prop TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS paper_trades (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, signal_id TEXT, symbol TEXT,
  timeframe TEXT, direction INTEGER, entry REAL, stop REAL, target REAL, units REAL,
  risk_amount REAL, status TEXT, opened_at REAL, bar_time TEXT, closed_at REAL,
  exit_price REAL, pnl REAL, r REAL);
CREATE TABLE IF NOT EXISTS journal (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, symbol TEXT, direction INTEGER,
  entry REAL, stop REAL, target REAL, exit REAL, lots REAL, risk_pct REAL,
  opened_at TEXT, closed_at TEXT, pnl REAL, signal_id TEXT, notes TEXT,
  mistakes TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY, ts REAL, currency TEXT, impact TEXT, title TEXT,
  forecast TEXT, previous TEXT, updated_at REAL);
CREATE INDEX IF NOT EXISTS ix_events_ts ON events(ts);
"""

_local = threading.local()
_write_lock = threading.RLock()


def path() -> Path:
    return config.DB_PATH


def conn() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None or getattr(_local, "path", None) != str(path()):
        c = sqlite3.connect(str(path()), timeout=30, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        _local.conn, _local.path = c, str(path())
    return c


def init() -> None:
    with tx() as c:
        c.executescript(SCHEMA)


@contextmanager
def tx():
    with _write_lock:
        c = conn()
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise


def q(sql: str, args: tuple = ()) -> list[dict]:
    return [dict(r) for r in conn().execute(sql, args).fetchall()]


def q1(sql: str, args: tuple = ()) -> dict | None:
    r = conn().execute(sql, args).fetchone()
    return dict(r) if r else None


def kv_get(k: str, default=None):
    r = q1("SELECT v FROM kv WHERE k=?", (k,))
    return json.loads(r["v"]) if r else default


def kv_set(k: str, v) -> None:
    with tx() as c:
        c.execute("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, json.dumps(v)))
