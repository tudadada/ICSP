"""Run every ICSP v0.8 test suite and the v0.7 parity check.

    python run_tests.py              (parity uses ../Fuzzy_IChing_V5_Recession_EWS if present)
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "tests/test_payload.py",
    "tests/test_transport.py",
    "tests/test_step1_schemas.py",
    "tests/test_a2a_v1_roundtrip.py",
    "tests/test_step3_context.py",
    "tests/test_step4_sparkplug_pb.py",
    "tests/test_step5_conformance.py",
    "tests/test_step6_demo_a2a.py",
    "tests/test_step7_experiment_d.py",
    "tests/test_step8_experiment_a.py",
    "tests/test_parity_v07.py",
]

if __name__ == "__main__":
    failed = []
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for s in SUITES:
        print(f"\n===== {s} =====", flush=True)
        args = [sys.executable, os.path.join(HERE, s)] + (["1500"] if "parity" in s else [])
        rc = subprocess.call(args, cwd=HERE, env=env)
        if rc:
            failed.append(s)
    print("\nALL SUITES PASSED" if not failed else f"\nFAILED: {failed}")
    sys.exit(1 if failed else 0)
