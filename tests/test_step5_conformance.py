"""Step 5 verification: Generate >=2000 valid & >=300 invalid conformance vectors + cross-verify Python <-> TS.

    python tests/test_step5_conformance.py
"""
import copy
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from icsp_payload import encode, load_policy, load_registry, route_message, validate_message  # noqa: E402
from icsp_payload.envelope.sign import unwrap, wrap  # noqa: E402

CONF = os.path.join(ROOT, "conformance")
PAIRS = [
    ("icu_sepsis@4", "icu_sepsis_actions@1"),
    ("usgs_estuary@4", "usgs_estuary_actions@1"),
    ("skab_pump@4", "skab_pump_actions@1"),
    ("us_macro@4", None),
]


def build_vectors() -> None:
    os.makedirs(CONF, exist_ok=True)
    rng = random.Random(20261205)
    regs = {rn: load_registry(rn) for rn, _ in PAIRS}
    pols = {pn: load_policy(pn) for _, pn in PAIRS if pn}

    with open(os.path.join(CONF, "reg_hashes.json"), "w", encoding="utf-8") as f:
        json.dump({rn: r["_hash"] for rn, r in regs.items()}, f, indent=1)

    valid_recs = []
    for rn, pn in PAIRS:
        reg, pol = regs[rn], (pols[pn] if pn else None)
        for _ in range(600):
            vals = {}
            for n in reg["nets"]:
                for a in n["axes"]:
                    r = rng.random()
                    if r < 0.12:
                        continue
                    v = a["center"] if r < 0.2 else a["center"] + rng.gauss(0, 1.5) * a["scale_low"]
                    if a["direction"] == "abs" and rng.random() < 0.5:
                        v = -v
                    vals[a["id"]] = v
            prev = None if rng.random() < 0.3 else {
                n["id"]: ["".join(rng.choice("001?") for _ in n["axes"]) for _ in range(rng.randint(1, 10))]
                for n in reg["nets"]
            }
            p = round(rng.random(), 3)
            basis = rng.choice(["calibrated", "reweighted", "raw"])
            model = None if rng.random() < 0.1 else {
                "name": "m@1", "p_event": p, "p_basis": basis,
                **({"base_rate": 0.1} if basis != "raw" else {}),
            }
            msg = encode(reg, vals, model=model, policy=pol, prev_codes=prev)
            rr = route_message(msg, reg, pol)
            valid_recs.append({
                "registry": rn, "policy": pn, "vals": vals, "prev": prev, "model": model,
                "expected_payload": msg, "expected_route": rr["route"],
            })

    with open(os.path.join(CONF, "valid_vectors.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for r in valid_recs:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")

    # 350 invalid vectors covering standardized error codes
    inv_recs = []
    mutations = [
        ("E_VERSION", lambda m: m.__setitem__("icsp", "0.1")),
        ("E_REGISTRY", lambda m: m.__setitem__("registry", "wrong@1")),
        ("E_REG_HASH", lambda m: m.__setitem__("reg_hash", "0" * 16)),
        ("E_METADATA", lambda m: m.__setitem__("as_of", "T```bad")),
        ("E_MODE", lambda m: m.__setitem__("mode", "badmode")),
        ("E_NET_COUNT", lambda m: m["nets"].pop()),
        ("E_CODE_BIT", lambda m: m["nets"][0].__setitem__("code", "bad")),
        ("E_TRIGRAMS", lambda m: m["nets"][0].__setitem__("trigrams", [99])),
        ("E_MOVING", lambda m: m["nets"][0].__setitem__("moving", [99])),
        ("E_COUNTS", lambda m: m["decision"].__setitem__("n_danger", 999)),
        ("E_PROVENANCE", lambda m: m["decision"].pop("p_basis", None)),
        ("E_BAND", lambda m: m["decision"].__setitem__("action_band", 2 if m["decision"].get("action_band") != 2 else 0)),
        ("E_BODY_STATE", lambda m: m["nets"][0]["body"][next(iter(m["nets"][0]["body"]))].__setitem__(3, 1 - m["nets"][0]["body"][next(iter(m["nets"][0]["body"]))][3])),
        ("E_BODY_AXIS", lambda m: m["nets"][0]["body"].__setitem__("foreign_axis", [1, 1, 0.9, 1])),
    ]
    base_reg, base_pol = regs["icu_sepsis@4"], pols["icu_sepsis_actions@1"]
    base_msg = encode(
        base_reg,
        {a["id"]: a["center"] + 0.5 for n in base_reg["nets"] for a in n["axes"]},
        model={"name": "m@1", "p_event": 0.45, "p_basis": "calibrated", "base_rate": 0.1},
        policy=base_pol,
    )
    for i in range(350):
        code, mut = mutations[i % len(mutations)]
        bad = copy.deepcopy(base_msg)
        mut(bad)
        errs = validate_message(bad, base_reg, base_pol)
        assert any(e.startswith(f"[{code}]") for e in errs), (code, errs)
        inv_recs.append({"registry": "icu_sepsis@4", "policy": "icu_sepsis_actions@1", "payload": bad, "expected_error_code": code})

    with open(os.path.join(CONF, "invalid_vectors.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for r in inv_recs:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")

    key = b"cross-lang-hmac-key-2026"
    with open(os.path.join(CONF, "py_signed_1000.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for i in range(1000):
            env = wrap({"icsp": "0.8", "seq_check": i, "tiny": 1e-7}, key, "py-agent", i + 1, 1700000000 + i)
            f.write(json.dumps(env, separators=(",", ":")) + "\n")


def test_cross_language_conformance() -> None:
    if not os.path.exists(os.path.join(CONF, "valid_vectors.jsonl")):
        build_vectors()
    rc = subprocess.call(["node", "--experimental-strip-types", os.path.join(ROOT, "ts", "icsp-payload", "test_conformance.ts")], cwd=ROOT)
    assert rc == 0, f"TypeScript conformance runner failed with rc={rc}"

    key = b"cross-lang-hmac-key-2026"
    ts_lines = open(os.path.join(CONF, "ts_signed_1000.jsonl"), encoding="utf-8").read().splitlines()
    assert len(ts_lines) == 1000
    for line in ts_lines:
        env = json.loads(line)
        msg, _ = unwrap(env, key)
        assert msg["icsp"] == "0.8"
        bad = {**env, "seq": env["seq"] + 1}
        try:
            unwrap(bad, key)
            raise AssertionError("Tampered TS envelope accepted by Python")
        except ValueError:
            pass
    print("PASS test_cross_language_conformance (Python <-> TS 2400 valid + 350 invalid + 2000 cross-signed)")


if __name__ == "__main__":
    build_vectors()
    test_cross_language_conformance()
    print("\nALL STEP 5 CONFORMANCE TESTS PASSED")
