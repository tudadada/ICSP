"""Step 4 verification: Official Eclipse Tahu Sparkplug B Protobuf round-trip, DBIRTH alias map,
and >256 seq wrap check.

    python tests/test_step4_sparkplug_pb.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from icsp_payload import build_context, compact_payload, encode, load_policy, load_registry  # noqa: E402
from icsp_payload.export.sparkplug import (  # noqa: E402
    decode_sparkplug_protobuf,
    encode_sparkplug_protobuf,
    from_sparkplug_metrics,
    to_sparkplug_dbirth_context,
    to_sparkplug_metrics,
)


def test_sparkplug_protobuf_dbirth_and_300_seq_wrap() -> None:
    reg = load_registry("usgs_estuary@4")
    pol = load_policy("usgs_estuary_actions@1")
    model = {"name": "hgb_water@1", "p_event": 0.31, "p_basis": "calibrated", "base_rate": 0.06}
    ctx = build_context(reg, model=model, policy=pol)

    # 1. DBIRTH protobuf round-trip and alias map extraction
    dbirth = to_sparkplug_dbirth_context(ctx, timestamp_ms=1_796_115_600_000, seq=0)
    dbirth_raw = encode_sparkplug_protobuf(dbirth, alias_only=False)
    dbirth_dec = decode_sparkplug_protobuf(dbirth_raw)
    alias_map = {m["alias"]: m["name"] for m in dbirth_dec["metrics"] if "alias" in m}
    assert alias_map[1] == "icsp/payload" and alias_map[6] == "icsp/ctx"

    # 2. >256 consecutive DDATA messages (300 messages) verifying 0..255 seq wrap and 100% lossless decode
    for seq in range(300):
        full = encode(reg, {"do": 4.8, "temp": 30.6, "cond": 20000.0, "ph": 7.9, "turb": 12.0}, model=model, policy=pol)
        comp = compact_payload(full, ctx)
        sp_dict = to_sparkplug_metrics(comp, timestamp_ms=1_796_115_600_000 + seq * 1000, seq=seq, use_aliases=True)
        wire = encode_sparkplug_protobuf(sp_dict, alias_only=True)
        dec = decode_sparkplug_protobuf(wire, alias_map=alias_map)
        assert dec["seq"] == seq % 256
        rec_payload = from_sparkplug_metrics(dec)
        assert rec_payload == comp
        by_name = {m["name"]: m["value"] for m in dec["metrics"]}
        assert by_name["icsp/n_danger"] == 2
        assert by_name["icsp/action_band"] == 1
        assert by_name["icsp/ctx"] == ctx["ctx"]

    print("PASS test_sparkplug_protobuf_dbirth_and_300_seq_wrap (DBIRTH + 300/300 DDATA lossless)")


if __name__ == "__main__":
    test_sparkplug_protobuf_dbirth_and_300_seq_wrap()
    print("\nALL STEP 4 SPARKPLUG PROTOBUF TESTS PASSED")
