"""ICSP v0.9 session provenance context: declare provenance once per session, ship compact 'ctx'."""
import hashlib
import json
from typing import Dict, Mapping, Optional, Union

from .core import is_finite
from .encode import VERSION as V08
from .registry import VALID_P_BASIS

VERSION_V09 = "0.9"


def _canonical_ctx_bytes(obj: dict) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def build_context(
    reg: dict,
    model: Optional[dict] = None,
    policy: Optional[dict] = None,
) -> dict:
    """Create a deterministic provenance context object identified by 16-hex 'ctx' digest.

    Applies the exact same provenance safety rules as v0.8 encode():
      - missing/non-finite base_rate with 'calibrated'/'reweighted' downgrades to 'raw'
      - unversioned model names get '@unversioned'
    """
    body: dict = {
        "registry": reg["registry"],
        "reg_hash": reg["_hash"],
    }
    if model:
        basis = model.get("p_basis", "raw")
        if basis not in VALID_P_BASIS:
            raise ValueError(f"p_basis must be one of {VALID_P_BASIS}, got {basis!r}")
        base_rate = model.get("base_rate")
        if basis in ("calibrated", "reweighted") and not is_finite(base_rate):
            basis = "raw"
        name = str(model.get("name", "unknown"))
        if "@" not in name:
            name = f"{name}@unversioned"
        body["model"] = name
        body["p_basis"] = basis
        if basis != "raw":
            body["base_rate"] = float(base_rate)
        if policy is not None and basis in policy.get("p_basis_accepted", []):
            body["policy"] = policy["policy"]
            body["policy_hash"] = policy["_hash"]
    elif policy is not None:
        body["policy"] = policy["policy"]
        body["policy_hash"] = policy["_hash"]

    ctx_id = hashlib.sha256(_canonical_ctx_bytes(body)).hexdigest()[:16]
    return {"type": "icsp_context", "icsp": VERSION_V09, "ctx": ctx_id, **body}


def build_context_init(ctx: dict) -> dict:
    """Return a standalone icsp_context handshake packet."""
    return dict(ctx)


def compact_payload(msg_v08: dict, ctx: dict) -> dict:
    """Strip session-constant provenance from a v0.8 payload, replacing it with v0.9 'ctx'."""
    if msg_v08.get("icsp") != V08:
        raise ValueError(f"compact_payload expects v0.8 payload, got {msg_v08.get('icsp')!r}")
    if msg_v08.get("registry") != ctx.get("registry") or msg_v08.get("reg_hash") != ctx.get("reg_hash"):
        raise ValueError("Payload registry/reg_hash does not match provenance context")

    dec = dict(msg_v08["decision"])
    if "p_event" in dec:
        for fld in ("p_basis", "base_rate", "model", "policy", "policy_hash"):
            if fld in dec and dec.get(fld) != ctx.get(fld):
                raise ValueError(f"Payload decision.{fld}={dec.get(fld)!r} does not match ctx {ctx.get(fld)!r}")
            dec.pop(fld, None)

    out: dict = {
        "icsp": VERSION_V09,
        "ctx": ctx["ctx"],
        "as_of": msg_v08["as_of"],
        "decision": dec,
        "nets": msg_v08["nets"],
    }
    for opt in ("mode", "explicit_missing", "levels", "label"):
        if opt in msg_v08:
            out[opt] = msg_v08[opt]
    return out


def expand_payload(
    msg: dict,
    ctx_store: Union[dict, Mapping[str, dict]],
) -> dict:
    """Expand a v0.9 compact payload back into an exact v0.8 payload using ctx_store.

    Full v0.8 payloads pass through unchanged. Unknown or mismatched ctx raises ValueError.
    """
    ver = msg.get("icsp")
    if ver == V08:
        return msg
    if ver != VERSION_V09:
        raise ValueError(f"Unsupported ICSP version: {ver!r}")

    ctx_id = msg.get("ctx")
    if not isinstance(ctx_id, str):
        raise ValueError("Missing 'ctx' in v0.9 payload")

    if "type" in ctx_store and ctx_store.get("type") == "icsp_context":
        ctx = ctx_store if ctx_store.get("ctx") == ctx_id else None
    else:
        ctx = ctx_store.get(ctx_id)  # type: ignore[union-attr]

    if not ctx or ctx.get("ctx") != ctx_id:
        raise ValueError(f"Unknown or unannounced provenance ctx: {ctx_id!r}")

    dec = dict(msg["decision"])
    if "p_event" in dec:
        if "p_basis" in ctx:
            dec["p_basis"] = ctx["p_basis"]
        if "base_rate" in ctx:
            dec["base_rate"] = ctx["base_rate"]
        if "model" in ctx:
            dec["model"] = ctx["model"]
        if "action_band" in dec and "policy" in ctx and "policy_hash" in ctx:
            dec["policy"] = ctx["policy"]
            dec["policy_hash"] = ctx["policy_hash"]

    out: dict = {
        "icsp": V08,
        "registry": ctx["registry"],
        "reg_hash": ctx["reg_hash"],
        "as_of": msg["as_of"],
        "decision": dec,
        "nets": msg["nets"],
    }
    for opt in ("mode", "explicit_missing", "levels", "label"):
        if opt in msg:
            out[opt] = msg[opt]
    return out
