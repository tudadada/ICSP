"""Step 1 verification: JSON Schema 2020-12 validation across registries, policies, examples/out (17 files),
and 1000 valid + 1000 mutated payloads.

    python tests/test_step1_schemas.py
"""
import copy
import json
import os
import random
import sys

import jsonschema

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from icsp_payload import encode, load_policy, load_registry, validate_message  # noqa: E402
from icsp_payload.encode import MEDIA_TYPE  # noqa: E402
from icsp_payload.export.a2a import EXTENSION_URI  # noqa: E402

SCHEMA_DIR = os.path.join(ROOT, "schemas")
PAYLOAD_SCHEMA = json.load(open(os.path.join(SCHEMA_DIR, "payload.schema.json"), encoding="utf-8"))
REGISTRY_SCHEMA = json.load(open(os.path.join(SCHEMA_DIR, "registry.schema.json"), encoding="utf-8"))
POLICY_SCHEMA = json.load(open(os.path.join(SCHEMA_DIR, "policy.schema.json"), encoding="utf-8"))


def test_registries_and_policies_against_schema() -> None:
    rdir = os.path.join(ROOT, "registry")
    for fn in sorted(os.listdir(rdir)):
        if fn.endswith(".json"):
            obj = json.load(open(os.path.join(rdir, fn), encoding="utf-8"))
            jsonschema.validate(instance=obj, schema=REGISTRY_SCHEMA)
    pdir = os.path.join(ROOT, "policies")
    for fn in sorted(os.listdir(pdir)):
        if fn.endswith(".json"):
            obj = json.load(open(os.path.join(pdir, fn), encoding="utf-8"))
            jsonschema.validate(instance=obj, schema=POLICY_SCHEMA)
    print("PASS test_registries_and_policies_against_schema (4 registries + 3 policies)")


def test_all_17_example_outputs() -> None:
    odir = os.path.join(ROOT, "examples", "out")
    files = sorted(fn for fn in os.listdir(odir) if fn.endswith(".json"))
    assert len(files) == 17, f"Expected 17 example files, got {len(files)}"
    for fn in files:
        obj = json.load(open(os.path.join(odir, fn), encoding="utf-8"))
        if fn.endswith(".payload.json"):
            jsonschema.validate(instance=obj, schema=PAYLOAD_SCHEMA)
        elif fn.endswith(".a2a_message.json"):
            icsp_parts = [p for p in obj.get("parts", []) if p.get("mediaType") == MEDIA_TYPE]
            assert len(icsp_parts) == 1, fn
            jsonschema.validate(instance=icsp_parts[0]["data"], schema=PAYLOAD_SCHEMA)
        elif fn == "agent_card_extension.json":
            assert obj.get("uri") == EXTENSION_URI
            assert obj.get("params", {}).get("mediaType") == MEDIA_TYPE
        elif fn.endswith(".route.json"):
            assert obj.get("route") in ("PASS", "PROPOSE_ACTION", "LLM_DEEP_INSPECT", "ESCALATE_MISSING", "REJECT_INVALID", "AUTO_ACTION")
        elif fn.endswith(".sparkplug_metrics.json"):
            assert any(m.get("name") == "icsp/payload" for m in obj.get("metrics", []))
    print("PASS test_all_17_example_outputs (17/17 valid)")


def test_1000_valid_and_1000_mutated_payloads() -> None:
    rng = random.Random(20261202)
    regs = [load_registry(f"{n}@4") for n in ("usgs_estuary", "icu_sepsis", "skab_pump", "us_macro")]
    pols = {
        "usgs_estuary@4": load_policy("usgs_estuary_actions@1"),
        "icu_sepsis@4": load_policy("icu_sepsis_actions@1"),
        "skab_pump@4": load_policy("skab_pump_actions@1"),
        "us_macro@4": None,
    }
    valid_payloads = []
    for i in range(1000):
        reg = regs[i % len(regs)]
        pol = pols[reg["registry"]]
        vals = {}
        for net in reg["nets"]:
            for ax in net["axes"]:
                if rng.random() < 0.15:
                    continue
                vals[ax["id"]] = ax["center"] + rng.gauss(0, 1.5) * ax["scale_low"]
        p = round(rng.random(), 3)
        basis = rng.choice(["calibrated", "reweighted", "raw"])
        model = None if rng.random() < 0.15 else {
            "name": "m@1", "p_event": p, "p_basis": basis,
            **({"base_rate": 0.1} if basis != "raw" else {}),
        }
        mode = "mnemonic" if rng.random() < 0.3 else "ids"
        explicit = rng.random() < 0.3
        msg = encode(reg, vals, model=model, policy=pol, mode=mode, explicit_missing=explicit)
        assert validate_message(msg, reg, pol) == []
        jsonschema.validate(instance=msg, schema=PAYLOAD_SCHEMA)
        valid_payloads.append(msg)

    rejected = 0
    for i, base in enumerate(valid_payloads):
        bad = copy.deepcopy(base)
        kind = i % 7
        if kind == 0:
            del bad["reg_hash"]
        elif kind == 1:
            bad["reg_hash"] = "XYZ"
        elif kind == 2:
            bad["nets"][0]["code"] = "bad"
        elif kind == 3:
            bad["decision"]["n_danger"] = -1
        elif kind == 4:
            bad["unknown_root_field"] = 123
        elif kind == 5:
            bad["nets"][0]["trigrams"] = [99]
        else:
            bad["decision"]["p_event"] = 0.5
            bad["decision"]["p_basis"] = "invalid_basis"
            bad["decision"]["model"] = "m@1"
        try:
            jsonschema.validate(instance=bad, schema=PAYLOAD_SCHEMA)
        except jsonschema.ValidationError:
            rejected += 1
    assert rejected == 1000, f"Expected 1000 schema rejections, got {rejected}"
    print("PASS test_1000_valid_and_1000_mutated_payloads (1000/1000 valid, 1000/1000 rejected)")


if __name__ == "__main__":
    test_registries_and_policies_against_schema()
    test_all_17_example_outputs()
    test_1000_valid_and_1000_mutated_payloads()
    print("\nALL STEP 1 SCHEMA TESTS PASSED")
