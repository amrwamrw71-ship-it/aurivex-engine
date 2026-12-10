"""Verified Ledger: an append-only, hash-chained record of every signal and its outcome.

Each entry stores sha256(prev_hash + canonical_json(payload)). Changing any past entry breaks
every hash after it, so results cannot be quietly rewritten (not even by us)."""
from __future__ import annotations

import hashlib
import json

from . import clock, db

GENESIS = "0" * 64


def _canon(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _hash(prev: str, payload: dict) -> str:
    return hashlib.sha256((prev + _canon(payload)).encode("utf-8")).hexdigest()


def append(kind: str, ref: str, payload: dict) -> str:
    with db.tx() as c:
        row = c.execute("SELECT hash FROM ledger ORDER BY seq DESC LIMIT 1").fetchone()
        prev = row["hash"] if row else GENESIS
        h = _hash(prev, payload)
        c.execute("INSERT INTO ledger(kind, ref, payload, prev_hash, hash, created_at) VALUES(?,?,?,?,?,?)",
                  (kind, ref, _canon(payload), prev, h, clock.now()))
    return h


def verify() -> dict:
    prev = GENESIS
    rows = db.q("SELECT seq, payload, prev_hash, hash FROM ledger ORDER BY seq")
    for r in rows:
        if r["prev_hash"] != prev or _hash(prev, json.loads(r["payload"])) != r["hash"]:
            return {"ok": False, "entries": len(rows), "broken_at": r["seq"]}
        prev = r["hash"]
    return {"ok": True, "entries": len(rows), "head": prev}


def recent(limit: int = 100) -> list[dict]:
    rows = db.q("SELECT seq, kind, ref, payload, prev_hash, hash, created_at FROM ledger ORDER BY seq DESC LIMIT ?", (limit,))
    for r in rows:
        r["payload"] = json.loads(r["payload"])
    return rows
