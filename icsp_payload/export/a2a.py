"""Wrap an ICSP v0.8 payload as an A2A v1.0 Part, and declare the extension in an Agent Card.

A2A v1.0 Part: exactly one of text/raw/url/data, plus optional mediaType, metadata, filename
(the v0.x 'kind' discriminator was removed in v1.0). Transport security, identity and task ids
are A2A's job; this module only shapes the content.
"""
from typing import Iterable, List, Optional

from ..encode import MEDIA_TYPE, VERSION

EXTENSION_URI = "https://tuantrong.github.io/icsp/ext/payload/v0.8"


def to_a2a_part(msg: dict) -> dict:
    return {
        "data": msg,
        "mediaType": MEDIA_TYPE,
        "metadata": {"icsp": msg.get("icsp"), "registry": msg.get("registry"), "reg_hash": msg.get("reg_hash")},
    }


def from_a2a_part(part: dict) -> dict:
    if part.get("mediaType") != MEDIA_TYPE or not isinstance(part.get("data"), dict):
        raise ValueError(f"Not an ICSP part (expected mediaType {MEDIA_TYPE!r} with object data)")
    return part["data"]


def to_a2a_message(msg: dict, message_id: str, role: str = "ROLE_AGENT", text: Optional[str] = None) -> dict:
    """Minimal A2A Message carrying the ICSP part (+ optional human-readable text part).

    'messageId', 'role' ("ROLE_USER" is confirmed in v1.0 examples; "ROLE_AGENT" by the same enum
    convention) and 'parts' follow the v1.0 spec. The per-message 'extensions' list follows earlier
    A2A versions; verify against spec/a2a.proto before production use (the A2A-Extensions HTTP header
    is the confirmed v1.0 mechanism for activating extensions on a request).
    """
    parts: List[dict] = []
    if text:
        parts.append({"text": text})
    parts.append(to_a2a_part(msg))
    return {"messageId": message_id, "role": role, "parts": parts, "extensions": [EXTENSION_URI]}


def agent_card_extension(registries: Iterable[dict], policies: Iterable[dict] = (), required: bool = False) -> dict:
    """AgentExtension entry (uri, description, required, params) advertising dictionaries and policies."""
    return {
        "uri": EXTENSION_URI,
        "description": f"Emits ICSP v{VERSION} state payloads ({MEDIA_TYPE}) as data parts.",
        "required": bool(required),
        "params": {
            "mediaType": MEDIA_TYPE,
            "registries": [{"id": r["registry"], "hash": r["_hash"]} for r in registries],
            "policies": [{"id": p["policy"], "hash": p["_hash"]} for p in policies],
        },
    }
