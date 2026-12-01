"""Step 7 (Experiment D) verification tests."""
import hashlib
import json
import os
import sys

import jsonschema

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from icsp_payload import load_policy  # noqa: E402


def test_step7_experiment_d_artifacts_and_integrity():
    # 1. Preregistration SHA-256 lock matches
    prereg_bytes = open(os.path.join(ROOT, "experiments", "preregistration_D.md"), "rb").read()
    actual_sha = hashlib.sha256(prereg_bytes).hexdigest()
    recorded_sha = open(os.path.join(ROOT, "experiments", "preregistration_D.sha256"), "r", encoding="utf-8").read().split()[0]
    assert actual_sha == recorded_sha

    # 2. Policy v2 validates against policy.schema.json
    pol_v2 = load_policy("usgs_estuary_actions@2")
    schema = json.load(open(os.path.join(ROOT, "schemas", "policy.schema.json"), "r", encoding="utf-8"))
    jsonschema.validate(pol_v2, schema)
    assert pol_v2["auto_action_allowed"] is False
    assert pol_v2["p_basis_accepted"] == ["calibrated"]

    # 3. Experiment D results file matches locked preregistration & thresholds
    res = json.load(open(os.path.join(ROOT, "experiments", "experiment_d_results.json"), "r", encoding="utf-8"))
    assert res["prereg_sha256"] == actual_sha
    assert res["test_n"] == 5622
    assert res["ece_cal"] <= 0.05
    assert res["brier_diff_ci95"][1] < 0.0
    assert res["step6_720h_2026"]["v2_fn_in_pass"] == 0
    print(f"PASS test_step7_experiment_d_artifacts_and_integrity (ECE={res['ece_cal']}, Brier_diff={res['brier_diff_cal_minus_base']})")


def test_step7_experiment_d2_artifacts_and_integrity():
    prereg2 = open(os.path.join(ROOT, "experiments", "preregistration_D2.md"), "rb").read()
    actual_sha2 = hashlib.sha256(prereg2).hexdigest()
    recorded_sha2 = open(os.path.join(ROOT, "experiments", "preregistration_D2.sha256"), "r", encoding="utf-8").read().split()[0]
    assert actual_sha2 == recorded_sha2
    res2 = json.load(open(os.path.join(ROOT, "experiments", "experiment_d2_results.json"), "r", encoding="utf-8"))
    assert res2["prereg_sha256"] == actual_sha2
    v = res2["vermilion_07386880_locked_test"]
    assert v["rolling_platt_ece"] <= 0.05
    assert v["rolling_platt_slope"]["ci95_low"] <= 1.0 <= v["rolling_platt_slope"]["ci95_high"]
    assert v["brier_diff_ci95"][1] < 0.0
    print(f"PASS test_step7_experiment_d2_artifacts_and_integrity (Vermilion ECE={v['rolling_platt_ece']}, slope={v['rolling_platt_slope']['slope']})")


if __name__ == "__main__":
    test_step7_experiment_d_artifacts_and_integrity()
    test_step7_experiment_d2_artifacts_and_integrity()
    print("\nALL STEP 7 (EXPERIMENT D & D2) TESTS PASSED")
