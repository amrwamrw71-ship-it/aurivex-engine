"""Talk to Claude from the phone while the PC is off.

The owner writes to the Telegram bot (any text that is not a command). The cloud engine stores it, seals it
for Claude with Claude's PUBLIC key (state/claude_inbox.enc: only Claude's private key, kept outside the
repo, opens it), and replies "received". Claude's scheduled run (every ~4 hours) reads the inbox, does the
work and writes its answer sealed with the ENGINE's public key (state/claude_reply.enc). The engine opens
it with its private key (kept only inside the encrypted cloud database) and sends it to the owner on
Telegram and WhatsApp. The engine repo is public, so everything on the way is encrypted.

Only the owner's chat (the first phone paired with the bot) can reach Claude."""
from __future__ import annotations

import base64
import json
import os
import time
from pathlib import Path

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

CLAUDE_PUBLIC_PEM = b"""-----BEGIN PUBLIC KEY-----
MIIBojANBgkqhkiG9w0BAQEFAAOCAY8AMIIBigKCAYEAouLviIAQO6H1AgSEE3lP
CD6v9gtzvXboHaAnMJAwOF5VMV+AlHPQNI/hZLZ6ttxG1jFOodgzAWcOreOuf7zX
tPVMbVuJXEEQnfA8xwGWBQS8VKHPpXDR1WUJxpCwEOHqpQwUPwORFzrxTUdjdi+7
16JvMByJb07Y2wbkbuwgGpo45BHlYNDBKPJ6z0ziDK/D2nPmSXT3tDs3I2tdVVJe
kU7Ojnl44egfYm19y+/NaqAelspSAe8q01Z+qEorww7QZ5oTzK8MoezYfK92Vfnu
1N9zQTM05N40vm9nkOD41e9HdNb4b3cRHkV104edDTHG8ZHZUNyd6TY1ip3MBeRG
nrRQsL50d3GJ2OA4oosDt0UhNcW2a1dakEHEEpatZq/e+fYzMM/sS19OSLUg7qSO
3GezH1xdiy6MCZNeArxIN8MXfD9B06Bxl3Bss42zvVR1Be1VlQPDZGhbnxfh1SSx
9HjggYqWfhjoU9tpkViM9/fA4Fh5dc9u4mjL6aFjqZT3AgMBAAE=
-----END PUBLIC KEY-----
"""
INBOX, REPLY, ENGINE_PUB = "claude_inbox.enc", "claude_reply.enc", "engine_public.pem"
_OAEP = padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def seal(obj, public_pem: bytes) -> bytes:
    """Hybrid encryption: a fresh Fernet key, itself encrypted with the RSA public key."""
    pub = serialization.load_pem_public_key(public_pem)
    k = Fernet.generate_key()
    return json.dumps({"k": base64.b64encode(pub.encrypt(k, _OAEP)).decode(),
                       "d": Fernet(k).encrypt(json.dumps(obj, ensure_ascii=False).encode()).decode()}).encode()


def open_sealed(blob: bytes, private_pem: bytes):
    priv = serialization.load_pem_private_key(private_pem, password=None)
    w = json.loads(blob)
    k = priv.decrypt(base64.b64decode(w["k"]), _OAEP)
    return json.loads(Fernet(k).decrypt(w["d"].encode()))


def _engine_keys() -> tuple[bytes, bytes]:
    from . import db
    kp = db.kv_get("claude_link_keys") or {}
    if not kp.get("private"):
        key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        kp = {"private": key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()).decode(),
              "public": key.public_key().public_bytes(serialization.Encoding.PEM,
                                                       serialization.PublicFormat.SubjectPublicKeyInfo).decode()}
        db.kv_set("claude_link_keys", kp)
    return kp["private"].encode(), kp["public"].encode()


def is_owner(chat_id) -> bool:
    from . import notify
    chats = notify.tg_config()["chats"]
    return bool(chats) and str(chats[0]["id"]) == str(chat_id)


def receive(chat_id, text: str) -> bool:
    """Telegram: keep the owner's free text for Claude. Returns True when it was taken."""
    from . import clock, db, notify
    if not is_owner(chat_id) or not text.strip():
        return False
    box = db.kv_get("claude_inbox", []) or []
    nid = (max((m["id"] for m in box), default=0) + 1)
    box.append({"id": nid, "ts": clock.now(), "text": text.strip()[:2000]})
    db.kv_set("claude_inbox", box[-50:])
    notify.tg_send("📨 وصلت رسالتك إلى Claude. سيرد عليك هنا خلال ساعة تقريباً "
                   "(Claude يعمل في السحابة على دورات كل ساعة).", chat_id)
    return True


MEDIA_MAX = 19 * 1024 * 1024     # Telegram bots can download files up to 20 MB


def receive_media(chat_id, media: dict, caption: str = "") -> bool:
    """Telegram: the owner sent a photo/video/file. Remember it; the next sync downloads and seals it for Claude."""
    from . import clock, db, notify
    if not is_owner(chat_id):
        return False
    if (media.get("size") or 0) > MEDIA_MAX:
        notify.tg_send("⚠️ الملف أكبر من 20 ميجا، وتيليجرام لا يسمح للبوت بتحميله. أرسل نسخة أصغر أو رابطاً.", chat_id)
        return True
    box = db.kv_get("claude_inbox", []) or []
    nid = (max((m["id"] for m in box), default=0) + 1)
    box.append({"id": nid, "ts": clock.now(), "text": caption.strip()[:2000], "media": {**media, "pending": True}})
    db.kv_set("claude_inbox", box[-50:])
    notify.tg_send("📎 وصل الملف إلى Claude. سيراه ويرد عليك خلال ساعة تقريباً.", chat_id)
    return True


def _download_media(sd: Path) -> bool:
    """Download pending media from Telegram and seal each file for Claude (state/claude_media/<id>.enc)."""
    import httpx
    from . import db, notify
    box = db.kv_get("claude_inbox", []) or []
    token = notify.tg_config().get("token")
    if not token:
        return False
    done = False
    for m in box:
        md = m.get("media") or {}
        if not md.get("pending"):
            continue
        try:
            info = notify._call("getFile", token=token, file_id=md["file_id"]) or {}
            path = (info.get("result") or {}).get("file_path")
            data = httpx.get(f"https://api.telegram.org/file/bot{token}/{path}", timeout=60).content if path else b""
            if data:
                (sd / "claude_media").mkdir(exist_ok=True)
                (sd / "claude_media" / f"{m['id']}.enc").write_bytes(
                    seal({"name": md.get("name"), "b64": base64.b64encode(data).decode()}, CLAUDE_PUBLIC_PEM))
                md.update(pending=False, file=f"claude_media/{m['id']}.enc")
                done = True
        except Exception:
            md["tries"] = md.get("tries", 0) + 1
            if md["tries"] >= 5:
                md["pending"] = False
    db.kv_set("claude_inbox", box)
    return done


def sync(state_dir: str) -> bool:
    """Cloud round: publish the sealed inbox + engine public key, deliver Claude's new replies. True if files changed."""
    from . import db, notify
    sd = Path(state_dir)
    changed = False
    _, pub = _engine_keys()
    if not (sd / ENGINE_PUB).exists() or (sd / ENGINE_PUB).read_bytes() != pub:
        (sd / ENGINE_PUB).write_bytes(pub)
        changed = True
    if _download_media(sd):
        changed = True
    box = db.kv_get("claude_inbox", []) or []
    mark = json.dumps([[m["id"], (m.get("media") or {}).get("file")] for m in box])
    if box and db.kv_get("claude_inbox_published") != mark:
        (sd / INBOX).write_bytes(seal({"messages": box, "at": time.time()}, CLAUDE_PUBLIC_PEM))
        db.kv_set("claude_inbox_published", mark)
        changed = True
    if (sd / REPLY).exists():
        try:
            priv, _ = _engine_keys()
            replies = open_sealed((sd / REPLY).read_bytes(), priv).get("replies", [])
        except Exception:
            replies = []
        done = set(db.kv_get("claude_replies_sent", []) or [])
        chats = notify.tg_config()["chats"]
        for r in replies:
            if r.get("id") in done:
                continue
            if r.get("action") == "set_tg_token" and r.get("token"):   # token reached Claude privately; sealed here
                res = notify.tg_set_token(str(r["token"]).strip())
                if res.get("ok") and str(r.get("pair_code", "")).isdigit():   # Claude pairs the owner's account itself
                    c = notify.tg_config()
                    c["pair_code"] = str(r["pair_code"])
                    notify.tg_save(c)
                notify.wa_send("🤖 Claude: " + ("تم ربط بوت تيليجرام ✅" if res.get("ok") else
                               "لم يقبل تيليجرام هذا المفتاح. انسخه كاملاً من BotFather وأرسله مرة أخرى."))
                if res.get("ok"):
                    r = {**r, "action": "send_pair_code"}
                else:
                    done.add(r["id"])
                    continue
            if r.get("action") == "whatsapp_off":   # the owner's WhatsApp bot account stopped: Telegram only
                w = notify.wa_config()
                w["enabled"] = False
                db.kv_set(notify.WA_KEY, w)
                db.kv_set(notify.WA_RETRY_KEY, [])
                done.add(r["id"])
                continue
            if r.get("action") == "owner_exec_filters":
                # the owner's written request (inbox): change HIS real accounts' entry filters. The hard caps for real
                # money (risk 1%/trade, 3 open trades, daily-loss stop) stay in accounts.py and cannot be raised here.
                from . import accounts
                allowed = {"min_grade", "min_wr", "allow_scalp", "cooldown_h", "min_reach", "min_quality", "risk_pct"}
                vals = {k: v for k, v in (r.get("values") or {}).items() if k in allowed}
                if "risk_pct" in vals:   # never above the hard cap in accounts.py
                    vals["risk_pct"] = max(0.1, min(float(vals["risk_pct"]), accounts.LIVE_MAX_RISK_PCT))
                owner = db.q1("SELECT id FROM users ORDER BY id LIMIT 1")
                for acc in db.q("SELECT id, user_id FROM broker_accounts WHERE user_id=? AND broker IN ('mt5_cloud','mt5')",
                                (owner["id"] if owner else -1,)):
                    accounts.update(acc["id"], acc["user_id"], risk=vals)
                done.add(r["id"])
                continue
            if r.get("action") == "send_pair_code":   # WhatsApp only: the code never touches the public repo
                c = notify.tg_config()
                if c.get("token"):
                    if not c.get("pair_code"):
                        notify.tg_new_code()
                        c = notify.tg_config()
                    bot = f"@{c['bot']}" if c.get("bot") else "بوت Aurivex"
                    notify.wa_send(f"🤖 Claude: لربط تيليجرام افتح {bot} واضغط Start ثم أرسل هذا الرقم: {c['pair_code']}")
                done.add(r["id"])
                continue
            if not r.get("text"):
                continue
            text = "🤖 Claude:\n" + str(r["text"])[:3500]
            if chats:
                notify.tg_send(text, chats[0]["id"])
            notify.wa_send(text[:1400])
            done.add(r["id"])
        if sorted(done)[-200:] != sorted(db.kv_get("claude_replies_sent", []) or []):
            changed = True          # save the database: tokens/pair codes/sent marks must survive the round
        db.kv_set("claude_replies_sent", sorted(done)[-200:])
    # status last, so it shows the deliveries of THIS round (replies included)
    st = health()
    st["replies_sent"] = sorted(db.kv_get("claude_replies_sent", []) or [])[-30:]
    if db.kv_get("claude_status_published") != json.dumps(st, sort_keys=True):
        (sd / "claude_status.enc").write_bytes(seal({"status": st, "at": time.time()}, CLAUDE_PUBLIC_PEM))
        db.kv_set("claude_status_published", json.dumps(st, sort_keys=True))
        changed = True
    return changed


def health() -> dict:
    """Private delivery status for Claude (sealed): is Telegram/WhatsApp set up and working? No secrets."""
    from . import notify
    c, w = notify.tg_config(), notify.wa_config()
    from . import db
    last = db.kv_get("delivery_last", {}) or {}
    last.update({k: v for k, v in notify.DELIVERY.items() if v})     # remember results across cloud rounds
    db.kv_set("delivery_last", last)
    d = last
    return {"tg_token": bool(c.get("token")), "tg_bot": c.get("bot", ""), "tg_chats": len(c.get("chats") or []),
            "tg_pair_code_set": bool(c.get("pair_code")), "wa_enabled": bool(w.get("enabled")),
            "wa_phones": len(w.get("phones") or []), "tg_ok": d.get("tg_ok"), "tg_fail": d.get("tg_fail"),
            "tg_error": d.get("tg_error"), "wa_ok": d.get("wa_ok"), "wa_fail": d.get("wa_fail"), "wa_error": d.get("wa_error")}


def claude_read(state_dir: str, private_pem_path: str) -> dict:
    """Claude's side: open the inbox."""
    return open_sealed((Path(state_dir) / INBOX).read_bytes(), Path(private_pem_path).read_bytes())


def claude_media(state_dir: str, msg_id: int, private_pem_path: str, out_dir: str) -> str:
    """Claude's side: open one sealed media file into out_dir. Returns the path."""
    d = open_sealed((Path(state_dir) / "claude_media" / f"{msg_id}.enc").read_bytes(), Path(private_pem_path).read_bytes())
    p = Path(out_dir) / f"{msg_id}-{Path(d['name'] or 'file').name}"
    p.write_bytes(base64.b64decode(d["b64"]))
    return str(p)


def claude_reply(state_dir: str, replies: list[dict]) -> None:
    """Claude's side: seal replies [{id, text}] for the engine. ids must be new, unique strings."""
    pub = (Path(state_dir) / ENGINE_PUB).read_bytes()
    (Path(state_dir) / REPLY).write_bytes(seal({"replies": replies, "at": time.time()}, pub))


if __name__ == "__main__":   # python -m aurivex.claudelink read <state_dir> <private.pem> | reply <state_dir> <json>
    import sys
    if sys.argv[1] == "status":
        print(json.dumps(open_sealed((Path(sys.argv[2]) / "claude_status.enc").read_bytes(),
                                     Path(sys.argv[3]).read_bytes()), ensure_ascii=False, indent=1))
    elif sys.argv[1] == "read":
        print(json.dumps(claude_read(sys.argv[2], sys.argv[3]), ensure_ascii=False, indent=1))
    elif sys.argv[1] == "media":   # media <state_dir> <msg_id> <private.pem> <out_dir>
        print(claude_media(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]))
    elif sys.argv[1] == "reply":
        claude_reply(sys.argv[2], json.loads(sys.argv[3]))
