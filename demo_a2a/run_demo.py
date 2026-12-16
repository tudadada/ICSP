"""Send 720 synthetic hourly observations over local HTTP JSON-RPC A2A,
check five failure scenarios, and report routing metrics.

    python demo_a2a/run_demo.py
    python demo_a2a/run_demo.py --interactive    (prompt human reviewer on PROPOSE_ACTION)
"""
import argparse
import copy
import json
import os
import statistics
import sys
import threading
import urllib.request
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from demo_a2a.agent_a import prepare_session_and_messages, send_a2a_http, synthetic_stream  # noqa: E402
from demo_a2a.agent_b import CoordinatorAgent, start_http_server  # noqa: E402
from icsp_payload import compact_payload, encode  # noqa: E402
from icsp_payload.export.a2a import to_a2a_message  # noqa: E402


def _interactive_reviewer(payload_v08: dict, rr: dict) -> dict:
    dec = payload_v08["decision"]
    print(f"\n[HUMAN REVIEW REQUIRED] as_of={payload_v08.get('as_of')} | action_band={rr['action_band']} | "
          f"p_event={dec.get('p_event')} | n_danger={dec['n_danger']} | reasons={rr['reasons']}")
    ans = input("Decision ([a]pprove / [r]eject / note): ").strip() or "pending"
    return {"decision": ans, "reviewer": "interactive_operator"}


def run_demo(interactive: bool = False, audit_path=None) -> dict:
    stream = synthetic_stream()
    reg, pol, ctx, msgs = prepare_session_and_messages(stream)
    if audit_path is not None:
        with open(audit_path, "x", encoding="utf-8"):
            pass

    fail_tier2 = {"active": False}

    def tier2_handler(payload_v08: dict, rr: dict) -> dict:
        if fail_tier2["active"]:
            raise RuntimeError("Simulated Tier-2 LLM timeout (429/503)")
        dec = payload_v08["decision"]
        return {"analyst": "tier2_demo", "n_danger": dec["n_danger"], "p_event": dec.get("p_event")}

    coord = CoordinatorAgent(
        reg=reg,
        policy=pol,
        ctx_store={ctx["ctx"]: ctx},
        tier2_fn=tier2_handler,
        review_fn=_interactive_reviewer if interactive else None,
        audit_path=audit_path,
    )
    server = start_http_server(coord, host="127.0.0.1", port=0)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        # Verify AgentCard served cleanly over HTTP
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/.well-known/agent-card.json", timeout=5) as resp:
            card = json.loads(resp.read().decode("utf-8"))
        assert card["capabilities"]["extensions"][0]["params"]["contexts"][0]["ctx"] == ctx["ctx"]

        url = f"http://127.0.0.1:{port}/a2a"
        assert any(interface["url"] == url for interface in card["supportedInterfaces"])
        results_720 = [send_a2a_http(url, m, rpc_id=f"r-{i}") for i, m in enumerate(msgs)]

        # Fault-injection verification (separate tagged probes after 720-hour replay)
        fault_table = []

        # 1. Tampered n_danger -> REJECT_INVALID
        m_tamper = copy.deepcopy(msgs[0])
        m_tamper["parts"][0]["data"]["decision"]["n_danger"] = 99
        r_tamper = send_a2a_http(url, m_tamper, rpc_id="fault-tamper")
        fault_table.append(("tampered_payload", "REJECT_INVALID", r_tamper["route"]))

        # 2. Unknown reg_hash (v0.8 full) -> REJECT_INVALID
        full_bad_hash = encode(reg, stream[0][1], model={"name": "demo_scenario@1", "p_event": 0.1, "p_basis": "calibrated", "base_rate": 0.06}, policy=pol)
        full_bad_hash["reg_hash"] = "deadbeefdeadbeef"
        r_hash = send_a2a_http(url, to_a2a_message(full_bad_hash, "fault-hash"), rpc_id="fault-hash")
        fault_table.append(("unknown_reg_hash", "REJECT_INVALID", r_hash["route"]))

        # 3. Majority missing (<50% observed) -> ESCALATE_MISSING
        miss_full = encode(reg, {"do": 8.0, "temp": 22.0}, model={"name": "demo_scenario@1", "p_event": 0.1, "p_basis": "calibrated", "base_rate": 0.06}, policy=pol)
        r_miss = send_a2a_http(url, to_a2a_message(compact_payload(miss_full, ctx), "fault-miss"), rpc_id="fault-miss")
        fault_table.append(("majority_missing", "ESCALATE_MISSING", r_miss["route"]))

        # 4. Stuck sensor (>= 6 identical ticks) -> LLM_DEEP_INSPECT (sensor_stuck)
        stuck_vals = {"do": 9.1, "temp": 20.1, "cond": 15000.0, "ph": 8.2, "turb": 10.0}
        r_stuck = None
        for k in range(6):
            sf = encode(reg, stuck_vals, model={"name": "demo_scenario@1", "p_event": 0.03, "p_basis": "calibrated", "base_rate": 0.06}, policy=pol, as_of=f"stuck-{k}")
            r_stuck = send_a2a_http(url, to_a2a_message(compact_payload(sf, ctx), f"fault-stuck-{k}"), rpc_id=f"fault-stuck-{k}")
        fault_table.append(("stuck_sensor_6x", "LLM_DEEP_INSPECT", r_stuck["route"]))

        # 5. Tier-2 outage (3 failures -> circuit opens -> DEGRADED_FALLBACK)
        fail_tier2["active"] = True
        for k in range(3):
            send_a2a_http(url, msgs[0], rpc_id=f"fault-t2err-{k}")
        r_cb = send_a2a_http(url, msgs[0], rpc_id="fault-cb")
        fault_table.append(("tier2_circuit_breaker", "DEGRADED_FALLBACK", r_cb["route"]))
    finally:
        server.shutdown()
        server.server_close()

    route_counts = Counter(r["route"] for r in results_720)
    latencies = sorted(r["routing_ms"] for r in results_720)
    p95_idx = min(len(latencies) - 1, int(0.95 * len(latencies)))
    propose_rows = [r for r in results_720 if r["route"] == "PROPOSE_ACTION"]
    propose_reviewed = sum(1 for r in propose_rows if r["human_review"] is not None)
    inspect_n = route_counts["LLM_DEEP_INSPECT"]

    summary = {
        "data_source": "synthetic",
        "review_mode": "interactive" if interactive else "simulated",
        "total_720": len(results_720),
        "routes_720": dict(route_counts),
        "auto_action_count": route_counts["AUTO_ACTION"],
        "propose_total": len(propose_rows),
        "propose_reviewed": propose_reviewed,
        "tier2_route_pct": round(100.0 * inspect_n / len(results_720), 2),
        "tier1_filtered_pct": round(100.0 * (len(results_720) - inspect_n) / len(results_720), 2),
        "latency_median_ms": round(statistics.median(latencies), 3),
        "latency_p95_ms": round(latencies[p95_idx], 3),
        "fault_injection": fault_table,
        "all_faults_matched": all(exp == act for _, exp, act in fault_table),
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--interactive", action="store_true")
    ap.add_argument("--audit", help="Write to a new JSONL audit file")
    args = ap.parse_args()
    run_demo(interactive=args.interactive, audit_path=args.audit)
