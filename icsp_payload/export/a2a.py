"""Wrap an ICSP v0.8 payload as an A2A v1.0 Part, Message, TaskState, and AgentCard extension.

Verified against spec/a2a.proto (A2A v1.0) and a2a-sdk 1.0.x (a2a.types).
"""
from typing import Iterable, List, Mapping, Optional

from ..encode import MEDIA_TYPE, VERSION

EXTENSION_URI = "https://tuantrong.github.io/icsp/ext/payload/v0.8"
A2A_EXTENSIONS_HEADER = "A2A-Extensions"

ROUTE_TO_TASK_STATE = {
    "PASS": "TASK_STATE_COMPLETED",
    "AUTO_ACTION": "TASK_STATE_COMPLETED",
    "LLM_DEEP_INSPECT": "TASK_STATE_WORKING",
    "PROPOSE_ACTION": "TASK_STATE_INPUT_REQUIRED",
    "ESCALATE_MISSING": "TASK_STATE_INPUT_REQUIRED",
    "REJECT_INVALID": "TASK_STATE_REJECTED",
}

try:
    import a2a.types as _a2a_types  # type: ignore
    from google.protobuf.json_format import MessageToDict as _pb_to_dict  # type: ignore
    from google.protobuf.json_format import ParseDict as _pb_parse  # type: ignore
except ImportError:  # pragma: no cover
    _a2a_types = None
    _pb_to_dict = None
    _pb_parse = None


def _validate_pb(obj: dict, msg_cls_name: str) -> dict:
    if _a2a_types is not None and _pb_parse is not None and _pb_to_dict is not None:
        cls = getattr(_a2a_types, msg_cls_name)
        parsed = _pb_parse(obj, cls())
        return _pb_to_dict(parsed)
    return obj


def to_a2a_part(msg: dict) -> dict:
    meta = {"icsp": msg.get("icsp")}
    if "registry" in msg:
        meta["registry"] = msg["registry"]
    if "reg_hash" in msg:
        meta["reg_hash"] = msg["reg_hash"]
    if "ctx" in msg:
        meta["ctx"] = msg["ctx"]
    part = {"data": msg, "mediaType": MEDIA_TYPE, "metadata": meta}
    _validate_pb(part, "Part")
    return part


def from_a2a_part(part: dict) -> dict:
    _validate_pb(part, "Part")
    if part.get("mediaType") != MEDIA_TYPE or not isinstance(part.get("data"), dict):
        raise ValueError(f"Not an ICSP part (expected mediaType {MEDIA_TYPE!r} with object data)")
    return part["data"]


def to_a2a_message(msg: dict, message_id: str, role: str = "ROLE_AGENT", text: Optional[str] = None) -> dict:
    """Build an A2A v1.0 Message carrying the ICSP Part (+ optional human-readable text part)."""
    parts: List[dict] = []
    if text:
        parts.append({"text": text})
    parts.append(to_a2a_part(msg))
    out = {"messageId": message_id, "role": role, "parts": parts, "extensions": [EXTENSION_URI]}
    _validate_pb(out, "Message")
    return out


def agent_card_extension(
    registries: Iterable[dict],
    policies: Iterable[dict] = (),
    required: bool = False,
    contexts: Iterable[dict] = (),
) -> dict:
    """AgentExtension entry (uri, description, required, params) advertising dictionaries, policies, and contexts."""
    params: dict = {
        "mediaType": MEDIA_TYPE,
        "registries": [{"id": r["registry"], "hash": r["_hash"]} for r in registries],
        "policies": [{"id": p["policy"], "hash": p["_hash"]} for p in policies],
    }
    ctx_list = list(contexts)
    if ctx_list:
        params["contexts"] = ctx_list
    ext = {
        "uri": EXTENSION_URI,
        "description": f"Emits ICSP v{VERSION} state payloads ({MEDIA_TYPE}) as data parts.",
        "required": bool(required),
        "params": params,
    }
    _validate_pb(ext, "AgentExtension")
    return ext


def to_a2a_context_message(ctx: dict, message_id: str, role: str = "ROLE_AGENT") -> dict:
    """Publish an ICSP v0.9 provenance context once at the start of an A2A session."""
    out = {
        "messageId": message_id,
        "role": role,
        "parts": [{"data": ctx, "mediaType": MEDIA_TYPE, "metadata": {"icsp": ctx.get("icsp"), "ctx": ctx.get("ctx")}}],
        "extensions": [EXTENSION_URI],
    }
    _validate_pb(out, "Message")
    return out


def build_agent_card(
    name: str,
    description: str,
    url: str,
    registries: Iterable[dict],
    policies: Iterable[dict] = (),
    version: str = "0.8.0",
    required: bool = False,
    contexts: Iterable[dict] = (),
) -> dict:
    """Build a minimal A2A v1.0 AgentCard declaring the ICSP extension under capabilities.extensions."""
    card = {
        "name": name,
        "description": description,
        "version": version,
        "supportedInterfaces": [{"url": url, "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}],
        "defaultInputModes": ["text/plain", MEDIA_TYPE],
        "defaultOutputModes": ["text/plain", MEDIA_TYPE],
        "capabilities": {"extensions": [agent_card_extension(registries, policies, required=required, contexts=contexts)]},
        "skills": [{"id": "icsp-state-triage", "name": "ICSP State Triage", "description": description, "tags": ["icsp"]}],
    }
    _validate_pb(card, "AgentCard")
    return card


def extension_requested(headers: Mapping[str, str]) -> bool:
    """Return True if request headers activate the ICSP extension via A2A-Extensions."""
    for k, v in headers.items():
        if k.lower() == A2A_EXTENSIONS_HEADER.lower():
            uris = [item.strip() for item in str(v).split(",")]
            return EXTENSION_URI in uris
    return False


def build_response_message(
    msg: dict,
    message_id: str,
    headers: Mapping[str, str],
    summary_text: str,
    role: str = "ROLE_AGENT",
) -> dict:
    """Return an ICSP DataPart message when A2A-Extensions activates ICSP, else plain text."""
    if extension_requested(headers):
        return to_a2a_message(msg, message_id=message_id, role=role, text=summary_text)
    out = {"messageId": message_id, "role": role, "parts": [{"text": summary_text}]}
    _validate_pb(out, "Message")
    return out


def route_to_task_state(route: str) -> str:
    """Map an ICSP Tier-1 route string to its canonical A2A v1.0 TaskState enum name."""
    if route not in ROUTE_TO_TASK_STATE:
        raise ValueError(f"Unknown ICSP route: {route!r}")
    return ROUTE_TO_TASK_STATE[route]
