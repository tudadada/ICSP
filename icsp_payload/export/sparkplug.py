"""Map an ICSP v0.8 payload onto Sparkplug B metrics (dict form of the Sparkplug Payload message).

The ICSP payload travels in ONE String metric 'icsp/payload'. A few numeric metrics are copied out
so SCADA/historians can trend them without parsing JSON. ICSP does not add its own aliases:
Sparkplug's metric aliasing (declared in NBIRTH/DBIRTH) already compresses names on the wire.
Protobuf encoding is left to the site's Sparkplug library (e.g. Eclipse Tahu) — no dependency here.
"""
import json
from typing import Optional

PAYLOAD_METRIC = "icsp/payload"


def _metric(name: str, datatype: str, value, ts: int) -> dict:
    return {"name": name, "timestamp": ts, "datatype": datatype, "value": value}


def to_sparkplug_dbirth_context(ctx: dict, timestamp_ms: int, seq: int = 0) -> dict:
    """Declare ICSP v0.9 provenance context inside a Sparkplug B DBIRTH payload."""
    return {
        "timestamp": timestamp_ms,
        "seq": int(seq) % 256,
        "metrics": [
            _metric("icsp/ctx", "String", ctx["ctx"], timestamp_ms),
            _metric("icsp/ctx_json", "String", json.dumps(ctx, ensure_ascii=False, separators=(",", ":")), timestamp_ms),
            _metric("icsp/registry", "String", ctx["registry"], timestamp_ms),
            _metric("icsp/reg_hash", "String", ctx["reg_hash"], timestamp_ms),
        ],
    }


def to_sparkplug_metrics(msg: dict, timestamp_ms: int, seq: Optional[int] = None) -> dict:
    dec = msg["decision"]
    metrics = [
        _metric(PAYLOAD_METRIC, "String", json.dumps(msg, ensure_ascii=False, separators=(",", ":")), timestamp_ms),
        _metric("icsp/n_danger", "Int32", int(dec["n_danger"]), timestamp_ms),
        _metric("icsp/n_obs", "Int32", int(dec["n_obs"]), timestamp_ms),
    ]
    if "reg_hash" in msg:
        metrics.append(_metric("icsp/reg_hash", "String", msg["reg_hash"], timestamp_ms))
    if "ctx" in msg:
        metrics.append(_metric("icsp/ctx", "String", msg["ctx"], timestamp_ms))
    if "p_event" in dec:
        metrics.append(_metric("icsp/p_event", "Double", float(dec["p_event"]), timestamp_ms))
        if "p_basis" in dec:
            metrics.append(_metric("icsp/p_basis", "String", dec["p_basis"], timestamp_ms))
    if "action_band" in dec:
        metrics.append(_metric("icsp/action_band", "Int32", int(dec["action_band"]), timestamp_ms))
    if dec.get("worst_net"):
        metrics.append(_metric("icsp/worst_net", "String", dec["worst_net"], timestamp_ms))
    for n in msg["nets"]:
        metrics.append(_metric(f"icsp/net/{n['id']}/code", "String", n["code"], timestamp_ms))
    out = {"timestamp": timestamp_ms, "metrics": metrics}
    if seq is not None:
        out["seq"] = int(seq) % 256  # Sparkplug sequence numbers wrap at 256
    return out


def from_sparkplug_metrics(payload: dict) -> dict:
    for m in payload.get("metrics", []):
        if m.get("name") == PAYLOAD_METRIC:
            return json.loads(m["value"])
    raise ValueError(f"No {PAYLOAD_METRIC!r} metric in Sparkplug payload")
