"""Demo: encode one state per domain, route it, and wrap it for A2A and Sparkplug B.

    python examples/demo.py      -> writes examples/out/*.json and prints a summary
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from icsp_payload import encode, load_policy, load_registry, route_message, validate_message  # noqa: E402
from icsp_payload.export.a2a import agent_card_extension, to_a2a_message  # noqa: E402
from icsp_payload.export.sparkplug import to_sparkplug_metrics  # noqa: E402

OUT = os.path.join(HERE, "out")

# Illustrative inputs only (not real patients/sites). Probability provenance is stated explicitly.
CASES = [
    ("usgs_estuary", {"do": 4.8, "temp": 30.6, "cond": 20000, "ph": 7.9, "turb": 12},
     {"name": "hgb_water@1", "p_event": 0.31, "p_basis": "raw"}, {"water": ["00000", "00000", "10000", "11000"]}),
    ("icu_sepsis", {"map": 62, "sbp": 98, "resp": 24, "hr": 104, "temp_dev": 1.3, "o2sat": 94, "lactate": 2.6,
                    "creat": 1.0, "plt": 160, "wbc_dev": 5.0, "glucose": 130, "ph": 7.33, "hco3": 21, "fio2": 0.35},
     {"name": "lr_sepsis@2", "p_event": 0.41, "p_basis": "reweighted", "base_rate": 0.5}, None),
    ("skab_pump", {"acc1": 0.4, "acc2": -0.3, "pressure": 1.1, "flow": 0.2, "current": 0.5, "voltage": 0.1,
                   "temp": 0.3, "thermo": 0.2},
     {"name": "iforest_pump@1", "p_event": 0.05, "p_basis": "calibrated", "base_rate": 0.12}, None),
    ("us_macro", {"curve_min18": 0.31, "fed_tight12": -0.58, "cpi_yoy": 4.02, "baa_chg6": -0.31, "sahm": 0.0,
                  "indpro_yoy": 1.75, "UNRATE": 4.1, "FEDFUNDS": 3.9},
     None, {"macro": ["000000", "001000", "000000", "001000"]}),
]


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    regs, pols = [], []
    for name, vals, model, prev in CASES:
        reg = load_registry(f"{name}@4")
        pol_path = os.path.join(os.path.dirname(HERE), "policies", f"{name}_actions@1.json")
        pol = load_policy(f"{name}_actions@1") if os.path.exists(pol_path) else None
        regs.append(reg)
        if pol:
            pols.append(pol)
        msg = encode(reg, vals, model=model, policy=pol, as_of="2026-12-01T09:00Z", prev_codes=prev, with_label=True)
        assert validate_message(msg, reg, pol) == [], validate_message(msg, reg, pol)
        rr = route_message(msg, reg, pol)
        a2a = to_a2a_message(msg, message_id=f"demo-{name}", role="ROLE_AGENT", text=f"{name} state")
        sp = to_sparkplug_metrics(msg, timestamp_ms=1_796_115_600_000, seq=1)
        for suffix, obj in (("payload", msg), ("route", rr), ("a2a_message", a2a), ("sparkplug_metrics", sp)):
            with open(os.path.join(OUT, f"{name}.{suffix}.json"), "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=1)
        size = len(json.dumps(msg, ensure_ascii=False, separators=(",", ":")))
        codes = " ".join(n["code"] for n in msg["nets"])
        print(f"{name:13s} codes={codes:22s} n_danger={msg['decision']['n_danger']:2d} "
              f"p_basis={msg['decision'].get('p_basis', '-'):10s} route={rr['route']:16s} {size} chars")
        print(f"{'':13s} reasons: {', '.join(rr['reasons'])}")
    with open(os.path.join(OUT, "agent_card_extension.json"), "w", encoding="utf-8") as f:
        json.dump(agent_card_extension(regs, pols), f, ensure_ascii=False, indent=1)
    print(f"\nWrote {len(os.listdir(OUT))} files to {OUT}")


if __name__ == "__main__":
    main()
