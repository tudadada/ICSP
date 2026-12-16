"""Agent A for the synthetic 720-hour A2A transport demo."""
import json
import urllib.request
from typing import List, Tuple

from datetime import datetime, timedelta, timezone

from icsp_payload import build_context, compact_payload, encode, load_policy, load_registry
from icsp_payload.export.a2a import A2A_EXTENSIONS_HEADER, EXTENSION_URI, to_a2a_message

def synthetic_stream() -> List[Tuple[str, dict, float]]:
    """Generate repeatable hourly scenarios for the offline transport demo."""
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    conditions = [(7.8, .24), (8.8, .02), (4.4, .75), (8.5, .03)]
    stream = []
    for hour in range(720):
        oxygen, probability = conditions[(hour // 12) % len(conditions)]
        values = {
            "do": oxygen + (hour % 5) * .04,
            "temp": 21 + (hour % 7) * .1,
            "cond": 18000 + (hour % 11) * 100,
            "ph": 8.2 + (hour % 5) * .01,
            "turb": 12 + (hour % 9),
        }
        timestamp = (start + timedelta(hours=hour)).isoformat().replace("+00:00", "Z")
        stream.append((timestamp, values, probability))
    return stream


def send_a2a_http(url: str, a2a_msg: dict, rpc_id: str) -> dict:
    req_body = json.dumps({"jsonrpc": "2.0", "id": rpc_id, "method": "message/send", "params": {"message": a2a_msg}}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=req_body,
        headers={"Content-Type": "application/json", A2A_EXTENSIONS_HEADER: EXTENSION_URI},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))["result"]


def prepare_session_and_messages(stream: List[Tuple[str, dict, float]]):
    reg = load_registry("usgs_estuary@4")
    pol = load_policy("usgs_estuary_actions@1")
    ctx = build_context(reg, model={"name": "demo_scenario@1", "p_basis": "calibrated", "base_rate": 0.06}, policy=pol)
    msgs = []
    for i, (ts_str, vals, p) in enumerate(stream):
        full = encode(reg, vals, model={"name": "demo_scenario@1", "p_event": round(p, 4), "p_basis": "calibrated", "base_rate": 0.06},
                      policy=pol, as_of=ts_str)
        comp = compact_payload(full, ctx)
        msgs.append(to_a2a_message(comp, message_id=f"usgs-{i+1:04d}", role="ROLE_AGENT"))
    return reg, pol, ctx, msgs
