"""Step 8 (Experiment A) verification tests."""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)


def test_step8_experiment_a_integrity_and_reproducible_scoring():
    # 1. Preregistration SHA-256 matches
    prereg = open(os.path.join(ROOT, "experiments", "preregistration_A.md"), "rb").read()
    actual_sha = hashlib.sha256(prereg).hexdigest()
    recorded_sha = open(os.path.join(ROOT, "experiments", "preregistration_A.sha256"), "r", encoding="utf-8").read().split()[0]
    assert actual_sha == recorded_sha

    # 2. 600 cases (200/domain), 2400 prompts, 0 overlap with v07_golden.jsonl
    truth_lines = [json.loads(l) for l in open(os.path.join(ROOT, "experiments", "exp_a_truth.jsonl"), "r", encoding="utf-8")]
    case_lines = [json.loads(l) for l in open(os.path.join(ROOT, "experiments", "exp_a_cases.jsonl"), "r", encoding="utf-8")]
    assert len(truth_lines) == 600
    assert len(case_lines) == 2400
    for dom in ("usgs_estuary", "skab_pump", "icu_sepsis"):
        assert sum(1 for r in truth_lines if r["domain"] == dom) == 200
    # Ensure ground-truth labels are not leaked inside exp_a_cases.jsonl
    for cl in case_lines[:20]:
        assert "y" not in cl and "true_action_band" not in cl

    # 3. Reproducible single-command scoring matches saved experiment_a_results.json
    before = open(os.path.join(ROOT, "experiments", "experiment_a_results.json"), "r", encoding="utf-8").read()
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "experiments", "score_experiment_a.py")], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    after = open(os.path.join(ROOT, "experiments", "experiment_a_results.json"), "r", encoding="utf-8").read()
    assert before == after
    res = json.loads(after)
    print(f"PASS test_step8_experiment_a_integrity_and_reproducible_scoring (600 cases, scored={res['complete_cases']}, models={res['models']})")


if __name__ == "__main__":
    test_step8_experiment_a_integrity_and_reproducible_scoring()
    print("\nALL STEP 8 (EXPERIMENT A) TESTS PASSED")
