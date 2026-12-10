"""Private accounts (owner + friend). PBKDF2 password hashes, random session tokens."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time

from . import db

ITER = 240_000
SESSION_DAYS = 14
_attempts: dict[str, list[float]] = {}


def _hash(pw: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), ITER).hex()


def create_user(username: str, password: str, display: str | None = None) -> int:
    if len(password) < 8:
        raise ValueError("كلمة المرور يجب أن تكون 8 أحرف على الأقل")
    salt = secrets.token_hex(16)
    with db.tx() as c:
        cur = c.execute("INSERT INTO users(username, display, pw_hash, salt, created_at) VALUES(?,?,?,?,?)",
                        (username.strip().lower(), display or username, _hash(password, salt), salt, time.time()))
    return cur.lastrowid


def set_password(username: str, password: str) -> None:
    salt = secrets.token_hex(16)
    with db.tx() as c:
        c.execute("UPDATE users SET pw_hash=?, salt=? WHERE username=?", (_hash(password, salt), salt, username.lower()))


def login(username: str, password: str, ip: str = "") -> str | None:
    now = time.time()
    hist = [t for t in _attempts.get(ip, []) if now - t < 900]
    if len(hist) >= 10:
        return None  # rate limited: 10 failures / 15 min
    u = db.q1("SELECT * FROM users WHERE username=?", (username.strip().lower(),))
    if not u or not hmac.compare_digest(u["pw_hash"], _hash(password, u["salt"])):
        _attempts[ip] = hist + [now]
        return None
    token = secrets.token_urlsafe(32)
    with db.tx() as c:
        c.execute("INSERT INTO sessions(token, user_id, expires_at) VALUES(?,?,?)", (token, u["id"], now + SESSION_DAYS * 86400))
    return token


def user_for(token: str | None) -> dict | None:
    if not token:
        return None
    r = db.q1("SELECT u.id, u.username, u.display FROM sessions s JOIN users u ON u.id=s.user_id "
              "WHERE s.token=? AND s.expires_at>?", (token, time.time()))
    return r


def logout(token: str) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM sessions WHERE token=?", (token,))


def has_users() -> bool:
    return db.q1("SELECT id FROM users LIMIT 1") is not None


def session_for_user(user_id: int) -> str:
    """Open a session without a password. Used ONLY by desktop mode, after the launcher proved it
    runs on this computer (it read the per-start secret from the local data folder)."""
    token = secrets.token_urlsafe(32)
    with db.tx() as c:
        c.execute("INSERT INTO sessions(token, user_id, expires_at) VALUES(?,?,?)",
                  (token, user_id, time.time() + SESSION_DAYS * 86400))
    return token


def ensure_local_owner(display: str | None = None) -> int:
    """Desktop mode on a fresh computer: create the owner account with a random password nobody
    needs (login happens through the desktop launcher). The owner can set a password later."""
    u = db.q1("SELECT id FROM users ORDER BY id LIMIT 1")
    if u:
        return u["id"]
    return create_user("owner", secrets.token_urlsafe(24), display or "أنا")
