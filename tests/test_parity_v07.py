"""Parity check: v0.8 must give the SAME codes and decisions as frozen v0.7 golden vectors.

Reads tests/fixtures/v07_golden.jsonl (6000 cases, 1500 per domain) with zero dependency
on the external v0.7 directory or numpy.

    python tests/test_parity_v07.py [n_cases_per_registry]
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.dont_write_bytecode = True

from icsp_payload import encode, load_policy, load_registry, validate_message  # noqa: E402
from icsp_payload.core import margin  # noqa: E402
from icsp_payload.envelope.alias import compress  # noqa: E402

GOLDEN_PATH = os.path.join(HERE, "fixtures", "v07_golden.jsonl")
PAIRS = [("icu_sepsis", True), ("usgs_estuary", True), ("skab_pump", True), ("us_macro", False)]


def _check_case(reg8, pol, vals, prev, p, d7, nets7, fixed_display, mism, idx):
    m8 = encode(
        reg8,
        vals,
        model={"name": "m@1", "p_event": p, "p_basis": "calibrated", "base_rate": 0.1},
        policy=pol,
        prev_codes=prev,
    )
    errs = validate_message(m8, reg8, pol)
    d8 = m8["decision"]
    checks = {
        "n_danger": (d7["n_danger"], d8["n_danger"]),
        "n_obs": (d7["n_obs"], d8["n_obs"]),
        "n_missing": (d7.get("n_missing", 0), d8.get("n_missing", 0)),
        "nets_danger": (d7["nets_danger"], d8["nets_danger"]),
        "worst_net": (d7["worst_net"], d8["worst_net"]),
        "danger_leader": (d7.get("danger_leader"), d8.get("x", {}).get("danger_leader")),
        "action_band": (d7.get("action_band"), d8.get("action_band")),
    }
    for n7, n8 in zip(nets7, m8["nets"]):
        checks[f"{n8['id']}.code"] = (n7["code"], n8["code"])
        checks[f"{n8['id']}.trigrams"] = (n7["trigrams"], n8["trigrams"])
        checks[f"{n8['id']}.moving"] = (n7.get("moving", []), n8.get("moving", []))
        checks[f"{n8['id']}.flips"] = (n7.get("flips12"), n8.get("flips_w"))
        checks[f"{n8['id']}.body"] = (n7.get("body", {}), n8.get("body", {}))
    bad = {k: v for k, v in checks.items() if v[0] != v[1]}
    for key in [k for k in bad if k.endswith(".body")]:
        b7, b8 = bad[key]
        ax_by_id = {a["id"]: a for n in reg8["nets"] for a in n["axes"]}
        diff_axes = [a for a in set(b7) | set(b8) if b7.get(a) != b8.get(a)]

        def _v07_display_bug(a):
            if not (a in b7 and a in b8 and b7[a][3] == b8[a][3]):
                return False
            m7_val = margin(ax_by_id[a], float(b7[a][0]))
            m8_val = margin(ax_by_id[a], float(b8[a][0]))
            if b7[a][3] == 1:
                return m7_val <= 0 < m8_val
            return m7_val >= 0 > m8_val

        if all(_v07_display_bug(a) for a in diff_axes):
            fixed_display.append(idx)
            del bad[key]
    if errs or bad:
        mism.append({"case": idx, "validator": errs, "diff": bad})
    compact8 = json.dumps(m8, ensure_ascii=False, separators=(",", ":"))
    alias8 = json.dumps(compress(m8, reg8), ensure_ascii=False, separators=(",", ":"))
    return len(compact8), len(alias8)


def run(n_cases: int = 1500) -> dict:
    if not os.path.exists(GOLDEN_PATH):
        raise FileNotFoundError(f"Missing golden vectors at {GOLDEN_PATH}")
    regs = {name: load_registry(f"{name}@4") for name, _ in PAIRS}
    pols = {name: (load_policy(f"{name}_actions@1") if has_p else None) for name, has_p in PAIRS}
    buckets = {name: {"mism": [], "fixed": [], "s8": [], "s8a": [], "count": 0} for name, _ in PAIRS}

    with open(GOLDEN_PATH, encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            name = rec["domain"]
            b = buckets[name]
            if b["count"] >= n_cases:
                continue
            s8, s8a = _check_case(
                regs[name], pols[name], rec["vals"], rec["prev"], rec["p"],
                rec["d7"], rec["nets7"], b["fixed"], b["mism"], rec["case"],
            )
            b["s8"].append(s8)
            b["s8a"].append(s8a)
            b["count"] += 1

    report = {}
    for name, _ in PAIRS:
        b = buckets[name]
        c = max(b["count"], 1)
        report[name] = {
            "cases": b["count"],
            "mismatches": len(b["mism"]),
            "v07_display_bug_fixed_cases": len(set(b["fixed"])),
            "first_mismatches": b["mism"][:3],
            "mean_chars_v08": round(sum(b["s8"]) / c, 1),
            "mean_chars_v08_numeric_alias": round(sum(b["s8a"]) / c, 1),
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
