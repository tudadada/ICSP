"""Experiment D3 — volatility-aware PASS rule (k=1.0) on 2025 data of Hackberry and Vermilion. Run once."""
import hashlib, json, sys
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from icsp_payload import encode, load_policy, load_registry
from icsp_payload.core import margin
from icsp_payload.router import RouterConfig, route_message

K = 1.0
WATER_COLS = {"do": "do_mgl", "temp": "temp_c", "cond": "cond_us", "ph": "ph", "turb": "turb_fnu"}
sha = hashlib.sha256(open("preregistration_D3.md", "rb").read()).hexdigest()
assert sha == open("preregistration_D3.sha256").read().split()[0], "prereg changed"

def route_v09(pay, reg, pol, cfg, vals, rng):
    """v0.8 route, then volatile-headroom check on PASS (the only change)."""
    r = route_message(pay, reg, pol, config=cfg)
    if r["route"] != "PASS":
        return r["route"]
    axes = {a["id"]: a for a in reg["nets"][0]["axes"]}
    for aid, v in vals.items():
        if np.isfinite(v) and np.isfinite(rng.get(aid, np.nan)) and abs(margin(axes[aid], v)) <= K * rng[aid]:
            return "LLM_DEEP_INSPECT"
    return "PASS"

def station(path):
    df = pd.read_csv(path); cols = [c for c in WATER_COLS.values() if c in df.columns]
    for c in cols: df[c] = df[c].ffill(limit=6)
    df["do_chg6"] = df.do_mgl - df.do_mgl.shift(6); df["do_chg24"] = df.do_mgl - df.do_mgl.shift(24)
    df["do_range24"] = df.do_mgl.rolling(24).max() - df.do_mgl.rolling(24).min()
    for a, c in WATER_COLS.items():
        if c in df.columns: df["rng_" + a] = df[c].rolling(24).max() - df[c].rolling(24).min()
    ts = pd.to_datetime(df.time); df["ts"] = ts
    for nm, v, per in [("hod", ts.dt.hour, 24.0), ("doy", ts.dt.dayofyear, 365.25)]:
        df[nm + "_sin"], df[nm + "_cos"] = np.sin(2 * np.pi * v / per), np.cos(2 * np.pi * v / per)
    do = df.do_mgl.values; y = np.full(len(df), np.nan)
    for i in range(len(df) - 12):
        s = do[i + 1:i + 13]
        if np.all(np.isfinite(s)): y[i] = float(s.min() < 5.0)
    df["y"] = y
    feats = cols + ["do_chg6", "do_chg24", "do_range24", "hod_sin", "hod_cos", "doy_sin", "doy_cos"]
    d = df[df[feats + ["y"]].notna().all(axis=1)].reset_index(drop=True)
    tr = d[d.ts < "2025-01-01"]
    sc = StandardScaler().fit(tr[feats]); lr = LogisticRegression(C=0.2, max_iter=3000).fit(sc.transform(tr[feats]), tr.y.astype(int))
    lg = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    pl = LogisticRegression(C=1e6, max_iter=1000).fit(lg(lr.predict_proba(sc.transform(tr[feats]))[:, 1]).reshape(-1, 1), tr.y.astype(int))
    base = float(tr.y.mean())
    ev = d[(d.ts >= "2025-01-01") & (d.ts < "2026-01-01")].reset_index(drop=True)
    p = pl.predict_proba(lg(lr.predict_proba(sc.transform(ev[feats]))[:, 1]).reshape(-1, 1))[:, 1]
    reg = load_registry("usgs_estuary@4"); pol = load_policy("usgs_estuary_actions@1"); cfg = RouterConfig(borderline_margin=0.05)
    r8, r9 = [], []
    for i in range(len(ev)):
        vals = {a: (float(ev.at[i, c]) if c in ev.columns else float("nan")) for a, c in WATER_COLS.items()}
        rng = {a: float(ev.at[i, "rng_" + a]) for a in WATER_COLS if "rng_" + a in ev.columns}
        pay = encode(reg, {k: (v if np.isfinite(v) else None) for k, v in vals.items()},
                     model={"name": "usgs_lr_platt2024@d3", "p_event": round(float(p[i]), 4), "p_basis": "calibrated", "base_rate": round(base, 4)}, policy=pol)
        r = route_message(pay, reg, pol, config=cfg)["route"]; r8.append(r)
        r9.append(route_v09(pay, reg, pol, cfg, vals, rng) if r == "PASS" else r)
    r8, r9, yy = np.array(r8), np.array(r9), ev.y.astype(int).values
    return {"n": int(len(ev)), "events": int(yy.sum()), "base_rate_2024": round(base, 4),
            "v08_pass": int((r8 == "PASS").sum()), "v08_fn_in_pass": int(yy[r8 == "PASS"].sum()),
            "v09_pass": int((r9 == "PASS").sum()), "v09_fn_in_pass": int(yy[r9 == "PASS"].sum()),
            "moved_pass_to_inspect": int(((r8 == "PASS") & (r9 != "PASS")).sum()),
            "v09_keeps_pct_of_v08_pass": round(100.0 * (r9 == "PASS").sum() / max(1, (r8 == "PASS").sum()), 1)}

out = {"prereg_sha256": sha, "k": K,
       "hackberry_2025": station("hackberry_073802512_hourly.csv"),
       "vermilion_2025": station("vermilion_07386880_hourly.csv")}
json.dump(out, open("experiment_d3_results.json", "w"), indent=2); print(json.dumps(out, indent=2))
