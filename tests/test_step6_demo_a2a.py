"""Step 6 (Gate G2) verification: 720-hour USGS A2A replay, 5/5 fault injections, 0 AUTO_ACTION,
100% human review audit trail.

    python tests/test_step6_demo_a2a.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from demo_a2a.run_demo import run_demo  # noqa: E402


def test_step6_gate_g2() -> None:
    s = run_demo(interactive=False)
    assert s["total_720"] == 720
    assert s["auto_action_count"] == 0
    assert s["propose_reviewed"] == s["propose_total"]
    assert s["all_faults_matched"] is True
    assert os.path.exists(os.path.join(ROOT, "demo_a2a", "audit_log.jsonl"))
    print("PASS test_step6_gate_g2 (720/720 A2A, 0 AUTO_ACTION, 5/5 fault injections)")


if __name__ == "__main__":
    test_step6_gate_g2()
    print("\nALL STEP 6 (GATE G2) TESTS PASSED")
