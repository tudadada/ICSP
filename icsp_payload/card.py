"""Human/LLM-readable card for a registry + policy (what the reader needs to interpret a payload)."""
from typing import Optional

from .modes import key_maps

_SYM = {"high": ">", "low": "<", "abs": "|x| >"}


def registry_card(reg: dict, policy: Optional[dict] = None, mode: str = "ids") -> str:
    to_key, _ = key_maps(reg, mode)
    fw = reg.get("flips_window", {"n": 12, "unit": "step"})
    lines = [
        f"Registry {reg['registry']} (reg_hash={reg['_hash']}) — {reg['subject']}",
        "  code: one char per layer in order; 1 = past threshold, 0 = safe, ? = missing.",
        "  body row per key: [value, margin past threshold, mu (0..1 fuzzy danger), state].",
        f"  moving = layers with 0.3 < mu < 0.7; flips_w = 0<->1 changes over last {fw['n']} {fw.get('unit', 'step')}s.",
        "  p_basis: calibrated = matches real event rates; reweighted = class-balanced training, NOT a real-world rate; raw = uncalibrated.",
        "  decision.x fields are experimental hints, not evidence.",
    ]
    prov = reg.get("provenance", {})
    if prov:
        lines.append(f"  thresholds: {prov.get('thresholds_basis', '?')}; fixed {prov.get('thresholds_fixed_on', '?')}; "
                     f"independently validated: {prov.get('independently_validated', False)}")
    for n in reg["nets"]:
        lines.append(f"  Net {n['id']} ({n.get('label', '')}), {len(n['axes'])} layers:")
        for i, a in enumerate(n["axes"], 1):
            unit = f" ({a['unit']})" if a.get("unit") else ""
            lines.append(f"    {i}. {to_key[a['id']]} = {a['label']}{unit}; state 1 if {_SYM[a['direction']]} {a['center']:g}")
    if policy:
        lines.append(f"  Policy {policy['policy']} (policy_hash={policy['_hash']}), accepts p_basis {policy['p_basis_accepted']}:")
        for b in policy["bands"]:
            lo, hi = b.get("p_min"), b.get("p_max")
            rng = f"{lo:g} <= p < {hi:g}" if lo is not None and hi is not None else (f"p < {hi:g}" if hi is not None else f"p >= {lo:g}")
            lines.append(f"    band {b['level']} = {b['label']} ({rng})")
    return "\n".join(lines)
