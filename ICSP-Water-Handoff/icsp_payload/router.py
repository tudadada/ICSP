"""Deterministic O(1) Tier-1 router for ICSP v0.8 payloads.

Routes: REJECT_INVALID | ESCALATE_MISSING | LLM_DEEP_INSPECT | PASS | PROPOSE_ACTION | AUTO_ACTION
AUTO_ACTION requires BOTH RouterConfig.allow_auto_action=True AND policy.auto_action_allowed=True
(both default False). Otherwise an actionable signal becomes PROPOSE_ACTION (human approval).
"""
from dataclasses import dataclass
from typing import Iterable, List, Optional

from .context import VERSION_V09, expand_payload
from .modes import to_axis_ids
from .registry import band_boundaries, resolve_band
from .validator import validate_message

ROUTES = ("REJECT_INVALID", "ESCALATE_MISSING", "LLM_DEEP_INSPECT", "PASS", "PROPOSE_ACTION", "AUTO_ACTION")


@dataclass(frozen=True)
class RouterConfig:
    min_obs_ratio: float = 0.5
    borderline_margin: float = 0.05
    conflict_danger_frac: float = 0.5
    high_flips_threshold: int = 4
    p_pass_max: float = 0.15
    require_calibrated_for_fast_path: bool = True
    inspect_on_moving: bool = True
    allow_auto_action: bool = False


def _result(route: str, band, pull_body: bool, reasons: List[str], metrics: dict) -> dict:
    return {"route": route, "action_band": band, "pull_body": pull_body, "reasons": reasons, "metrics": metrics}


def route_message(
    msg: dict,
    reg: dict,
    policy: Optional[dict] = None,
    config: Optional[RouterConfig] = None,
    validate: bool = True,
    accepted_hashes: Optional[Iterable[str]] = None,
    ctx_store: Optional[dict] = None,
) -> dict:
    cfg = config or RouterConfig()
    if validate:
        errors = validate_message(msg, reg, policy, accepted_hashes=accepted_hashes, ctx_store=ctx_store)
        if errors:
            return _result("REJECT_INVALID", None, False, errors, {})
    if msg.get("icsp") == VERSION_V09:
        if ctx_store is None:
            return _result("REJECT_INVALID", None, False, ["v0.9 payload requires ctx_store"], {})
        msg = expand_payload(msg, ctx_store)

    work = to_axis_ids(msg, reg)
    dec = work["decision"]
    nets = work["nets"]
    k_total = sum(len(n["code"]) for n in nets)
    n_obs, n_danger = int(dec["n_obs"]), int(dec["n_danger"])
    obs_ratio = n_obs / k_total if k_total else 0.0
    danger_frac = n_danger / n_obs if n_obs else 0.0
    moving = sum(len(n.get("moving", [])) for n in nets)
    max_flips = max((n.get("flips_w", 0) for n in nets), default=0)
    p = dec.get("p_event")
    band = dec.get("action_band")
    if band is None and policy is not None and dec.get("p_basis") in policy.get("p_basis_accepted", []):
        band = resolve_band(policy, p)
    metrics = {"obs_ratio": round(obs_ratio, 4), "danger_frac": round(danger_frac, 4),
               "moving_count": moving, "max_flips_w": max_flips, "p_event": p, "p_basis": dec.get("p_basis")}

    if n_obs == 0 or obs_ratio < cfg.min_obs_ratio:
        return _result("ESCALATE_MISSING", band, False, [f"low_observation_ratio:{obs_ratio:.2f}"], metrics)

    reasons: List[str] = []
    if cfg.require_calibrated_for_fast_path and dec.get("p_basis") != "calibrated":
        reasons.append(f"p_not_calibrated:{dec.get('p_basis', 'absent')}")
    if cfg.inspect_on_moving and moving:
        reasons.append(f"moving_axes:{moving}")
    if p is not None and any(abs(float(p) - b) <= cfg.borderline_margin for b in band_boundaries(policy)):
        reasons.append("borderline_probability")
    if band == 0 and danger_frac >= cfg.conflict_danger_frac:
        reasons.append("conflict_low_model_high_danger")
    elif band is not None and band >= 2 and n_danger == 0:
        reasons.append("conflict_high_model_zero_danger")
    if max_flips >= cfg.high_flips_threshold:
        reasons.append(f"high_flickering:{max_flips}")
    if reasons:
        return _result("LLM_DEEP_INSPECT", band, True, reasons, metrics)

    if n_danger == 0 and band in (0, None) and (p is None or float(p) < cfg.p_pass_max):
        return _result("PASS", 0 if band is None else band, False, ["all_safe_no_moving"], metrics)

    auto_ok = cfg.allow_auto_action and bool(policy and policy.get("auto_action_allowed") is True)
    if auto_ok:
        return _result("AUTO_ACTION", band, False, ["calibrated_clear_signal", "auto_action_enabled_by_config_and_policy"], metrics)
    return _result("PROPOSE_ACTION", band, False, ["calibrated_clear_signal", "human_approval_required"], metrics)


def build_handoff(msg: dict, route_result: dict, from_agent: str = "agent_a", to_agent: Optional[str] = None) -> dict:
    """Two-phase handoff: include body only when Tier-2 needs it (pull_body=True)."""
    from .encode import strip_body

    payload = msg if route_result.get("pull_body") else strip_body(msg)
    return {
        "handoff": {
            "from": from_agent,
            "to": to_agent or ("llm_specialist" if route_result.get("pull_body") else route_result["route"].lower()),
            "route": route_result["route"],
            "action_band": route_result.get("action_band"),
            "pull_body": bool(route_result.get("pull_body")),
            "reasons": route_result.get("reasons", []),
        },
        "payload": payload,
    }
