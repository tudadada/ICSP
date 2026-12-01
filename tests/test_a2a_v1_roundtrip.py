"""Step 2 verification: Official A2A v1.0 (a2a-sdk 1.0.3) round-trip, extension activation,
AgentCard parsing, and 5-route TaskState mapping.

    python tests/test_a2a_v1_roundtrip.py
"""
import json
import os
import random
import sys

import a2a.types as T
from google.protobuf.json_format import MessageToDict, ParseDict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from icsp_payload import encode, load_policy, load_registry, route_message  # noqa: E402
from icsp_payload.encode import MEDIA_TYPE  # noqa: E402
from icsp_payload.export.a2a import (  # noqa: E402
    A2A_EXTENSIONS_HEADER,
    EXTENSION_URI,
    build_agent_card,
    build_response_message,
    from_a2a_part,
    route_to_task_state,
    to_a2a_message,
)


def test_official_sdk_parses_all_domain_examples() -> None:
    odir = os.path.join(ROOT, "examples", "out")
    regs = [load_registry(f"{n}@4") for n in ("usgs_estuary", "icu_sepsis", "skab_pump", "us_macro")]
    pols = [load_policy(f"{n}_actions@1") for n in ("usgs_estuary", "icu_sepsis", "skab_pump")]

    card_dict = build_agent_card("ICSP Agent", "State handoff", "https://example.org/a2a", regs, pols)
    card_pb = ParseDict(card_dict, T.AgentCard())
    assert card_pb.capabilities.extensions[0].uri == EXTENSION_URI

    for name in ("usgs_estuary", "icu_sepsis", "skab_pump", "us_macro"):
        msg_dict = json.load(open(os.path.join(odir, f"{name}.a2a_message.json"), encoding="utf-8"))
        msg_pb = ParseDict(msg_dict, T.Message())
        assert msg_pb.role == T.Role.ROLE_AGENT
        assert EXTENSION_URI in msg_pb.extensions
    print("PASS test_official_sdk_parses_all_domain_examples (4/4 domains + AgentCard)")


def test_1000_random_payload_roundtrip() -> None:
    rng = random.Random(20261203)
    regs = [load_registry(f"{n}@4") for n in ("usgs_estuary", "icu_sepsis", "skab_pump", "us_macro")]
    pols = {
        "usgs_estuary@4": load_policy("usgs_estuary_actions@1"),
        "icu_sepsis@4": load_policy("icu_sepsis_actions@1"),
        "skab_pump@4": load_policy("skab_pump_actions@1"),
        "us_macro@4": None,
    }
    for i in range(1000):
        reg = regs[i % len(regs)]
        pol = pols[reg["registry"]]
        vals = {
            ax["id"]: ax["center"] + rng.gauss(0, 1.5) * ax["scale_low"]
            for net in reg["nets"]
            for ax in net["axes"]
            if rng.random() > 0.15
        }
        p = round(rng.random(), 3)
        msg = encode(reg, vals, model={"name": "m@1", "p_event": p, "p_basis": "calibrated", "base_rate": 0.1}, policy=pol)
        a2a_dict = to_a2a_message(msg, message_id=f"rt-{i}")
        pb = ParseDict(a2a_dict, T.Message())
        rt_dict = MessageToDict(pb)
        recovered = from_a2a_part(rt_dict["parts"][0])
        assert recovered == msg, f"Mismatch at {i}"
    print("PASS test_1000_random_payload_roundtrip (1000/1000 lossless)")


def test_extension_activation_and_task_states() -> None:
    reg = load_registry("usgs_estuary@4")
    pol = load_policy("usgs_estuary_actions@1")
    msg = encode(reg, {"do": 8.0, "temp": 22.0, "cond": 15000.0, "ph": 8.2, "turb": 10.0},
                 model={"name": "m@1", "p_event": 0.05, "p_basis": "calibrated", "base_rate": 0.06}, policy=pol)

    with_ext = build_response_message(msg, "m1", {A2A_EXTENSIONS_HEADER: EXTENSION_URI}, "safe")
    assert any(p.get("mediaType") == MEDIA_TYPE for p in with_ext["parts"])

    without_ext = build_response_message(msg, "m2", {}, "safe")
    assert all("mediaType" not in p for p in without_ext["parts"])
    assert without_ext["parts"] == [{"text": "safe"}]

    # Verify all 5 router routes map to valid A2A v1.0 TaskState enums
    expected_states = {
        "PASS": T.TaskState.TASK_STATE_COMPLETED,
        "LLM_DEEP_INSPECT": T.TaskState.TASK_STATE_WORKING,
        "PROPOSE_ACTION": T.TaskState.TASK_STATE_INPUT_REQUIRED,
        "ESCALATE_MISSING": T.TaskState.TASK_STATE_INPUT_REQUIRED,
        "REJECT_INVALID": T.TaskState.TASK_STATE_REJECTED,
    }
    for route_name, enum_val in expected_states.items():
        ts_name = route_to_task_state(route_name)
        assert getattr(T.TaskState, ts_name) == enum_val

    # Also verify live router outputs map cleanly
    rr_pass = route_message(msg, reg, pol)
    assert route_to_task_state(rr_pass["route"]) == "TASK_STATE_COMPLETED"
    print("PASS test_extension_activation_and_task_states (5/5 routes + A2A-Extensions)")


if __name__ == "__main__":
    test_official_sdk_parses_all_domain_examples()
    test_1000_random_payload_roundtrip()
    test_extension_activation_and_task_states()
    print("\nALL STEP 2 A2A v1.0 TESTS PASSED")
