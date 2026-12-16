"""ICSP v0.8 payload contract validator (no crypto: that lives in envelope/ or the transport)."""
from typing import Dict, Iterable, List, Optional

from .context import VERSION_V09, expand_payload
from .core import is_finite, margin, trigrams_of
from .encode import MAX_TOP_DRIVERS, VERSION, _worst_net, danger_leader, top_drivers
from .modes import MODES, to_axis_ids
from .registry import VALID_P_BASIS, resolve_band, validate_policy, validate_registry

KNOWN_X = {"danger_leader", "top_drivers"}


def _unsafe_text(val: object, max_len: int = 128) -> bool:
    if not isinstance(val, str) or len(val) > max_len or "```" in val:
        return True
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in val)


def validate_message(
    msg: dict,
    reg: dict,
    policy: Optional[dict] = None,
    accepted_hashes: Optional[Iterable[str]] = None,
    ctx_store: Optional[dict] = None,
) -> List[str]:
    """Return a list of standardized '[E_CODE] message' contract violations (empty list = valid)."""
    errs = [f"[E_REGISTRY] Registry error: {e}" for e in validate_registry(reg)]
    if errs:
        return errs
    if not isinstance(msg, dict):
        return ["[E_TYPE] Payload must be a JSON object"]
    if msg.get("icsp") == VERSION_V09:
        if ctx_store is None:
            return ["[E_CTX] v0.9 payload requires ctx_store for provenance expansion"]
        try:
            msg = expand_payload(msg, ctx_store)
        except ValueError as exc:
            return [f"[E_CTX] {exc}"]
    if msg.get("icsp") != VERSION:
        return [f"[E_VERSION] Unsupported ICSP version: {msg.get('icsp')!r}"]
    if msg.get("registry") != reg["registry"]:
        errs.append(f"[E_REGISTRY] Registry mismatch: {msg.get('registry')!r} != {reg['registry']!r}")
    ok_hashes = {reg["_hash"], *(accepted_hashes or [])}
    if msg.get("reg_hash") not in ok_hashes:
        errs.append(f"[E_REG_HASH] reg_hash mismatch: {msg.get('reg_hash')!r} != {reg['_hash']!r}")
    if "as_of" in msg and _unsafe_text(msg["as_of"]):
        errs.append("[E_METADATA] Unsafe or malformed 'as_of'")
    mode = msg.get("mode", "ids")
    if mode not in MODES:
        return errs + [f"[E_MODE] Unknown mode {mode!r}"]

    # body keys must belong to the right net (catches cross-net tampering)
    try:
        work = to_axis_ids(msg, reg)
    except ValueError as exc:
        return errs + [f"[E_BODY_AXIS] {exc}"]
    nets = work.get("nets")
    if not isinstance(nets, list) or len(nets) != len(reg["nets"]):
        return errs + ["[E_NET_COUNT] Net count does not match registry"]

    explicit = bool(msg.get("explicit_missing"))
    window = int(reg.get("flips_window", {}).get("n", 12))
    nd: Dict[str, int] = {}
    nobs: Dict[str, int] = {}
    bodies: List[dict] = []
    body_complete = True
    k_total = 0
    for nm, nr in zip(nets, reg["nets"]):
        nid = nr["id"]
        if nm.get("id") != nid:
            errs.append(f"[E_NET_ID] Net order/id mismatch: {nm.get('id')!r} != {nid!r}")
            continue
        axes = nr["axes"]
        ax_by_id = {a["id"]: a for a in axes}
        k = len(axes)
        k_total += k
        code = nm.get("code")
        if not isinstance(code, str) or len(code) != k or any(c not in "01?" for c in code):
            errs.append(f"[E_CODE_BIT] Net {nid}: invalid code {code!r} for k={k}")
            continue
        bits = [None if c == "?" else int(c) for c in code]
        if nm.get("trigrams") != trigrams_of(bits):
            errs.append(f"[E_TRIGRAMS] Net {nid}: trigrams {nm.get('trigrams')} != {trigrams_of(bits)}")
        mv = nm.get("moving", [])
        if not isinstance(mv, list) or any((not isinstance(i, int)) or isinstance(i, bool) or i < 1 or i > k or bits[i - 1] is None for i in mv):
            errs.append(f"[E_MOVING] Net {nid}: invalid moving {mv!r}")
        if "flips_w" in nm:
            f = nm["flips_w"]
            if not isinstance(f, int) or isinstance(f, bool) or f < 0 or f > window * k:
                errs.append(f"[E_FLIPS] Net {nid}: invalid flips_w {f!r}")
        nd[nid] = sum(1 for b in bits if b == 1)
        nobs[nid] = sum(1 for b in bits if b is not None)

        body = nm.get("body")
        if body is None:
            body_complete = False
            bodies.append({})
            continue
        if not isinstance(body, dict):
            errs.append(f"[E_BODY_FORMAT] Net {nid}: body must be an object")
            continue
        missing_ids = {axes[i]["id"] for i, b in enumerate(bits) if b is None}
        clean = {}
        for aid, row in body.items():
            if aid not in ax_by_id:
                errs.append(f"[E_BODY_AXIS] Net {nid}: unknown or foreign axis key in body {aid!r}")
                continue
            idx = [a["id"] for a in axes].index(aid)
            if aid in missing_ids:
                if not (explicit and row is None):
                    errs.append(f"[E_BODY_MISSING] Net {nid}: missing axis {aid!r} must be omitted (or null with explicit_missing)")
                continue
            if not (isinstance(row, list) and len(row) == 4 and all(is_finite(x) for x in row)):
                errs.append(f"[E_BODY_FORMAT] Net {nid}.{aid}: body row must be [value, margin, mu, state]")
                continue
            val, _, mu, st = row
            if st not in (0, 1) or st != bits[idx]:
                errs.append(f"[E_BODY_STATE] Net {nid}.{aid}: state {st!r} contradicts code bit {bits[idx]!r}")
            elif (st == 1) != (margin(ax_by_id[aid], float(val)) > 0):
                errs.append(f"[E_BODY_VALUE] Net {nid}.{aid}: displayed value {val} contradicts state {st}")
            if not 0 <= float(mu) <= 1:
                errs.append(f"[E_BODY_MU] Net {nid}.{aid}: mu out of [0, 1]")
            clean[aid] = row
        if explicit:
            for mid in missing_ids:
                if mid not in body:
                    errs.append(f"[E_BODY_MISSING] Net {nid}: explicit_missing axis {mid!r} absent from body")
        observed = {axes[i]["id"] for i, b in enumerate(bits) if b is not None}
        if not observed.issubset(clean):
            body_complete = False
        bodies.append(clean)

    dec = work.get("decision")
    if not isinstance(dec, dict):
        return errs + ["[E_COUNTS] Missing 'decision'"]
    n_d, n_o = sum(nd.values()), sum(nobs.values())
    if dec.get("n_danger") != n_d:
        errs.append(f"[E_COUNTS] decision.n_danger={dec.get('n_danger')} != {n_d}")
    if dec.get("n_obs") != n_o:
        errs.append(f"[E_COUNTS] decision.n_obs={dec.get('n_obs')} != {n_o}")
    if dec.get("n_missing", 0) != k_total - n_o:
        errs.append(f"[E_COUNTS] decision.n_missing={dec.get('n_missing', 0)} != {k_total - n_o}")
    if dec.get("nets_danger") != nd:
        errs.append("[E_COUNTS] decision.nets_danger does not match codes")
    if k_total - n_o and dec.get("nets_obs") != nobs:
        errs.append("[E_COUNTS] decision.nets_obs does not match codes")
    if dec.get("worst_net") != _worst_net(nd, nobs):
        errs.append(f"[E_COUNTS] decision.worst_net={dec.get('worst_net')!r} != {_worst_net(nd, nobs)!r}")

    # probability provenance
    if "p_event" in dec:
        p = dec["p_event"]
        if not is_finite(p) or not 0 <= float(p) <= 1:
            errs.append("[E_PROVENANCE] decision.p_event must be a probability in [0, 1]")
        basis = dec.get("p_basis")
        if basis not in VALID_P_BASIS:
            errs.append(f"[E_PROVENANCE] decision.p_basis required, one of {VALID_P_BASIS}")
        if basis in ("calibrated", "reweighted") and not is_finite(dec.get("base_rate")):
            errs.append(f"[E_PROVENANCE] decision.base_rate required when p_basis={basis!r}")
        model = dec.get("model")
        if not isinstance(model, str) or "@" not in model or _unsafe_text(model):
            errs.append("[E_PROVENANCE] decision.model required as 'name@version'")
    else:
        for fld in ("p_basis", "base_rate", "model", "action_band"):
            if fld in dec:
                errs.append(f"[E_PROVENANCE] decision.{fld} present without p_event")

    # action band must be traceable to a policy
    band_fields = [f for f in ("action_band", "policy", "policy_hash") if f in dec]
    if band_fields and len(band_fields) != 3:
        errs.append("[E_BAND] decision.action_band, policy and policy_hash must appear together")
    elif band_fields:
        if policy is None:
            errs.append(f"[E_BAND] Cannot verify action_band: policy {dec['policy']!r} not supplied")
        else:
            perrs = validate_policy(policy, reg)
            errs.extend(f"[E_BAND] Policy error: {e}" for e in perrs)
            if dec["policy"] != policy["policy"] or dec["policy_hash"] != policy["_hash"]:
                errs.append(f"[E_BAND] decision.policy {dec['policy']}/{dec['policy_hash']} != supplied {policy['policy']}/{policy['_hash']}")
            elif dec.get("p_basis") not in policy.get("p_basis_accepted", []):
                errs.append(f"[E_BAND] Policy {policy['policy']} does not accept p_basis={dec.get('p_basis')!r}")
            elif dec["action_band"] != resolve_band(policy, dec.get("p_event")):
                errs.append(f"[E_BAND] decision.action_band={dec['action_band']} != {resolve_band(policy, dec.get('p_event'))}")

    # experimental block: verify what we know, ignore unknown keys
    x = dec.get("x", {})
    if not isinstance(x, dict):
        errs.append("[E_X] decision.x must be an object")
    else:
        if "danger_leader" in x:
            if len(reg["nets"]) < 2 or x["danger_leader"] != danger_leader(nd):
                errs.append(f"[E_X] decision.x.danger_leader={x['danger_leader']!r} is inconsistent")
        if "top_drivers" in x:
            td = x["top_drivers"]
            danger_axes = {nr["axes"][i]["id"] for nm, nr in zip(nets, reg["nets"])
                           for i, c in enumerate(nm.get("code", "")) if c == "1"}
            if not isinstance(td, list) or len(td) > MAX_TOP_DRIVERS or not set(td).issubset(danger_axes):
                errs.append("[E_X] decision.x.top_drivers must list up to 3 axes that are in danger")
            elif body_complete:
                order = [a["id"] for nr in reg["nets"] for a in nr["axes"]]
                if td != top_drivers(bodies, order):
                    errs.append(f"[E_X] decision.x.top_drivers={td} != {top_drivers(bodies, order)}")
    return errs


def assert_valid(msg: dict, reg: dict, policy: Optional[dict] = None, **kw) -> None:
    errs = validate_message(msg, reg, policy, **kw)
    if errs:
        raise ValueError("ICSP v0.8 contract violation:\n  - " + "\n  - ".join(errs))
