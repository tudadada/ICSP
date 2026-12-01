"""Experiment D (Step 7) — Single-shot evaluation on locked 2026 USGS test split."""
import hashlib
import json
import os
import sys

import jsonschema
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
V07_ROOT = os.path.join(os.path.dirname(ROOT), "Fuzzy_IChing_V5_Recession_EWS")
sys.path.insert(0, ROOT)
sys.path.insert(0, V07_ROOT)

from icsp.h78 import h78_build as H78B  # noqa: E402
from icsp_payload import encode, load_policy, load_registry  # noqa: E402
from icsp_payload.router import route_message  # noqa: E402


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
    fisher = (X.T * w) @ X
    cov = np.linalg.inv(fisher)
    se_slope = float(np.sqrt(cov[1, 1]))
    return {
        "slope": round(slope, 4),
        "intercept": round(intercept, 4),
        "se_slope": round(se_slope, 4),
        "ci95_low": round(slope - 1.96 * se_slope, 4),
        "ci95_high": round(slope + 1.96 * se_slope, 4),
    }


def predict_from_artifact(art: dict, df_sub: pd.DataFrame):
    X = df_sub[art["features"]].values
    Xs = (X - np.array(art["scaler_mean"])) / np.array(art["scaler_scale"])
    z_raw = Xs @ np.array(art["lr_coef"]) + art["lr_intercept"]
    p_raw = 1.0 / (1.0 + np.exp(-z_raw))
    logit_raw = np.log(np.clip(p_raw, 1e-6, 1.0 - 1e-6) / (1.0 - np.clip(p_raw, 1e-6, 1.0 - 1e-6)))
    z_cal = logit_raw * art["platt_coef"] + art["platt_intercept"]
    p_cal = 1.0 / (1.0 + np.exp(-z_cal))
    return p_raw, p_cal


def main():
    # 1. Verify Preregistration D hash
    prereg_bytes = open(os.path.join(HERE, "preregistration_D.md"), "rb").read()
    actual_sha = hashlib.sha256(prereg_bytes).hexdigest()
    recorded_sha = open(os.path.join(HERE, "preregistration_D.sha256"), "r", encoding="utf-8").read().split()[0]
    assert actual_sha == recorded_sha, f"Preregistration hash mismatch: {actual_sha} != {recorded_sha}"

    # 2. Validate policy v2 against schema
    pol_v2 = load_policy("usgs_estuary_actions@2")
    pol_v1 = load_policy("usgs_estuary_actions@1")
    schema = json.load(open(os.path.join(ROOT, "schemas", "policy.schema.json"), "r", encoding="utf-8"))
    jsonschema.validate(pol_v2, schema)

    # 3. Load calibrated model artifact & USGS dataset
    art = json.load(open(os.path.join(HERE, "calibrated_usgs_model@2.json"), "r", encoding="utf-8"))
    data_dir = os.environ.get("BENCH_DATA", os.path.join(os.path.dirname(ROOT), "fuzzy_hypercube_platform", "benchmarks", "data"))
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
    ok = df[art["features"] + ["y"]].notna().all(axis=1)
    test_df = df[ok & (df["time"] >= "2026-01-01")].reset_index(drop=True)

    y_test = test_df["y"].astype(int).values
    p_raw, p_cal = predict_from_artifact(art, test_df)

    # 4. Compute preregistered test metrics
    brier_raw = float(brier_score_loss(y_test, p_raw))
    brier_cal = float(brier_score_loss(y_test, p_cal))
    p_base = np.full_like(y_test, art["base_rate"], dtype=float)
    brier_base = float(brier_score_loss(y_test, p_base))

    rng = np.random.default_rng(20261201)
    sq_cal = (y_test - p_cal) ** 2
    sq_base = (y_test - p_base) ** 2
    diffs = []
    n = len(y_test)
    for _ in range(2000):
        idx = rng.integers(0, n, size=n)
        diffs.append(float(sq_cal[idx].mean() - sq_base[idx].mean()))
    diff_ci_low, diff_ci_high = float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))

    ece_raw = ece_10(y_test, p_raw)
    ece_cal = ece_10(y_test, p_cal)
    slope_info = calibration_slope_with_ci(y_test, p_cal)

    # 5. Step 6 comparison on 720h out-of-sample 2026-01-01+
    reg = load_registry("usgs_estuary@4")
    w720 = test_df.iloc[:720].reset_index(drop=True)
    y_720 = w720["y"].astype(int).values
    p_raw_720, p_cal_720 = predict_from_artifact(art, w720)

    routes_v1 = []
    routes_v2 = []
    for idx in range(720):
        vals = {aid: float(w720.at[idx, col]) for aid, col in H78B.WATER_COLS.items()}
        pay_v1 = encode(reg, vals, model={"name": "usgs_raw@1", "p_event": round(float(p_raw_720[idx]), 4), "p_basis": "calibrated", "base_rate": 0.06}, policy=pol_v1)
        routes_v1.append(route_message(pay_v1, reg, pol_v1)["route"])
        pay_v2 = encode(reg, vals, model={"name": "usgs_logit_cal@2", "p_event": round(float(p_cal_720[idx]), 4), "p_basis": "calibrated", "base_rate": art["base_rate"]}, policy=pol_v2)
        routes_v2.append(route_message(pay_v2, reg, pol_v2)["route"])
    routes_v1 = np.array(routes_v1)
    routes_v2 = np.array(routes_v2)

    results = {
        "prereg_sha256": actual_sha,
        "test_n": int(len(y_test)),
        "test_pos": int(y_test.sum()),
        "test_base_rate": round(float(y_test.mean()), 4),
        "cal_base_rate": art["base_rate"],
        "ece_raw": round(ece_raw, 5),
        "ece_cal": round(ece_cal, 5),
        "calibration_slope": slope_info,
        "brier_raw": round(brier_raw, 5),
        "brier_cal": round(brier_cal, 5),
        "brier_baseline_base_rate": round(brier_base, 5),
        "brier_diff_cal_minus_base": round(brier_cal - brier_base, 5),
        "brier_diff_ci95": [round(diff_ci_low, 5), round(diff_ci_high, 5)],
        "step6_720h_2026": {
            "events_in_720h": int(y_720.sum()),
            "v1_pass_count": int((routes_v1 == "PASS").sum()),
            "v1_pass_pct": round(float((routes_v1 == "PASS").mean() * 100.0), 2),
            "v1_fn_in_pass": int(y_720[routes_v1 == "PASS"].sum()),
            "v2_pass_count": int((routes_v2 == "PASS").sum()),
            "v2_pass_pct": round(float((routes_v2 == "PASS").mean() * 100.0), 2),
            "v2_fn_in_pass": int(y_720[routes_v2 == "PASS"].sum()),
        },
    }
    with open(os.path.join(HERE, "experiment_d_results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
