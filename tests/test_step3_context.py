"""Step 3 verification: ICSP v0.9 session provenance context ('ctx') length, lossless expansion
over 6000 golden cases, unknown-ctx rejection, and provenance downgrade guard.

    python tests/test_step3_context.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from icsp_payload import (  # noqa: E402
    build_context,
    build_context_init,
    compact_payload,
    encode,
    expand_payload,
    load_policy,
    load_registry,
    route_message,
    validate_message,
)
from icsp_payload.envelope.alias import compress  # noqa: E402
from icsp_payload.export.a2a import agent_card_extension, to_a2a_context_message, to_a2a_part  # noqa: E402
from icsp_payload.export.sparkplug import to_sparkplug_dbirth_context, to_sparkplug_metrics  # noqa: E402

GOLDEN_PATH = os.path.join(HERE, "fixtures", "v07_golden.jsonl")
PAIRS = [("icu_sepsis", True), ("usgs_estuary", True), ("skab_pump", True), ("us_macro", False)]
LENGTH_BUDGETS = {"icu_sepsis": 966, "usgs_estuary": 461, "skab_pump": 628, "us_macro": 456}


def test_provenance_downgrade_in_context() -> None:
    reg = load_registry("usgs_estuary@4")
    pol = load_policy("usgs_estuary_actions@1")
    ctx = build_context(reg, model={"name": "m", "p_basis": "calibrated"}, policy=pol)
    assert ctx["p_basis"] == "raw"
    assert ctx["model"] == "m@unversioned"
    assert "policy" not in ctx
    init = build_context_init(ctx)
    assert init["type"] == "icsp_context" and len(init["ctx"]) == 16
    print("PASS test_provenance_downgrade_in_context")


def test_unknown_and_changed_ctx_rejected() -> None:
    reg = load_registry("usgs_estuary@4")
    pol = load_policy("usgs_estuary_actions@1")
    model = {"name": "m@1", "p_event": 0.1, "p_basis": "calibrated", "base_rate": 0.06}
    ctx = build_context(reg, model=model, policy=pol)
    full = encode(reg, {"do": 8.0, "temp": 22.0, "cond": 15000.0, "ph": 8.2, "turb": 10.0}, model=model, policy=pol)
    compact = compact_payload(full, ctx)
    store = {ctx["ctx"]: ctx}

    assert validate_message(compact, reg, pol, ctx_store=store) == []
    rr_ok = route_message(compact, reg, pol, ctx_store=store)
    assert rr_ok["route"] == "PASS"

    # Unknown ctx -> rejected 100%
    bad_ctx = {**compact, "ctx": "0000000000000000"}
    assert validate_message(bad_ctx, reg, pol, ctx_store=store)
    assert route_message(bad_ctx, reg, pol, ctx_store=store)["route"] == "REJECT_INVALID"

    # Changed field -> different ctx id -> rejected if unannounced
    ctx2 = build_context(reg, model={**model, "base_rate": 0.25}, policy=pol)
    assert ctx2["ctx"] != ctx["ctx"]
    assert route_message({**compact, "ctx": ctx2["ctx"]}, reg, pol, ctx_store=store)["route"] == "REJECT_INVALID"

    # Announcement helpers for A2A and Sparkplug
    ext = agent_card_extension([reg], [pol], contexts=[ctx])
    assert ext["params"]["contexts"][0]["ctx"] == ctx["ctx"]
    assert to_a2a_context_message(ctx, "ctx-1")["parts"][0]["data"]["ctx"] == ctx["ctx"]
    assert to_a2a_part(compact)["metadata"]["ctx"] == ctx["ctx"]
    dbirth_metrics = {m["name"]: m["value"] for m in to_sparkplug_dbirth_context(ctx, 1700000000000)["metrics"]}
    assert dbirth_metrics["icsp/ctx"] == ctx["ctx"]
    assert any(m["name"] == "icsp/ctx" for m in to_sparkplug_metrics(compact, 1700000000000)["metrics"])
    print("PASS test_unknown_and_changed_ctx_rejected")


def test_6000_expansion_and_500_length_benchmarks() -> None:
    regs = {n: load_registry(f"{n}@4") for n, _ in PAIRS}
    pols = {n: (load_policy(f"{n}_actions@1") if hp else None) for n, hp in PAIRS}
    ctxs = {
        n: build_context(regs[n], model={"name": "m@1", "p_basis": "calibrated", "base_rate": 0.1}, policy=pols[n])
        for n, _ in PAIRS
    }
    sizes_v09 = {n: [] for n, _ in PAIRS}
    sizes_v09_exp = {n: [] for n, _ in PAIRS}
    counts = {n: 0 for n, _ in PAIRS}

    with open(GOLDEN_PATH, encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            n = rec["domain"]
            reg, pol, ctx = regs[n], pols[n], ctxs[n]
            model = {"name": "m@1", "p_event": rec["p"], "p_basis": "calibrated", "base_rate": 0.1}

            full = encode(reg, rec["vals"], model=model, policy=pol, prev_codes=rec["prev"], experimental=True)
            comp = compact_payload(full, ctx)
            assert expand_payload(comp, {ctx["ctx"]: ctx}) == full

            full_no_x = encode(reg, rec["vals"], model=model, policy=pol, prev_codes=rec["prev"], experimental=False)
            comp_no_x = compact_payload(full_no_x, ctx)
            assert expand_payload(comp_no_x, ctx) == full_no_x

            if counts[n] < 500:
                comp_alias = compress(comp_no_x, reg)
                sizes_v09[n].append(len(json.dumps(comp_alias, ensure_ascii=False, separators=(",", ":"))))
                sizes_v09_exp[n].append(len(json.dumps(comp, ensure_ascii=False, separators=(",", ":"))))
            counts[n] += 1

    print("Length benchmark (500 cases/domain, v0.9 ctx):")
    for n, _ in PAIRS:
        avg = sum(sizes_v09[n]) / len(sizes_v09[n])
        avg_exp = sum(sizes_v09_exp[n]) / len(sizes_v09_exp[n])
        budget = LENGTH_BUDGETS[n]
        print(f"  {n:13s}: v0.9_compact={avg:.1f} (budget <= {budget}) | v0.9+x_ids={avg_exp:.1f}")
        assert avg <= budget, f"{n}: {avg:.1f} > {budget}"
    print("PASS test_6000_expansion_and_500_length_benchmarks (6000/6000 lossless, 4/4 within budget)")


if __name__ == "__main__":
    test_provenance_downgrade_in_context()
    test_unknown_and_changed_ctx_rejected()
    test_6000_expansion_and_500_length_benchmarks()
    print("\nALL STEP 3 CONTEXT TESTS PASSED")
