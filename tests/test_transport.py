"""Transport-side tests: file hashing, optional envelope (sign/replay/aliases), A2A and Sparkplug B export.

    python tests/test_transport.py
"""
import copy
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from icsp_payload import encode, load_policy, load_registry, validate_message  # noqa: E402
from icsp_payload.envelope.alias import compress, decompress  # noqa: E402
from icsp_payload.envelope.replay import ReplayGuard  # noqa: E402
from icsp_payload.envelope.sign import unwrap, wrap  # noqa: E402
from icsp_payload.export.a2a import EXTENSION_URI, agent_card_extension, from_a2a_part, to_a2a_message, to_a2a_part  # noqa: E402
from icsp_payload.export.sparkplug import from_sparkplug_metrics, to_sparkplug_metrics  # noqa: E402
from icsp_payload.registry import file_hash  # noqa: E402

WATER = load_registry("usgs_estuary@4")
POL = load_policy("usgs_estuary_actions@1")
VALS = {"do": 4.8, "temp": 30.6, "cond": 20000, "ph": 7.9, "turb": 1e-7}
MODEL = {"name": "hgb_water@1", "p_event": 0.31, "p_basis": "calibrated", "base_rate": 0.083}
KEY = b"test-secret"


def _msg():
    return encode(WATER, VALS, model=MODEL, policy=POL, prev_codes={"water": ["00000", "10000"]})


def test_hash_stable_across_line_endings_and_bom():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "registry", "usgs_estuary@4.json")
    raw = open(path, "rb").read()
    lf = raw.replace(b"\r\n", b"\n")
    crlf = lf.replace(b"\n", b"\r\n")
    assert file_hash(lf) == file_hash(crlf) == file_hash(b"\xef\xbb\xbf" + crlf) == WATER["_hash"]
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "usgs_estuary@4.json")
        open(p, "wb").write(crlf)
        assert load_registry(p)["_hash"] == WATER["_hash"]


def test_envelope_sign_verify_and_tamper():
    env = wrap(_msg(), KEY, sender="node-water", seq=1, ts=1_700_000_000)
    msg, hdr = unwrap(env, KEY)
    assert msg == json.loads(env["payload"]) and hdr["sender"] == "node-water" and len(hdr["idem"]) == 16
    assert validate_message(msg, WATER, POL) == []
    for fld, val in (("payload", env["payload"].replace('"n_danger":2', '"n_danger":0')), ("seq", 2),
                     ("sender", "evil"), ("ts", 1_700_000_001), ("sig", "0" * 64)):
        bad = dict(env, **{fld: val})
        try:
            unwrap(bad, KEY)
        except ValueError:
            continue
        raise AssertionError(f"tamper on {fld} not detected")


def test_envelope_handles_tiny_floats_without_canonicalization():
    # v0.7 canonical.py rendered 1e-7 as "1e-07"; v0.8 signs the bytes actually sent.
    m = encode(WATER, VALS, model={**MODEL, "base_rate": 1e-7, "p_event": 1.5e20 / 1e21}, policy=POL)
    env = wrap(m, KEY, sender="n", seq=1, ts=1_700_000_000)
    assert "1e-07" in env["payload"]          # Python's own rendering; whatever is sent is what is signed
    msg, _ = unwrap(env, KEY)
    assert msg["decision"]["base_rate"] == 1e-7 and msg == m


def test_replay_guard():
    g = ReplayGuard()
    now = 1_700_000_100
    e1 = wrap(_msg(), KEY, sender="n", seq=5, ts=now - 10)
    unwrap(e1, KEY, replay_guard=g, now_ts=now)
    for env, why in ((e1, "replay"), (wrap(_msg(), KEY, sender="n", seq=4, ts=now), "out of order"),
                     (wrap(_msg(), KEY, sender="n", seq=6, ts=now - 1000, ttl=300), "expired"),
                     (wrap(_msg(), KEY, sender="n", seq=7, ts=now + 600), "future")):
        try:
            unwrap(env, KEY, replay_guard=g, now_ts=now)
        except ValueError:
            continue
        raise AssertionError(f"{why} not rejected")
    unwrap(wrap(_msg(), KEY, sender="other", seq=1, ts=now), KEY, replay_guard=g, now_ts=now)


def test_numeric_alias_roundtrip():
    m = _msg()
    c = compress(m, WATER)
    assert set(c["nets"][0]["body"]) == {"w1", "w2", "w3", "w4", "w5"}
    assert decompress(c, WATER) == m
    # Finding: with already-short registry ids (do, ph, temp…) numeric aliases save nothing,
    # which is why they are optional and off by default. Only check they never break round-trip.
    icu = load_registry("icu_sepsis@4")
    mi = encode(icu, {"lactate": 3.1, "wbc_dev": 5, "glucose": 150, "temp_dev": 1.2, "fio2": 0.5, "paco2": 30})
    assert decompress(compress(mi, icu), icu) == mi


def test_a2a_part_and_card():
    m = _msg()
    part = to_a2a_part(m)
    assert part["mediaType"] == "application/vnd.icsp.payload+json" and "kind" not in part
    assert from_a2a_part(part) == m
    msg = to_a2a_message(m, "uuid-1", text="water state")
    assert msg["parts"][0] == {"text": "water state"} and msg["parts"][1]["data"] == m
    ext = agent_card_extension([WATER], [POL])
    assert ext["uri"] == EXTENSION_URI and ext["params"]["registries"][0]["hash"] == WATER["_hash"]
    try:
        from_a2a_part({"data": m, "mediaType": "application/json"})
        raise AssertionError("wrong media type accepted")
    except ValueError:
        pass


def test_sparkplug_metrics():
    m = _msg()
    sp = to_sparkplug_metrics(m, timestamp_ms=1_700_000_000_000, seq=257)
    names = {x["name"]: x for x in sp["metrics"]}
    assert sp["seq"] == 1
    assert names["icsp/n_danger"]["value"] == 2 and names["icsp/n_danger"]["datatype"] == "Int32"
    assert names["icsp/action_band"]["value"] == 1 and names["icsp/p_basis"]["value"] == "calibrated"
    assert names["icsp/net/water/code"]["value"] == m["nets"][0]["code"]
    assert from_sparkplug_metrics(sp) == m
    assert validate_message(from_sparkplug_metrics(copy.deepcopy(sp)), WATER, POL) == []


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"\n{len(fns)}/{len(fns)} transport tests passed")
