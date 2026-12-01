"""Experiment D2 — Causal Rolling 180-day Platt Calibration & Proportional Router Margin on Vermilion 07386880."""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from sklearn.preprocessing import StandardScaler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
V07_ROOT = os.path.join(os.path.dirname(ROOT), "Fuzzy_IChing_V5_Recession_EWS")
sys.path.insert(0, ROOT)
sys.path.insert(0, V07_ROOT)

from icsp.h78 import h78_build as H78B  # noqa: E402
from icsp_payload import encode, load_policy, load_registry  # noqa: E402
from icsp_payload.router import RouterConfig, route_message  # noqa: E402


def ece_10(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    bins = np.linspace(0.0, 1.0, 11)
    ece = 0.0
    for lo, hi in zip(bins[:-1], bins[1:]):
        m = (y_prob >= lo) & (y_prob < hi if hi < 1.0 else y_prob <= hi)
        if m.sum() > 0:
            ece += (m.sum() / len(y_true)) * abs(float(y_true[m].mean()) - float(y_prob[m].mean()))
    return float(ece)


def calibration_slope_with_ci(y_true: np.ndarray, y_prob: np.ndarray) -> dict:
    p = np.clip(y_prob, 1e-6, 1.0 - 1e-6)
    x = np.log(p / (1.0 - p))
    lr = LogisticRegression(C=1e9, max_iter=2000).fit(x.reshape(-1, 1), y_true)
    slope = float(lr.coef_[0][0])
    intercept = float(lr.intercept_[0])
    p_hat = lr.predict_proba(x.reshape(-1, 1))[:, 1]
    w = p_hat * (1.0 - p_hat)
    X = np.column_stack([np.ones_like(x), x])
    cov = np.linalg.inv((X.T * w) @ X)
    se_slope = float(np.sqrt(cov[1, 1]))
    return {
        "slope": round(slope, 4),
        "intercept": round(intercept, 4),
        "se_slope": round(se_slope, 4),
        "ci95_low": round(slope - 1.96 * se_slope, 4),
        "ci95_high": round(slope + 1.96 * se_slope, 4),
    }


def evaluate_station(csv_path: str) -> dict:
    df = pd.read_csv(csv_path)
    present_cols = [c for c in H78B.WATER_COLS.values() if c in df.columns]
    for c in present_cols:
        df[c] = df[c].ffill(limit=6)
    df["do_chg6"] = df["do_mgl"] - df["do_mgl"].shift(6)
    df["do_chg24"] = df["do_mgl"] - df["do_mgl"].shift(24)
    df["do_range24"] = df["do_mgl"].rolling(24).max() - df["do_mgl"].rolling(24).min()
    ts = pd.to_datetime(df["time"])
    df["ts"] = ts
    for nm, v, per in [("hod", ts.dt.hour, 24.0), ("doy", ts.dt.dayofyear, 365.25)]:
        df[f"{nm}_sin"], df[f"{nm}_cos"] = np.sin(2 * np.pi * v / per), np.cos(2 * np.pi * v / per)
    do = df["do_mgl"].values
    y = np.full(len(df), np.nan)
    for i in range(len(df) - 12):
        seg = do[i + 1 : i + 13]
        if np.all(np.isfinite(seg)):
            y[i] = float(seg.min() < 5.0)
    df["y"] = y
    feats = present_cols + ["do_chg6", "do_chg24", "do_range24", "hod_sin", "hod_cos", "doy_sin", "doy_cos"]
    ok = df[feats + ["y"]].notna().all(axis=1)
    df_ok = df[ok].copy().reset_index(drop=True)

    tr = df_ok[df_ok["ts"] < "2025-01-01"]
    cal_2025 = df_ok[(df_ok["ts"] >= "2025-01-01") & (df_ok["ts"] < "2026-01-01")]
    test_2026 = df_ok[df_ok["ts"] >= "2026-01-01"].copy().reset_index(drop=True)

    sc = StandardScaler().fit(tr[feats])
    lr = LogisticRegression(C=0.2, max_iter=3000).fit(sc.transform(tr[feats]), tr["y"].astype(int))

    p_raw_all = lr.predict_proba(sc.transform(df_ok[feats]))[:, 1]
    logit_all = np.log(np.clip(p_raw_all, 1e-6, 1.0 - 1e-6) / (1.0 - np.clip(p_raw_all, 1e-6, 1.0 - 1e-6)))
    df_ok["p_raw"] = p_raw_all
    df_ok["logit_raw"] = logit_all

    # Initial fallback Platt on 2025
    cal_mask = (df_ok["ts"] >= "2025-01-01") & (df_ok["ts"] < "2026-01-01")
    last_pl = LogisticRegression(C=1e6, max_iter=1000).fit(
        df_ok.loc[cal_mask, "logit_raw"].values.reshape(-1, 1),
        df_ok.loc[cal_mask, "y"].astype(int).values,
    )
    last_base = float(df_ok.loc[cal_mask, "y"].mean())

    # Static 2025 Platt for reference
    test_mask = df_ok["ts"] >= "2026-01-01"
    p_static_2026 = last_pl.predict_proba(df_ok.loc[test_mask, "logit_raw"].values.reshape(-1, 1))[:, 1]

    # Causal Rolling 180-day Platt updated at the start of each month in 2026
    p_roll_2026 = np.zeros(int(test_mask.sum()))
    p_base_2026 = np.zeros(int(test_mask.sum()))
    test_sub = df_ok[test_mask].copy().reset_index(drop=True)
    months = sorted(test_sub["ts"].dt.to_period("M").unique())
    for m in months:
        m_start = m.to_timestamp()
        win_start = m_start - pd.Timedelta(days=180)
        win_end = m_start - pd.Timedelta(hours=12)
        w = df_ok[(df_ok["ts"] >= win_start) & (df_ok["ts"] <= win_end)]
        if len(w) >= 100 and int(w["y"].sum()) >= 5 and int((1 - w["y"]).sum()) >= 5:
            last_pl = LogisticRegression(C=1e6, max_iter=1000).fit(
                w["logit_raw"].values.reshape(-1, 1), w["y"].astype(int).values
            )
            last_base = float(w["y"].mean())
        m_idx = (test_sub["ts"].dt.to_period("M") == m).values
        p_roll_2026[m_idx] = last_pl.predict_proba(test_sub.loc[m_idx, "logit_raw"].values.reshape(-1, 1))[:, 1]
        p_base_2026[m_idx] = last_base

    y_test = test_sub["y"].astype(int).values
    brier_roll = float(brier_score_loss(y_test, p_roll_2026))
    brier_static = float(brier_score_loss(y_test, p_static_2026))
    brier_base = float(brier_score_loss(y_test, p_base_2026))

    rng = np.random.default_rng(20261202)
    sq_roll = (y_test - p_roll_2026) ** 2
    sq_base = (y_test - p_base_2026) ** 2
    n = len(y_test)
    diffs = [float(sq_roll[idx].mean() - sq_base[idx].mean()) for idx in (rng.integers(0, n, size=n) for _ in range(2000))]
    diff_ci = [round(float(np.percentile(diffs, 2.5)), 5), round(float(np.percentile(diffs, 97.5)), 5)]

    # Step 6 summer 720h comparison (2026-07-01 onwards)
    reg = load_registry("usgs_estuary@4")
    pol_v1 = load_policy("usgs_estuary_actions@1")
    pol_v2 = load_policy("usgs_estuary_actions@2")
    cfg_v1 = RouterConfig(borderline_margin=0.05)
    cfg_v2 = RouterConfig(borderline_margin=0.02)

    summer_idx = test_sub.index[test_sub["ts"] >= "2026-07-01"][:720]
    y_sum = test_sub.loc[summer_idx, "y"].astype(int).values
    r_v1, r_v2 = [], []
    for k, idx in enumerate(summer_idx):
        vals = {aid: (float(test_sub.at[idx, col]) if col in test_sub.columns else None) for aid, col in H78B.WATER_COLS.items()}
        p1 = float(test_sub.at[idx, "p_raw"])
        p2 = float(p_roll_2026[idx])
        b2 = round(float(p_base_2026[idx]), 4)
        pay1 = encode(reg, vals, model={"name": "usgs_raw@1", "p_event": round(p1, 4), "p_basis": "calibrated", "base_rate": 0.06}, policy=pol_v1)
        r_v1.append(route_message(pay1, reg, pol_v1, config=cfg_v1)["route"])
        pay2 = encode(reg, vals, model={"name": "usgs_roll_platt@2", "p_event": round(p2, 4), "p_basis": "calibrated", "base_rate": b2}, policy=pol_v2)
        r_v2.append(route_message(pay2, reg, pol_v2, config=cfg_v2)["route"])
    r_v1 = np.array(r_v1)
    r_v2 = np.array(r_v2)

    return {
        "train_n": int(len(tr)),
        "train_rate": round(float(tr["y"].mean()), 4),
        "cal_2025_n": int(len(cal_2025)),
        "cal_2025_rate": round(float(cal_2025["y"].mean()), 4),
        "test_2026_n": int(len(y_test)),
        "test_2026_pos": int(y_test.sum()),
        "test_2026_rate": round(float(y_test.mean()), 4),
        "static_platt_ece": round(ece_10(y_test, p_static_2026), 5),
        "static_platt_slope": calibration_slope_with_ci(y_test, p_static_2026),
        "rolling_platt_ece": round(ece_10(y_test, p_roll_2026), 5),
        "rolling_platt_slope": calibration_slope_with_ci(y_test, p_roll_2026),
        "brier_rolling": round(brier_roll, 5),
        "brier_static": round(brier_static, 5),
        "brier_baseline_rolling_base": round(brier_base, 5),
        "brier_diff_roll_minus_base": round(brier_roll - brier_base, 5),
        "brier_diff_ci95": diff_ci,
        "summer_720h_2026_07": {
            "n": len(summer_idx),
            "events": int(y_sum.sum()),
            "v1_pass_count": int((r_v1 == "PASS").sum()),
            "v1_pass_pct": round(float((r_v1 == "PASS").mean() * 100.0), 2),
            "v1_fn_in_pass": int(y_sum[r_v1 == "PASS"].sum()),
            "v2_pass_count": int((r_v2 == "PASS").sum()),
            "v2_pass_pct": round(float((r_v2 == "PASS").mean() * 100.0), 2),
            "v2_fn_in_pass": int(y_sum[r_v2 == "PASS"].sum()),
        },
    }


def main():
    actual_sha = hashlib.sha256(open(os.path.join(HERE, "preregistration_D2.md"), "rb").read()).hexdigest()
    recorded_sha = open(os.path.join(HERE, "preregistration_D2.sha256"), "r", encoding="utf-8").read().split()[0]
    assert actual_sha == recorded_sha

    data_dir = os.environ.get("BENCH_DATA", os.path.join(os.path.dirname(ROOT), "fuzzy_hypercube_platform", "benchmarks", "data"))
    vermilion = evaluate_station(os.path.join(data_dir, "usgs_water", "vermilion_07386880_hourly.csv"))
    hackberry_ablation = evaluate_station(os.path.join(data_dir, "usgs_water", "hackberry_073802512_hourly.csv"))

    out = {
        "prereg_sha256": actual_sha,
        "vermilion_07386880_locked_test": vermilion,
        "hackberry_073802512_post_d_ablation": hackberry_ablation,
    }
    with open(os.path.join(HERE, "experiment_d2_results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
