"""Agent A — Water Station Monitor replaying 30 days (720 hourly points) of real USGS data over A2A v1.0."""
import json
import os
import urllib.request
from typing import List, Tuple

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from icsp_payload import build_context, compact_payload, encode, load_policy, load_registry
from icsp_payload.export.a2a import A2A_EXTENSIONS_HEADER, EXTENSION_URI, to_a2a_message

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
V07_ROOT = os.path.join(os.path.dirname(ROOT), "Fuzzy_IChing_V5_Recession_EWS")


def load_720h_usgs_stream(data_dir: str) -> List[Tuple[str, dict, float]]:
    """Load 720 consecutive out-of-sample hourly USGS observations (from 2025-01-01 onwards)."""
    import sys
    if V07_ROOT not in sys.path:
        sys.path.insert(0, V07_ROOT)
    from icsp.h78 import h78_build as H78B  # noqa: E402

    df = pd.read_csv(os.path.join(data_dir, "usgs_water", "hackberry_073802512_hourly.csv"))
    for c in H78B.WATER_COLS.values():
        df[c] = df[c].ffill(limit=6)
    df["do_chg6"] = df["do_mgl"] - df["do_mgl"].shift(6)
    df["do_chg24"] = df["do_mgl"] - df["do_mgl"].shift(24)
    df["do_range24"] = df["do_mgl"].rolling(24).max() - df["do_mgl"].rolling(24).min()
    ts = pd.to_datetime(df["time"])
    for nm, v, per in [("hod", ts.dt.hour, 24.0), ("doy", ts.dt.dayofyear, 365.25)]:
        df[f"{nm}_sin"], df[f"{nm}_cos"] = np.sin(2 * np.pi * v / per), np.cos(2 * np.pi * v / per)
    do = df["do_mgl"].values
    y = np.full(len(df), np.nan)
    for i in range(len(df) - 12):
        seg = do[i + 1 : i + 13]
        if np.all(np.isfinite(seg)):
            y[i] = float(seg.min() < 5.0)
    df["y"] = y
    feats = list(H78B.WATER_COLS.values()) + ["do_chg6", "do_chg24", "do_range24", "hod_sin", "hod_cos", "doy_sin", "doy_cos"]
    ok = df[feats + ["y"]].notna().all(axis=1)
    tr = df[ok & (df["time"] < "2025-01-01")]
    sc = StandardScaler().fit(tr[feats])
    lr = LogisticRegression(C=0.2, max_iter=3000).fit(sc.transform(tr[feats]), tr["y"].astype(int))
    te_idx = df.index[ok & (df["time"] >= "2025-01-01") & (df.index >= 24)][:720]
    probs = lr.predict_proba(sc.transform(df.loc[te_idx, feats]))[:, 1]
    out = []
    for idx, p in zip(te_idx, probs):
        vals = {aid: float(df.at[idx, col]) for aid, col in H78B.WATER_COLS.items()}
        out.append((str(df.at[idx, "time"]), vals, float(p)))
    assert len(out) == 720, f"Expected 720 hourly points, got {len(out)}"
    return out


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
    ctx = build_context(reg, model={"name": "hgb_water@1", "p_basis": "calibrated", "base_rate": 0.06}, policy=pol)
    msgs = []
    for i, (ts_str, vals, p) in enumerate(stream):
        full = encode(reg, vals, model={"name": "hgb_water@1", "p_event": round(p, 4), "p_basis": "calibrated", "base_rate": 0.06},
                      policy=pol, as_of=ts_str.replace(" ", "T") + "Z")
        comp = compact_payload(full, ctx)
        msgs.append(to_a2a_message(comp, message_id=f"usgs-{i+1:04d}", role="ROLE_AGENT"))
    return reg, pol, ctx, msgs
