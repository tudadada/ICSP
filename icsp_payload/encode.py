"""ICSP v0.8 payload encoder."""
from typing import Dict, List, Optional

from .core import TRIGRAM_NAMES, encode_net, hexagram_index, is_finite
from .modes import key_maps
from .registry import VALID_P_BASIS, resolve_band

VERSION = "0.8"
MEDIA_TYPE = "application/vnd.icsp.payload+json"
LABEL_NOTE = "reference label only; do not use for decision-making"
MAX_TOP_DRIVERS = 3


def _worst_net(nd: Dict[str, int], n_obs: Dict[str, int]) -> Optional[str]:
    cands = [nid for nid in n_obs if n_obs[nid] > 0 and nd[nid] > 0]
    return max(cands, key=lambda nid: (nd[nid] / n_obs[nid], nd[nid])) if cands else None


def danger_leader(nd: Dict[str, int]) -> str:
    top = max(nd.values())
    leaders = [nid for nid, c in nd.items() if c == top]
    return leaders[0] if len(leaders) == 1 else "tie"


def top_drivers(nets_body: List[dict], axes_order: List[str]) -> List[str]:
    """Danger axes ranked by displayed mu (desc), ties by registry order. Uses body rows only."""
    pos = {a: i for i, a in enumerate(axes_order)}
    rows = []
    for body in nets_body:
        for aid, row in body.items():
            if row is not None and row[3] == 1:
                rows.append((-row[2], pos[aid], aid))
    rows.sort()
    return [aid for _, _, aid in rows[:MAX_TOP_DRIVERS]]


def _decision_from_model(model: Optional[dict], policy: Optional[dict]) -> dict:
    """Build the probability part of the decision with mandatory provenance.

    Missing provenance is never silently upgraded: no p_basis -> 'raw';
    'calibrated'/'reweighted' without base_rate -> 'raw'; model name without '@version' -> '@unversioned'.
    """
    dec: dict = {}
    if not model:
        return dec
    p = model.get("p_event", model.get("p_event_12m"))
    if not is_finite(p):
        return dec
    basis = model.get("p_basis", "raw")
    if basis not in VALID_P_BASIS:
        raise ValueError(f"p_basis must be one of {VALID_P_BASIS}, got {basis!r}")
    base_rate = model.get("base_rate")
    if basis in ("calibrated", "reweighted") and not is_finite(base_rate):
        basis = "raw"
    name = str(model.get("name", "unknown"))
    if "@" not in name:
        name = f"{name}@unversioned"
    dec["p_event"] = float(p)
    dec["p_basis"] = basis
    if basis != "raw":
        dec["base_rate"] = float(base_rate)
    dec["model"] = name
    if policy is not None and basis in policy.get("p_basis_accepted", []):
        dec["action_band"] = resolve_band(policy, p)
        dec["policy"] = policy["policy"]
        dec["policy_hash"] = policy["_hash"]
    return dec


def encode(
    reg: dict,
    values: Dict[str, Optional[float]],
    model: Optional[dict] = None,
    policy: Optional[dict] = None,
    as_of: str = "T",
    prev_codes: Optional[Dict[str, List[str]]] = None,
    levels: Optional[Dict[str, Optional[float]]] = None,
    with_body: bool = True,
    mode: str = "ids",
    explicit_missing: bool = False,
    experimental: bool = True,
    with_label: bool = False,
) -> dict:
    """Encode measurements into an ICSP v0.8 payload.

    model:  {"name": "lr_sepsis@2", "p_event": 0.41, "p_basis": "reweighted", "base_rate": 0.5}
    policy: loaded policy dict; action_band is added only if model.p_basis is accepted by it.
    """
    window = int(reg.get("flips_window", {}).get("n", 12))
    recs = [encode_net(n, values, (prev_codes or {}).get(n["id"]), window) for n in reg["nets"]]
    to_key, _ = key_maps(reg, mode)

    nd = {r["id"]: sum(1 for b in r["bits"] if b == 1) for r in recs}
    n_obs_map = {r["id"]: sum(1 for b in r["bits"] if b is not None) for r in recs}
    n_danger, n_obs = sum(nd.values()), sum(n_obs_map.values())
    k_total = sum(r["k"] for r in recs)
    n_missing = k_total - n_obs

    dec = _decision_from_model(model, policy)
    dec["n_danger"] = int(n_danger)
    dec["n_obs"] = int(n_obs)
    if n_missing:
        dec["n_missing"] = int(n_missing)
        dec["nets_obs"] = n_obs_map
    dec["nets_danger"] = nd
    dec["worst_net"] = _worst_net(nd, n_obs_map)
    if experimental:
        x: dict = {}
        if len(recs) > 1:
            x["danger_leader"] = danger_leader(nd)
        axes_order = [a for r in recs for a in r["axes"]]
        td = top_drivers([r["body"] for r in recs], axes_order)
        if td:
            x["top_drivers"] = td
        if x:
            dec["x"] = x

    nets_out = []
    for r in recs:
        no: dict = {"id": r["id"], "code": r["code"], "trigrams": r["trigrams"]}
        if r["moving"]:
            no["moving"] = r["moving"]
        if "flips_w" in r:
            no["flips_w"] = r["flips_w"]
        if with_body:
            if explicit_missing:
                no["body"] = {to_key[a]: r["body"].get(a) for a in r["axes"]}
            elif r["body"]:
                no["body"] = {to_key[a]: row for a, row in r["body"].items()}
        nets_out.append(no)

    msg: dict = {
        "icsp": VERSION,
        "registry": reg["registry"],
        "reg_hash": reg["_hash"],
        "as_of": as_of,
        "decision": dec,
        "nets": nets_out,
    }
    if mode != "ids":
        msg["mode"] = mode
    if explicit_missing and with_body:
        msg["explicit_missing"] = True

    src = levels if levels is not None else values
    lvl = {lv["id"]: round(float(src[lv["id"]]), 2) for lv in reg.get("levels", []) if is_finite(src.get(lv["id"]))}
    if lvl:
        msg["levels"] = lvl

    if with_label:
        lab = {}
        for r in recs:
            hx = hexagram_index(r["code"])
            if hx is not None:
                lab[r["id"]] = {"hexagram": hx, "trigrams": [TRIGRAM_NAMES[t] for t in r["trigrams"]]}
            elif r["k"] <= 3 and r["trigrams"][0] is not None:
                lab[r["id"]] = {"trigram": TRIGRAM_NAMES[r["trigrams"][0]]}
        if lab:
            lab["note"] = LABEL_NOTE
            msg["label"] = lab
    return msg


def strip_body(msg: dict) -> dict:
    out = {k: v for k, v in msg.items() if k not in ("nets", "explicit_missing")}
    out["nets"] = [{k: v for k, v in n.items() if k != "body"} for n in msg["nets"]]
    return out
