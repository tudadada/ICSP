"""EXPERIMENTAL body-key modes. Default mode uses registry axis ids directly (no lookup).

'mnemonic' maps axis ids to short intuitive names (same table as v0.7). It was designed after
seeing small-model errors on the H10 cases and has NOT been validated on fresh cases.
"""
from typing import Dict, List, Tuple

MODES = ("ids", "mnemonic")

MNEMONIC_DEFAULTS: Dict[str, str] = {
    "temp_dev": "tmp", "o2sat": "spo2", "lactate": "lac", "creat": "cr", "bili": "bil",
    "wbc_dev": "wbc", "glucose": "glu", "paco2": "pco2", "pressure": "prs", "current": "cur",
    "voltage": "vlt", "thermo": "thm", "curve_min18": "crv", "fed_tight12": "fed",
    "cpi_yoy": "cpi", "baa_chg6": "baa", "indpro_yoy": "ind",
}


def mnemonic_maps(reg: dict) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Return (axis_id -> mnemonic, mnemonic -> axis_id); deterministic and collision-free."""
    a2m: Dict[str, str] = {}
    m2a: Dict[str, str] = {}
    used = set()
    for net in reg["nets"]:
        for ax in net["axes"]:
            aid = str(ax["id"])
            base = ax.get("alias") or MNEMONIC_DEFAULTS.get(aid)
            if not base:
                clean = "".join(ch for ch in aid.lower() if ch.isalnum())
                base = clean[:4]
            al, suffix = base, 2
            while al in used:
                al = f"{base[:3]}{suffix}"
                suffix += 1
            used.add(al)
            a2m[aid] = al
            m2a[al] = aid
    return a2m, m2a


def key_maps(reg: dict, mode: str) -> Tuple[Dict[str, str], Dict[str, str]]:
    if mode not in MODES:
        raise ValueError(f"Unsupported mode {mode!r}; expected one of {MODES}")
    if mode == "mnemonic":
        return mnemonic_maps(reg)
    ids = [a["id"] for n in reg["nets"] for a in n["axes"]]
    ident = {a: a for a in ids}
    return ident, dict(ident)


def to_axis_ids(msg: dict, reg: dict) -> dict:
    """Return a copy of msg whose body keys are registry axis ids (undo 'mnemonic' mode)."""
    mode = msg.get("mode", "ids")
    if mode == "ids":
        return msg
    _, back = key_maps(reg, mode)
    out = dict(msg)
    nets: List[dict] = []
    for n in msg.get("nets", []):
        n2 = dict(n)
        if isinstance(n.get("body"), dict):
            n2["body"] = {back.get(k, k): v for k, v in n["body"].items()}
        nets.append(n2)
    out["nets"] = nets
    out.pop("mode", None)
    return out
