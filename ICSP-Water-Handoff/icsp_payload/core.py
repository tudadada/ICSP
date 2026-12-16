"""ICSP v0.8 core: fuzzy 3-state encoding of one net (1..6 axes) — unchanged semantics from v0.6/v0.7.

No numpy dependency: pure Python math.
"""
import math
from typing import Dict, List, Optional

MOVING_LO, MOVING_HI = 0.3, 0.7
TRIGRAM_NAMES = ["Kun", "Zhen", "Kan", "Dui", "Gen", "Li", "Xun", "Qian"]


def is_finite(x) -> bool:
    try:
        return x is not None and math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def _x(ax: dict, v: float) -> float:
    return abs(v) if ax["direction"] == "abs" else v


def margin(ax: dict, v: float) -> float:
    """Distance past the threshold on the dangerous side (> 0 means danger)."""
    x = _x(ax, v)
    return (ax["center"] - x) if ax["direction"] == "low" else (x - ax["center"])


def membership(ax: dict, v: float) -> float:
    """Asymmetric sigmoid membership in the 'danger' state (0..1)."""
    m = margin(ax, v)
    if ax["direction"] == "low":
        phi = m / (ax["scale_low"] if m >= 0 else ax["scale_high"])
    else:
        phi = m / (ax["scale_high"] if m >= 0 else ax["scale_low"])
    z = max(-30.0, min(30.0, ax["steepness"] * phi))
    return 1.0 / (1.0 + math.exp(-z))


def consistent_round(ax: dict, v: float, state: int, max_dp: int = 10) -> float:
    """Round for display so the shown value never contradicts the state.

    v0.8 fix: v0.6/v0.7 stopped at 6 decimals, so values within ~5e-7 of the threshold were shown
    as exactly the threshold (e.g. 2.0 with state=1) and failed their own validator. Inputs are
    pre-rounded to 10 decimals, so searching up to 10 always finds a consistent display value.
    """
    exact = margin(ax, v) == 0
    for dp in range(2, max_dp + 1):
        r = round(v, dp)
        m = margin(ax, r)
        if (state == 1 and m > 0) or (state == 0 and (m < 0 or exact)):
            return r
    return round(v, max_dp)


def trigram_value(bits: List[Optional[int]]) -> Optional[int]:
    if len(bits) != 3 or any(b is None for b in bits):
        return None
    return int(sum(b << i for i, b in enumerate(bits)))


def trigrams_of(bits: List[Optional[int]]) -> List[Optional[int]]:
    return [trigram_value(bits[:3]), trigram_value(bits[3:6])] if len(bits) > 3 else [trigram_value(bits[:3])]


def count_flips(codes: List[str]) -> int:
    """Count 0<->1 transitions between consecutive codes; transitions involving '?' are ignored."""
    return int(
        sum(
            1
            for j in range(1, len(codes))
            for a, b in zip(codes[j - 1], codes[j])
            if a in "01" and b in "01" and a != b
        )
    )


def encode_net(net: dict, values: Dict[str, Optional[float]], prev_codes: Optional[List[str]] = None,
               window: int = 12) -> dict:
    """Return an internal net record (ids, bits, mu per axis) used by the payload encoder."""
    axes = net["axes"]
    k = len(axes)
    if not 1 <= k <= 6:
        raise ValueError("each net must contain between 1 and 6 axes")
    bits: List[Optional[int]] = []
    body: Dict[str, list] = {}
    mus: Dict[str, float] = {}
    moving: List[int] = []
    for i, ax in enumerate(axes, 1):
        raw = values.get(ax["id"])
        if not is_finite(raw):
            bits.append(None)
            continue
        v = round(float(raw), 10)
        st = int(margin(ax, v) > 0)
        mu = membership(ax, v)
        vv = consistent_round(ax, v, st)
        mgv = margin(ax, vv)
        body[ax["id"]] = [vv, round(mgv, 4) if abs(mgv) < 0.01 else round(mgv, 2), round(mu, 2), st]
        mus[ax["id"]] = mu
        bits.append(st)
        if MOVING_LO < mu < MOVING_HI:
            moving.append(i)
    code = "".join("?" if b is None else str(b) for b in bits)
    rec = {
        "id": net["id"],
        "k": k,
        "axes": [a["id"] for a in axes],
        "bits": bits,
        "code": code,
        "trigrams": trigrams_of(bits),
        "moving": moving,
        "body": body,
        "mu": mus,
    }
    if prev_codes:
        rec["flips_w"] = count_flips(list(prev_codes)[-window:] + [code])
    return rec


def hexagram_index(code: str) -> Optional[int]:
    """Reference index 0..63 for a complete 6-layer code (layer 1 = low bit). Label only."""
    if len(code) != 6 or "?" in code:
        return None
    return sum(int(b) << i for i, b in enumerate(code))
