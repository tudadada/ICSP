"""Registry (meaning) and policy (action rules) loading, hashing and validation for ICSP v0.8.

Hashes are computed on file bytes (BOM stripped, CRLF -> LF), never on re-serialized JSON,
so any language reading the same file gets the same digest. No number canonicalization.
"""
import hashlib
import json
import math
import os
from typing import List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REGISTRY_DIR = os.path.join(ROOT, "registry")
POLICY_DIR = os.path.join(ROOT, "policies")
HASH_HEX = 16
VALID_DIRECTIONS = ("high", "low", "abs")
VALID_P_BASIS = ("calibrated", "reweighted", "raw")


def normalized_bytes(raw: bytes) -> bytes:
    """Strip UTF-8 BOM and normalize line endings so git/Windows checkouts hash identically."""
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.replace(b"\r\n", b"\n")


def file_hash(raw: bytes, hex_len: int = HASH_HEX) -> str:
    return hashlib.sha256(normalized_bytes(raw)).hexdigest()[:hex_len]


def _load(path: str) -> dict:
    with open(path, "rb") as f:
        raw = f.read()
    obj = json.loads(normalized_bytes(raw).decode("utf-8"))
    obj["_hash"] = file_hash(raw)
    return obj


def _resolve(directory: str, name: str) -> str:
    if name.endswith(".json") and os.path.exists(name):
        return name
    path = os.path.join(directory, name if name.endswith(".json") else f"{name}.json")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Not found: {name!r} in {directory}")
    return path


def load_registry(name: str, directory: Optional[str] = None) -> dict:
    """Load e.g. 'usgs_estuary@4'. Adds '_hash' (reg_hash) to the returned dict."""
    return _load(_resolve(directory or REGISTRY_DIR, name))


def load_policy(name: str, directory: Optional[str] = None) -> dict:
    """Load e.g. 'usgs_estuary_actions@1'. Adds '_hash' (policy_hash)."""
    return _load(_resolve(directory or POLICY_DIR, name))


def registry_from_dict(reg: dict) -> dict:
    """For in-memory registries (tests, migration): hash a deterministic dump. Prefer files."""
    reg = {k: v for k, v in reg.items() if k != "_hash"}
    raw = json.dumps(reg, ensure_ascii=False, indent=1).encode("utf-8")
    out = dict(reg)
    out["_hash"] = file_hash(raw)
    return out


def _finite(x) -> bool:
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def validate_registry(reg: dict) -> List[str]:
    errors: List[str] = []
    if not isinstance(reg, dict) or not reg.get("registry"):
        return ["Missing 'registry' identifier"]
    nets = reg.get("nets")
    if not isinstance(nets, list) or not nets:
        return ["Registry must contain at least one net"]
    fw = reg.get("flips_window", {"n": 12})
    if not isinstance(fw.get("n"), int) or fw["n"] < 1:
        errors.append("flips_window.n must be a positive integer")
    seen_nets, seen_axes = set(), set()
    for n in nets:
        nid = n.get("id")
        if not nid or nid in seen_nets:
            errors.append(f"Empty or duplicate net id: {nid!r}")
        seen_nets.add(nid)
        axes = n.get("axes", [])
        if not 1 <= len(axes) <= 6:
            errors.append(f"Net {nid!r} has {len(axes)} axes (must be 1..6)")
        for ax in axes:
            aid = ax.get("id")
            if not aid or aid in seen_axes:
                errors.append(f"Empty or duplicate axis id: {aid!r}")
            seen_axes.add(aid)
            if ax.get("direction") not in VALID_DIRECTIONS:
                errors.append(f"Axis {aid!r}: invalid direction {ax.get('direction')!r}")
            for fld in ("scale_low", "scale_high", "steepness"):
                if not _finite(ax.get(fld)) or float(ax[fld]) <= 0:
                    errors.append(f"Axis {aid!r}: {fld} must be > 0")
            if not _finite(ax.get("center")):
                errors.append(f"Axis {aid!r}: invalid center")
    if "actions" in reg:
        errors.append("v0.8 registries must not contain 'actions' (move them to a policy file)")
    return errors


def validate_policy(pol: dict, reg: Optional[dict] = None) -> List[str]:
    errors: List[str] = []
    if not pol.get("policy"):
        return ["Missing 'policy' identifier"]
    if reg is not None:
        base = reg["registry"].split("@")[0]
        if pol.get("applies_to") != base:
            errors.append(f"Policy applies_to={pol.get('applies_to')!r} != registry {base!r}")
    acc = pol.get("p_basis_accepted", [])
    if not acc or any(b not in VALID_P_BASIS for b in acc):
        errors.append(f"p_basis_accepted must be a non-empty subset of {VALID_P_BASIS}")
    if not isinstance(pol.get("auto_action_allowed", False), bool):
        errors.append("auto_action_allowed must be boolean")
    bands = pol.get("bands")
    if not isinstance(bands, list) or not bands:
        return errors + ["Policy must define 'bands'"]
    prev_hi = float("-inf")
    for i, b in enumerate(bands):
        if "level" not in b:
            errors.append(f"bands[{i}] missing 'level'")
        lo, hi = b.get("p_min", float("-inf")), b.get("p_max", float("inf"))
        if lo >= hi:
            errors.append(f"bands[{i}] empty interval [{lo}, {hi})")
        if lo < prev_hi or (i > 0 and lo != prev_hi):
            errors.append(f"bands[{i}] overlaps or leaves a gap ({lo} vs {prev_hi})")
        prev_hi = hi
    return errors


def resolve_band(pol: dict, p_event: Optional[float]) -> Optional[int]:
    if p_event is None or not _finite(p_event):
        return None
    p = float(p_event)
    for b in pol["bands"]:
        if b.get("p_min", float("-inf")) <= p < b.get("p_max", float("inf")):
            return int(b["level"])
    return int(pol["bands"][-1]["level"])


def band_boundaries(pol: Optional[dict]) -> List[float]:
    if not pol:
        return []
    out = set()
    for b in pol["bands"]:
        for k in ("p_min", "p_max"):
            if k in b:
                out.add(float(b[k]))
    return sorted(out)
