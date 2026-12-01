"""OPTIONAL standalone envelope 'icsp-env/1' — use only when no A2A/MQTT-TLS transport provides
identity and integrity.

Signs the exact payload bytes that are sent (detached-style), never a re-serialized object:
    signing_input = f"{sender}\\n{seq}\\n{ts}\\n{ttl}\\n" + payload_string
sender/seq/ts/ttl are ASCII text and integers, so no JSON or number canonicalization is needed.
This replaces v0.7's canonical.py (which mis-formatted numbers like 1e-7).
"""
import hashlib
import hmac
import json
import time
from typing import Optional, Tuple

ENV_VERSION = "icsp-env/1"


def _signing_input(sender: str, seq: int, ts: int, ttl: int, payload: str) -> bytes:
    if "\n" in sender:
        raise ValueError("sender must not contain newlines")
    return f"{sender}\n{int(seq)}\n{int(ts)}\n{int(ttl)}\n".encode("utf-8") + payload.encode("utf-8")


def wrap(msg: dict, secret_key: bytes, sender: str, seq: int, ts: Optional[int] = None, ttl: int = 300) -> dict:
    payload = json.dumps(msg, ensure_ascii=False, separators=(",", ":"))
    ts = int(time.time()) if ts is None else int(ts)
    sig = hmac.new(secret_key, _signing_input(sender, seq, ts, ttl, payload), hashlib.sha256).hexdigest()
    return {"env": ENV_VERSION, "sender": sender, "seq": int(seq), "ts": ts, "ttl": int(ttl),
            "payload": payload, "sig": sig}


def unwrap(env: dict, secret_key: bytes, replay_guard=None, now_ts: Optional[int] = None) -> Tuple[dict, dict]:
    """Verify signature (and replay/TTL if a guard is given); return (payload_dict, header)."""
    if env.get("env") != ENV_VERSION:
        raise ValueError(f"Unsupported envelope {env.get('env')!r}")
    for fld, typ in (("sender", str), ("seq", int), ("ts", int), ("ttl", int), ("payload", str), ("sig", str)):
        if not isinstance(env.get(fld), typ) or isinstance(env.get(fld), bool):
            raise ValueError(f"Envelope field {fld!r} missing or wrong type")
    expected = hmac.new(secret_key, _signing_input(env["sender"], env["seq"], env["ts"], env["ttl"], env["payload"]),
                        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, env["sig"]):
        raise ValueError("Signature verification failed")
    if replay_guard is not None:
        err = replay_guard.check(env["sender"], env["seq"], env["ts"], env["ttl"], now_ts)
        if err:
            raise ValueError(err)
    msg = json.loads(env["payload"])
    if replay_guard is not None:
        replay_guard.commit(env["sender"], env["seq"])
    header = {k: env[k] for k in ("sender", "seq", "ts", "ttl")}
    header["idem"] = hashlib.sha256(f"{env['sender']}|{env['seq']}".encode()).hexdigest()[:16]
    return msg, header
