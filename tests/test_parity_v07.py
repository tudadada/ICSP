"""Parity check: v0.8 must give the SAME codes and decisions as v0.7 on the same inputs.

Uses the frozen v0.7 code in ../Fuzzy_IChing_V5_Recession_EWS (read-only import; nothing is written there).
Override with env ICSP_V07_ROOT. Skips (exit 0) if v0.7 is not found.

    python tests/test_parity_v07.py [n_cases_per_registry]
"""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.dont_write_bytecode = True  # never leave __pycache__ inside the v0.7 folder

from icsp_payload import encode, load_policy, load_registry, validate_message  # noqa: E402
from icsp_payload.core import margin  # noqa: E402
from icsp_payload.envelope.alias import compress  # noqa: E402

V07_ROOT = os.environ.get("ICSP_V07_ROOT", os.path.join(os.path.dirname(ROOT), "Fuzzy_IChing_V5_Recession_EWS"))
PAIRS = [("icu_sepsis", True), ("usgs_estuary", True), ("skab_pump", True), ("us_macro", False)]


def _load_v07():
    if not os.path.isdir(os.path.join(V07_ROOT, "icsp")):
        return None
    sys.path.insert(0, V07_ROOT)
    from icsp import encoder_v0_7 as E7  # type: ignore
    return E7


def _sample(reg, rng):
    vals = {}
    for n in reg["nets"]:
        for a in n["axes"]:
            r = rng.random()
            if r < 0.12:
                continue                                   # missing
            if r < 0.20:
                v = a["center"]                            # exactly on threshold
            elif r < 0.30:
                v = a["center"] + rng.choice([-1, 1]) * rng.random() * 1e-6   # float-noise edge
            else:
                v = a["center"] + rng.gauss(0, 1.5) * (a["scale_low"] + a["scale_high"]) / 2
            if a["direction"] == "abs" and rng.random() < 0.5:
                v = -v
            vals[a["id"]] = v
    return vals


def _history(reg, rng):
    if rng.random() < 0.3:
        return None
    return {n["id"]: ["".join(rng.choice("001?") for _ in n["axes"]) for _ in range(rng.randint(1, 15))]
            for n in reg["nets"]}


def run(n_cases: int = 1500, seed: int = 20261201) -> dict:
    E7 = _load_v07()
    if E7 is None:
        print(f"SKIP: v0.7 not found at {V07_ROOT}")
        return {}
    rng = random.Random(seed)
    report = {}
    for name, has_policy in PAIRS:
        reg7 = E7.load_registry(f"{name}@3")
        reg8 = load_registry(f"{name}@4")
        pol = load_policy(f"{name}_actions@1") if has_policy else None
        mism, sizes7, sizes8, sizes8a, fixed_display = [], [], [], [], []
        for i in range(n_cases):
            vals, prev = _sample(reg7, rng), _history(reg7, rng)
            p = round(rng.random(), 3)
            m7 = E7.encode(reg7, vals, model={"name": "m", "p_event": p, "calibrated": True}, prev_codes=prev)
            m8 = encode(reg8, vals, model={"name": "m@1", "p_event": p, "p_basis": "calibrated", "base_rate": 0.1},
                        policy=pol, prev_codes=prev)
            errs = validate_message(m8, reg8, pol)
            e7 = E7.expand_message(m7, reg7)
            d7, d8 = m7["decision"], m8["decision"]
            checks = {
                "n_danger": (d7["n_danger"], d8["n_danger"]),
                "n_obs": (d7["n_obs"], d8["n_obs"]),
                "n_missing": (d7.get("n_missing", 0), d8.get("n_missing", 0)),
                "nets_danger": (d7["nets_danger"], d8["nets_danger"]),
                "worst_net": (d7["worst_net"], d8["worst_net"]),
                "danger_leader": (d7.get("danger_leader"), d8.get("x", {}).get("danger_leader")),
                "action_band": (d7.get("action_band"), d8.get("action_band")),
            }
            for n7, n8 in zip(e7["nets"], m8["nets"]):
                checks[f"{n8['id']}.code"] = (n7["code"], n8["code"])
                checks[f"{n8['id']}.trigrams"] = (n7["trigrams"], n8["trigrams"])
                checks[f"{n8['id']}.moving"] = (n7.get("moving", []), n8.get("moving", []))
                checks[f"{n8['id']}.flips"] = (n7.get("flips12"), n8.get("flips_w"))
                checks[f"{n8['id']}.body"] = (n7.get("body", {}), n8.get("body", {}))
            bad = {k: v for k, v in checks.items() if v[0] != v[1]}
            # A body difference is an accepted FIX only if every differing v0.7 row shows a value
            # that contradicts its own state (the v0.6/v0.7 near-threshold display bug).
            for key in [k for k in bad if k.endswith(".body")]:
                b7, b8 = bad[key]
                ax_by_id = {a["id"]: a for n in reg8["nets"] for a in n["axes"]}
                diff_axes = [a for a in set(b7) | set(b8) if b7.get(a) != b8.get(a)]
                def _v07_display_bug(a):
                    if not (a in b7 and a in b8 and b7[a][3] == b8[a][3]):
                        return False
                    m7 = margin(ax_by_id[a], float(b7[a][0]))
                    m8 = margin(ax_by_id[a], float(b8[a][0]))
                    if b7[a][3] == 1:                       # v0.7 shows a non-dangerous value for a danger state
                        return m7 <= 0 < m8
                    return m7 >= 0 > m8                     # v0.7 shows exactly the threshold for a safe state
                if all(_v07_display_bug(a) for a in diff_axes):
                    fixed_display.append(i)
                    del bad[key]
            if errs or bad:
                mism.append({"case": i, "validator": errs, "diff": bad})
            sizes7.append(len(E7.dumps_wire(m7)))
            compact8 = json.dumps(m8, ensure_ascii=False, separators=(",", ":"))
            sizes8.append(len(compact8))
            sizes8a.append(len(json.dumps(compress(m8, reg8), ensure_ascii=False, separators=(",", ":"))))
        report[name] = {
            "cases": n_cases,
            "mismatches": len(mism),
            "v07_display_bug_fixed_cases": len(set(fixed_display)),
            "first_mismatches": mism[:3],
            "mean_chars_v07_compact": round(sum(sizes7) / n_cases, 1),
            "mean_chars_v08": round(sum(sizes8) / n_cases, 1),
            "mean_chars_v08_numeric_alias": round(sum(sizes8a) / n_cases, 1),
        }
    return report


def test_parity_with_v07():
    rep = run(400)
    for name, r in rep.items():
        assert r["mismatches"] == 0, (name, r["first_mismatches"])


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    rep = run(n)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    if rep:
        total = sum(r["mismatches"] for r in rep.values())
        print(f"\nPARITY: {total} mismatches over {sum(r['cases'] for r in rep.values())} cases")
        sys.exit(1 if total else 0)
