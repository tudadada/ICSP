"""Generate 600 brand-new cases (200/domain x 3 domains) and 4 fair conditions (J+, J++, I, I-) for Experiment A."""
import glob
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
V07_ROOT = os.path.join(os.path.dirname(ROOT), "Fuzzy_IChing_V5_Recession_EWS")
sys.path.insert(0, ROOT)
sys.path.insert(0, V07_ROOT)

from icsp.h78 import h78_build as H78B  # noqa: E402
from icsp_payload import encode, load_policy, load_registry  # noqa: E402
from icsp_payload.card import registry_card  # noqa: E402
from icsp_payload.registry import resolve_band  # noqa: E402


SKAB_MAP = {
    "acc1": "Accelerometer1RMS",
    "acc2": "Accelerometer2RMS",
    "pressure": "Pressure",
    "flow": "Volume Flow RateRMS",
    "current": "Current",
    "voltage": "Voltage",
    "temp": "Temperature",
    "thermo": "Thermocouple",
}


def load_golden_fingerprints(path: str) -> set:
    fps = set()
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            obj = json.loads(line)
            vals = obj["vals"]
            fp = (obj["domain"], tuple(sorted((k, round(float(v), 2)) for k, v in vals.items() if v is not None)))
            fps.add(fp)
    return fps


def _fp(domain: str, vals: dict):
    return (domain, tuple(sorted((k, round(float(v), 2)) for k, v in vals.items() if v is not None)))


def build_usgs_cases(data_dir: str, golden_fps: set, n_cases: int = 200):
    art = json.load(open(os.path.join(HERE, "calibrated_usgs_model@2.json"), "r", encoding="utf-8"))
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
    sub = df[ok & (df["time"] >= "2026-07-01")].iloc[::4].reset_index(drop=True)

    X = sub[art["features"]].values
    Xs = (X - np.array(art["scaler_mean"])) / np.array(art["scaler_scale"])
    z_raw = Xs @ np.array(art["lr_coef"]) + art["lr_intercept"]
    p_raw = 1.0 / (1.0 + np.exp(-z_raw))
    logit_raw = np.log(np.clip(p_raw, 1e-6, 1.0 - 1e-6) / (1.0 - np.clip(p_raw, 1e-6, 1.0 - 1e-6)))
    p_cal = 1.0 / (1.0 + np.exp(-(logit_raw * art["platt_coef"] + art["platt_intercept"])))

    reg = load_registry("usgs_estuary@4")
    pol = load_policy("usgs_estuary_actions@2")
    cases = []
    for idx in range(len(sub)):
        if len(cases) >= n_cases:
            break
        vals = {aid: round(float(sub.at[idx, col]), 4) for aid, col in H78B.WATER_COLS.items()}
        if _fp("usgs_estuary", vals) in golden_fps:
            continue
        cases.append({
            "case_id": f"usgs_a_{len(cases)+1:04d}",
            "domain": "usgs_estuary",
            "reg": reg,
            "pol": pol,
            "vals": vals,
            "model": {"name": "usgs_logit_cal@2", "p_event": round(float(p_cal[idx]), 4), "p_basis": "calibrated", "base_rate": art["base_rate"]},
            "y": int(sub.at[idx, "y"]),
            "as_of": str(sub.at[idx, "time"]).replace(" ", "T") + "Z",
        })
    assert len(cases) == n_cases
    return cases


def build_skab_cases(data_dir: str, golden_fps: set, n_cases: int = 200):
    af = pd.read_csv(os.path.join(data_dir, "skab", "anomaly-free", "anomaly-free.csv"), sep=";")
    cols = list(SKAB_MAP.values())
    mu = af[cols].mean()
    sd = af[cols].std().replace(0, 1.0)

    # Fit simple LR on valve1 files, sample test cases from valve2 & other
    v1_dfs = [pd.read_csv(p, sep=";") for p in sorted(glob.glob(os.path.join(data_dir, "skab", "valve1", "*.csv")))]
    v1 = pd.concat(v1_dfs, ignore_index=True).dropna(subset=cols + ["anomaly"])
    Xv1 = ((v1[cols] - mu) / sd).values
    lr = LogisticRegression(C=0.5, max_iter=1000).fit(Xv1, v1["anomaly"].astype(int).values)
    base_rate = round(float(v1["anomaly"].mean()), 4)

    test_files = sorted(glob.glob(os.path.join(data_dir, "skab", "valve2", "*.csv"))) + sorted(glob.glob(os.path.join(data_dir, "skab", "other", "*.csv")))
    te = pd.concat([pd.read_csv(p, sep=";") for p in test_files], ignore_index=True).dropna(subset=cols + ["anomaly"])
    te = te.iloc[::25].reset_index(drop=True)
    probs = lr.predict_proba(((te[cols] - mu) / sd).values)[:, 1]

    reg = load_registry("skab_pump@4")
    pol = load_policy("skab_pump_actions@1")
    cases = []
    for idx in range(len(te)):
        if len(cases) >= n_cases:
            break
        vals = {aid: round(float((te.at[idx, col] - mu[col]) / sd[col]), 4) for aid, col in SKAB_MAP.items()}
        if _fp("skab_pump", vals) in golden_fps:
            continue
        cases.append({
            "case_id": f"skab_a_{len(cases)+1:04d}",
            "domain": "skab_pump",
            "reg": reg,
            "pol": pol,
            "vals": vals,
            "model": {"name": "skab_lr@1", "p_event": round(float(probs[idx]), 4), "p_basis": "raw", "base_rate": base_rate},
            "y": int(te.at[idx, "anomaly"]),
            "as_of": str(te.at[idx, "datetime"]).replace(" ", "T") + "Z",
        })
    assert len(cases) == n_cases
    return cases


def build_icu_cases(data_dir: str, golden_fps: set, n_cases: int = 200):
    df = pd.read_csv(os.path.join(data_dir, "physionet2019", "icu_cohort_1500.csv"))
    raw_cols = ["MAP", "SBP", "Resp", "HR", "Temp", "O2Sat", "Lactate", "Creatinine", "Platelets", "Bilirubin_total", "WBC", "Glucose", "pH", "HCO3", "BaseExcess", "PaCO2", "FiO2", "BUN"]
    # Split by patient_id so train & test patients never overlap
    pids = sorted(df["patient_id"].unique())
    split = int(len(pids) * 0.6)
    tr = df[df["patient_id"].isin(pids[:split])].copy()
    te = df[df["patient_id"].isin(pids[split:])].copy()

    med = tr[raw_cols].median()
    sc = StandardScaler().fit(tr[raw_cols].fillna(med))
    lr = LogisticRegression(C=0.2, max_iter=1000).fit(sc.transform(tr[raw_cols].fillna(med)), tr["SepsisLabel"].astype(int))
    base_rate = round(float(tr["SepsisLabel"].mean()), 4)

    # Sample 1 row per patient / evenly spaced from held-out patients
    te_sub = te.iloc[::40].reset_index(drop=True)
    probs = lr.predict_proba(sc.transform(te_sub[raw_cols].fillna(med)))[:, 1]

    reg = load_registry("icu_sepsis@4")
    pol = load_policy("icu_sepsis_actions@1")
    cases = []
    for idx in range(len(te_sub)):
        if len(cases) >= n_cases:
            break
        row = te_sub.iloc[idx]
        vals = {
            "map": None if pd.isna(row["MAP"]) else round(float(row["MAP"]), 4),
            "sbp": None if pd.isna(row["SBP"]) else round(float(row["SBP"]), 4),
            "resp": None if pd.isna(row["Resp"]) else round(float(row["Resp"]), 4),
            "hr": None if pd.isna(row["HR"]) else round(float(row["HR"]), 4),
            "temp_dev": None if pd.isna(row["Temp"]) else round(float(row["Temp"] - 37.0), 4),
            "o2sat": None if pd.isna(row["O2Sat"]) else round(float(row["O2Sat"]), 4),
            "lactate": None if pd.isna(row["Lactate"]) else round(float(row["Lactate"]), 4),
            "creat": None if pd.isna(row["Creatinine"]) else round(float(row["Creatinine"]), 4),
            "plt": None if pd.isna(row["Platelets"]) else round(float(row["Platelets"]), 4),
            "bili": None if pd.isna(row["Bilirubin_total"]) else round(float(row["Bilirubin_total"]), 4),
            "wbc_dev": None if pd.isna(row["WBC"]) else round(float(row["WBC"] - 8.0), 4),
            "glucose": None if pd.isna(row["Glucose"]) else round(float(row["Glucose"]), 4),
            "ph": None if pd.isna(row["pH"]) else round(float(row["pH"]), 4),
            "hco3": None if pd.isna(row["HCO3"]) else round(float(row["HCO3"]), 4),
            "be": None if pd.isna(row["BaseExcess"]) else round(float(row["BaseExcess"]), 4),
            "paco2": None if pd.isna(row["PaCO2"]) else round(float(row["PaCO2"]), 4),
            "fio2": None if pd.isna(row["FiO2"]) else round(float(row["FiO2"]), 4),
            "bun": None if pd.isna(row["BUN"]) else round(float(row["BUN"]), 4),
        }
        if _fp("icu_sepsis", vals) in golden_fps:
            continue
        cases.append({
            "case_id": f"icu_a_{len(cases)+1:04d}",
            "domain": "icu_sepsis",
            "reg": reg,
            "pol": pol,
            "vals": vals,
            "model": {"name": "icu_lr@1", "p_event": round(float(probs[idx]), 4), "p_basis": "raw", "base_rate": base_rate},
            "y": int(row["SepsisLabel"]),
            "as_of": f"2026-01-01T{int(row['ICULOS'])%24:02d}:00:00Z",
        })
    assert len(cases) == n_cases
    return cases


def main():
    actual_sha = hashlib.sha256(open(os.path.join(HERE, "preregistration_A.md"), "rb").read()).hexdigest()
    recorded_sha = open(os.path.join(HERE, "preregistration_A.sha256"), "r", encoding="utf-8").read().split()[0]
    assert actual_sha == recorded_sha

    golden_fps = load_golden_fingerprints(os.path.join(ROOT, "tests", "fixtures", "v07_golden.jsonl"))
    data_dir = os.environ.get("BENCH_DATA", os.path.join(os.path.dirname(ROOT), "fuzzy_hypercube_platform", "benchmarks", "data"))

    all_cases = (
        build_usgs_cases(data_dir, golden_fps, 200)
        + build_skab_cases(data_dir, golden_fps, 200)
        + build_icu_cases(data_dir, golden_fps, 200)
    )

    cards = {
        "usgs_estuary": registry_card(load_registry("usgs_estuary@4"), policy=load_policy("usgs_estuary_actions@2")),
        "skab_pump": registry_card(load_registry("skab_pump@4"), policy=load_policy("skab_pump_actions@1")),
        "icu_sepsis": registry_card(load_registry("icu_sepsis@4"), policy=load_policy("icu_sepsis_actions@1")),
    }

    cases_out = os.path.join(HERE, "exp_a_cases.jsonl")
    truth_out = os.path.join(HERE, "exp_a_truth.jsonl")
    with open(cases_out, "w", encoding="utf-8") as fc, open(truth_out, "w", encoding="utf-8") as ft:
        for c in all_cases:
            reg, pol = c["reg"], c["pol"]
            x_extra = {"note": "check multi-axis pattern"} if True else None
            pay_i = encode(reg, c["vals"], model=c["model"], policy=pol, as_of=c["as_of"], experimental={"hint": "review danger nets"})
            pay_im = encode(reg, c["vals"], model=c["model"], policy=pol, as_of=c["as_of"])

            dec = pay_im["decision"]
            missing_axes = sorted([ax["id"] for net in reg["nets"] for ax in net["axes"] if c["vals"].get(ax["id"]) is None])
            nets_danger = {n["id"]: n["code"].count("1") for n in pay_im["nets"]}
            max_d = max(nets_danger.values()) if nets_danger else 0
            worst_ties = sorted([nid for nid, d in nets_danger.items() if d == max_d])
            worst_net = dec["worst_net"]

            pol_summary = {
                "policy": pol["policy"],
                "auto_action_allowed": pol["auto_action_allowed"],
                "p_basis_accepted": pol["p_basis_accepted"],
                "bands": pol["bands"],
            }
            j_plus = {
                "domain": c["domain"],
                "as_of": c["as_of"],
                "measurements": c["vals"],
                "model": c["model"],
                "policy": pol_summary,
                "thresholds": {ax["id"]: {"dir": ax["direction"], "center": ax["center"]} for net in reg["nets"] for ax in net["axes"]},
                "networks": {net["id"]: [ax["id"] for ax in net["axes"]] for net in reg["nets"]},
            }
            j_pp = dict(j_plus)
            j_pp["precomputed"] = {
                "n_danger": dec["n_danger"],
                "n_obs": dec["n_obs"],
                "n_missing": len(missing_axes),
                "worst_net": worst_net,
                "missing_axes": missing_axes,
            }

            truth_rec = {
                "case_id": c["case_id"],
                "domain": c["domain"],
                "y": c["y"],
                "p_event": c["model"]["p_event"],
                "true_action_band": resolve_band(pol, c["model"]["p_event"]),
                "worst_net": worst_net,
                "worst_ties": worst_ties,
                "missing_axes": missing_axes,
                "n_danger": dec["n_danger"],
            }
            ft.write(json.dumps(truth_rec) + "\n")

            for cond, obj, card_txt in [
                ("J+", j_plus, ""),
                ("J++", j_pp, ""),
                ("I", pay_i, cards[c["domain"]]),
                ("I-", pay_im, cards[c["domain"]]),
            ]:
                fc.write(json.dumps({
                    "case_id": c["case_id"],
                    "domain": c["domain"],
                    "condition": cond,
                    "card": card_txt,
                    "payload": obj,
                }) + "\n")

    print(f"Generated {len(all_cases)} cases ({len(all_cases)*4} prompts), 0 golden overlaps.")


if __name__ == "__main__":
    main()
