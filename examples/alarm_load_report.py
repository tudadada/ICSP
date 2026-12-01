"""Measure real alarm load on SKAB (30,502 pts) and USGS (10,854 hrs): raw threshold alerts vs ICSP Tier-1 + ops hysteresis.

    python examples/alarm_load_report.py
"""
import os
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
V07_ROOT = os.path.join(os.path.dirname(ROOT), "Fuzzy_IChing_V5_Recession_EWS")
sys.path.insert(0, V07_ROOT)

from icsp.h6 import h6_build as H6B  # noqa: E402
from icsp.h78 import h78_build as H78B  # noqa: E402
from icsp_payload import encode, load_policy, load_registry, route_message  # noqa: E402
from icsp_payload.ops import StatefulRouter  # noqa: E402
from icsp_payload.router import RouterConfig  # noqa: E402


def _data_dir() -> str:
    return os.environ.get("BENCH_DATA", os.path.join(os.path.dirname(ROOT), "fuzzy_hypercube_platform", "benchmarks", "data"))


def _build_skab_stream():
    H6B.SKAB = os.path.join(_data_dir(), "skab")
    runs = H6B.load_runs()
    tr = [r for r in runs if r["id"] in H6B.FEW]
    Xtr = np.vstack([r["xml"][H6B.W :] for r in tr])
    ytr = np.concatenate([r["y"][H6B.W :] for r in tr])
    sc = StandardScaler().fit(Xtr)
    lr = LogisticRegression(C=0.05, max_iter=2000).fit(sc.transform(Xtr), ytr)
    out = []
    for r in runs:
        if r["id"] in H6B.FEW:
            continue
        probs = lr.predict_proba(sc.transform(r["xml"]))[:, 1]
        ze_vals = {k: r["ze"][col].values for k, col in H6B.COLS.items()}
        for t in range(112, len(r["y"])):
            vals = {k: float(ze_vals[k][t]) for k in H6B.COLS}
            out.append((int(r["y"][t]), vals, float(probs[t])))
    return out


def _build_usgs_stream():
    df = pd.read_csv(os.path.join(_data_dir(), "usgs_water", "hackberry_073802512_hourly.csv"))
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
    te_idx = df.index[ok & (df["time"] >= "2025-01-01") & (df.index >= 24)]
    probs = lr.predict_proba(sc.transform(df.loc[te_idx, feats]))[:, 1]
    out = []
    for idx, p in zip(te_idx, probs):
        vals = {aid: float(df.at[idx, col]) for aid, col in H78B.WATER_COLS.items()}
        out.append((int(df.at[idx, "y"]), vals, float(p)))
    return out


def eval_stream(name: str, reg_name: str, pol_name: str, stream, hours_per_step: float) -> dict:
    reg = load_registry(reg_name)
    pol = load_policy(pol_name)
    cfg = RouterConfig(inspect_on_moving=True, allow_auto_action=False)
    sr = StatefulRouter(config=cfg, stuck_ticks=6, cooldown_ticks=3)

    n = len(stream)
    total_hours = n * hours_per_step
    raw_axis_alarms = 0
    raw_tick_alarms = 0
    raw_missed_events = 0
    icsp_propose = 0
    icsp_inspect = 0
    icsp_pass = 0
    icsp_pass_missed = 0
    icsp_ops_alarms = 0
    icsp_ops_pass_missed = 0

    for idx, (y, vals, p) in enumerate(stream):
        msg = encode(reg, vals, model={"name": f"{name}_lr@1", "p_event": round(p, 4), "p_basis": "calibrated", "base_rate": 0.1}, policy=pol)
        nd = msg["decision"]["n_danger"]
        raw_axis_alarms += nd
        if nd > 0:
            raw_tick_alarms += 1
        elif y == 1:
            raw_missed_events += 1

        rr = route_message(msg, reg, pol, config=cfg)
        if rr["route"] == "PASS":
            icsp_pass += 1
            if y == 1:
                icsp_pass_missed += 1
        elif rr["route"] == "PROPOSE_ACTION":
            icsp_propose += 1
        elif rr["route"] in ("LLM_DEEP_INSPECT", "ESCALATE_MISSING"):
            icsp_inspect += 1

        rr_ops = sr.route(msg, reg, pol, source="station-1")
        if rr_ops["route"] == "PASS":
            if y == 1:
                icsp_ops_pass_missed += 1
        else:
            icsp_ops_alarms += 1

    return {
        "domain": name,
        "N": n,
        "total_hours": round(total_hours, 1),
        "true_events": sum(y for y, _, _ in stream),
        "raw_axis_alarms_per_hr": round(raw_axis_alarms / total_hours, 2),
        "raw_tick_alarms_per_hr": round(raw_tick_alarms / total_hours, 2),
        "raw_missed_events": raw_missed_events,
        "icsp_propose_per_hr": round(icsp_propose / total_hours, 2),
        "icsp_propose_plus_inspect_per_hr": round((icsp_propose + icsp_inspect) / total_hours, 2),
        "icsp_pass_pct": round(100.0 * icsp_pass / n, 1),
        "icsp_pass_missed_events": icsp_pass_missed,
        "icsp_ops_nonpass_per_hr": round(icsp_ops_alarms / total_hours, 2),
        "icsp_ops_pass_missed_events": icsp_ops_pass_missed,
    }


def main() -> None:
    skab_res = eval_stream("skab_pump", "skab_pump@4", "skab_pump_actions@1", _build_skab_stream(), hours_per_step=1.0 / 3600.0)
    usgs_res = eval_stream("usgs_estuary", "usgs_estuary@4", "usgs_estuary_actions@1", _build_usgs_stream(), hours_per_step=1.0)
    for r in (skab_res, usgs_res):
        print(r)


if __name__ == "__main__":
    main()
