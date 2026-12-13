"""Encrypted cloud state. The scan runs in the owner's public code repo (free GitHub Actions
minutes, no card), so everything private is stored there ENCRYPTED (Fernet: AES-128 + HMAC):
strategies, switches, accounts, Telegram phones and the cloud's sealed ledger database.
The key lives only on the laptop (local database) and in the repo's Actions secret STATE_KEY.
Only the laptop heartbeat timestamp is in plain text."""
from __future__ import annotations

import io
import json
import os
import tarfile

from cryptography.fernet import Fernet

from . import db

KEY = "vault_key"


def local_key() -> str:
    k = db.kv_get(KEY)
    if not k:
        k = Fernet.generate_key().decode()
        db.kv_set(KEY, k)
    return k


def _f(key: str | None = None) -> Fernet:
    return Fernet((key or os.environ.get("STATE_KEY") or local_key()).encode())


def seal_files(files: dict[str, bytes], key: str | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = 0
            tar.addfile(info, io.BytesIO(data))
    return _f(key).encrypt(buf.getvalue())


def open_files(blob: bytes, key: str | None = None) -> dict[str, bytes]:
    raw = _f(key).decrypt(blob)
    out = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        for m in tar.getmembers():
            if m.isfile() and "/" not in m.name and ".." not in m.name:
                out[m.name] = tar.extractfile(m).read()
    return out


def unpack_to(blob_path: str, out_dir: str) -> list[str]:
    """Workflow side: decrypt state/*.enc into a working folder."""
    os.makedirs(out_dir, exist_ok=True)
    names = []
    for enc in ("bundle.enc", "cloud-db.enc", "validations.enc"):
        p = os.path.join(blob_path, enc)
        if os.path.exists(p):
            for name, data in open_files(open(p, "rb").read()).items():
                with open(os.path.join(out_dir, name), "wb") as fh:
                    fh.write(data)
                names.append(name)
    return names


def pack_db(db_path: str, state_dir: str) -> None:
    """Workflow side: encrypt the cloud database back into state/cloud-db.enc."""
    import sqlite3
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        snap = os.path.join(tmp, "aurivex-cloud.db")
        src, dst = sqlite3.connect(db_path), sqlite3.connect(snap)
        src.backup(dst)
        dst.execute("DELETE FROM sessions")
        dst.commit()
        dst.execute("VACUUM")
        dst.close()
        src.close()
        data = open(snap, "rb").read()
    with open(os.path.join(state_dir, "cloud-db.enc"), "wb") as fh:
        fh.write(seal_files({"aurivex-cloud.db": data}))


if __name__ == "__main__":  # python -m aurivex.vault unpack|pack <state_dir> <work_dir>
    import sys
    cmd, state_dir, work = sys.argv[1], sys.argv[2], sys.argv[3]
    if cmd == "unpack":
        print("files:", len(unpack_to(state_dir, work)))
    elif cmd == "pack":
        pack_db(os.path.join(work, "aurivex-cloud.db"), state_dir)
        print("packed")
    _ = json  # keep import for callers
