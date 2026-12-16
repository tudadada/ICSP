"""Map an ICSP v0.8/v0.9 payload onto Sparkplug B metrics and official Eclipse Tahu Protobuf wire format.

The ICSP payload travels in ONE String metric 'icsp/payload'. Numeric metrics are copied out
so SCADA/historians can trend them without parsing JSON. ICSP does not add its own aliases:
Sparkplug's metric aliasing (declared in NBIRTH/DBIRTH) compresses names on the wire.
"""
import json
from typing import Dict, Optional

from . import sparkplug_b_pb2 as _spb

PAYLOAD_METRIC = "icsp/payload"
_DT = {"Int32": 3, "Double": 10, "Boolean": 11, "String": 12}
_DT_REV = {v: k for k, v in _DT.items()}


def _metric(name: str, datatype: str, value, ts: int, alias: Optional[int] = None) -> dict:
    m = {"name": name, "timestamp": ts, "datatype": datatype, "value": value}
    if alias is not None:
        m["alias"] = int(alias)
    return m


def to_sparkplug_dbirth_context(ctx: dict, timestamp_ms: int, seq: int = 0) -> dict:
    """Declare ICSP v0.9 provenance context and standard aliases inside a Sparkplug B DBIRTH payload."""
    return {
        "timestamp": timestamp_ms,
        "seq": int(seq) % 256,
        "metrics": [
            _metric(PAYLOAD_METRIC, "String", "", timestamp_ms, alias=1),
            _metric("icsp/n_danger", "Int32", 0, timestamp_ms, alias=2),
            _metric("icsp/n_obs", "Int32", 0, timestamp_ms, alias=3),
            _metric("icsp/p_event", "Double", 0.0, timestamp_ms, alias=4),
            _metric("icsp/action_band", "Int32", 0, timestamp_ms, alias=5),
            _metric("icsp/ctx", "String", ctx["ctx"], timestamp_ms, alias=6),
            _metric("icsp/ctx_json", "String", json.dumps(ctx, ensure_ascii=False, separators=(",", ":")), timestamp_ms, alias=7),
            _metric("icsp/registry", "String", ctx["registry"], timestamp_ms, alias=8),
            _metric("icsp/reg_hash", "String", ctx["reg_hash"], timestamp_ms, alias=9),
        ],
    }


def to_sparkplug_metrics(msg: dict, timestamp_ms: int, seq: Optional[int] = None, use_aliases: bool = False) -> dict:
    dec = msg["decision"]
    metrics = [
        _metric(PAYLOAD_METRIC, "String", json.dumps(msg, ensure_ascii=False, separators=(",", ":")), timestamp_ms, alias=1 if use_aliases else None),
        _metric("icsp/n_danger", "Int32", int(dec["n_danger"]), timestamp_ms, alias=2 if use_aliases else None),
        _metric("icsp/n_obs", "Int32", int(dec["n_obs"]), timestamp_ms, alias=3 if use_aliases else None),
    ]
    if "p_event" in dec:
        metrics.append(_metric("icsp/p_event", "Double", float(dec["p_event"]), timestamp_ms, alias=4 if use_aliases else None))
        if "p_basis" in dec:
            metrics.append(_metric("icsp/p_basis", "String", dec["p_basis"], timestamp_ms))
    if "action_band" in dec:
        metrics.append(_metric("icsp/action_band", "Int32", int(dec["action_band"]), timestamp_ms, alias=5 if use_aliases else None))
    if "ctx" in msg:
        metrics.append(_metric("icsp/ctx", "String", msg["ctx"], timestamp_ms, alias=6 if use_aliases else None))
    if "reg_hash" in msg:
        metrics.append(_metric("icsp/reg_hash", "String", msg["reg_hash"], timestamp_ms, alias=9 if use_aliases else None))
    if dec.get("worst_net"):
        metrics.append(_metric("icsp/worst_net", "String", dec["worst_net"], timestamp_ms))
    for n in msg["nets"]:
        metrics.append(_metric(f"icsp/net/{n['id']}/code", "String", n["code"], timestamp_ms))
    out = {"timestamp": timestamp_ms, "metrics": metrics}
    if seq is not None:
        out["seq"] = int(seq) % 256
    return out


def encode_sparkplug_protobuf(sp_dict: dict, alias_only: bool = False) -> bytes:
    """Serialize a Sparkplug dict (DBIRTH or DDATA) to official Eclipse Tahu Sparkplug B Protobuf bytes."""
    pb = _spb.Payload()
    pb.timestamp = int(sp_dict["timestamp"])
    if "seq" in sp_dict:
        pb.seq = int(sp_dict["seq"]) % 256
    for m in sp_dict.get("metrics", []):
        pm = pb.metrics.add()
        if m.get("alias") is not None:
            pm.alias = int(m["alias"])
        if not alias_only or m.get("alias") is None:
            pm.name = str(m["name"])
        pm.timestamp = int(m["timestamp"])
        dt_str = m["datatype"]
        pm.datatype = _DT[dt_str]
        val = m["value"]
        if dt_str == "Int32":
            pm.int_value = int(val)
        elif dt_str == "Double":
            pm.double_value = float(val)
        elif dt_str == "Boolean":
            pm.boolean_value = bool(val)
        else:
            pm.string_value = str(val)
    return pb.SerializeToString()


def decode_sparkplug_protobuf(raw: bytes, alias_map: Optional[Dict[int, str]] = None) -> dict:
    """Decode official Sparkplug B Protobuf bytes back to metric dict (resolving aliases if given)."""
    pb = _spb.Payload()
    pb.ParseFromString(raw)
    metrics = []
    for pm in pb.metrics:
        name = pm.name or (alias_map.get(pm.alias, f"alias:{pm.alias}") if alias_map else f"alias:{pm.alias}")
        dt_str = _DT_REV.get(pm.datatype, "String")
        if dt_str == "Int32":
            val = pm.int_value
        elif dt_str == "Double":
            val = pm.double_value
        elif dt_str == "Boolean":
            val = pm.boolean_value
        else:
            val = pm.string_value
        item = {"name": name, "timestamp": int(pm.timestamp), "datatype": dt_str, "value": val}
        if pm.HasField("alias"):
            item["alias"] = int(pm.alias)
        metrics.append(item)
    out = {"timestamp": int(pb.timestamp), "metrics": metrics}
    if pb.HasField("seq"):
        out["seq"] = int(pb.seq)
    return out


def from_sparkplug_metrics(payload: dict) -> dict:
    for m in payload.get("metrics", []):
        if m.get("name") == PAYLOAD_METRIC:
            return json.loads(m["value"])
    raise ValueError(f"No {PAYLOAD_METRIC!r} metric in Sparkplug payload")
