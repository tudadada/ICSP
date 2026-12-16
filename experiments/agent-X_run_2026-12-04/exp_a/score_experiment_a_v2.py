"""Reproducible Experiment A scorer: H-A1..H-A5, paired bootstrap 95% CI, Holm-Bonferroni correction."""
import glob
import json
import os
from typing import Dict, List

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ANS_DIR = os.path.join(HERE, "exp_a_answers")
CONDS = ("J+", "J++", "I", "I-")


def load_truth() -> Dict[str, dict]:
    truth = {}
    with open(os.path.join(HERE, "exp_a_truth.jsonl"), "r", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            truth[r["case_id"]] = r
    return truth


def paired_bootstrap_ci(a: np.ndarray, b: np.ndarray, n_boot: int = 2000, seed: int = 20261202):
    diff = a - b
    n = len(diff)
    rng = np.random.default_rng(seed)
    means = np.array([diff[rng.integers(0, n, size=n)].mean() for _ in range(n_boot)])
    ci_lo, ci_hi = float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))
    # Two-sided bootstrap p-value
    p_val = float(2.0 * min((means <= 0).mean(), (means >= 0).mean()))
    p_val = min(1.0, max(p_val, 1.0 / n_boot))  # v2 fix: p never > 1
    return {
        "mean_a": round(float(a.mean()), 4),
        "mean_b": round(float(b.mean()), 4),
        "diff_a_minus_b": round(float(diff.mean()), 4),
        "ci95": [round(ci_lo, 4), round(ci_hi, 4)],
        "p_raw": round(p_val, 5),
    }


def holm_bonferroni(p_vals: List[float]) -> List[float]:
    m = len(p_vals)
    order = np.argsort(p_vals)
    adj = np.zeros(m)
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, p_vals[idx] * (m - rank))
        running_max = max(running_max, val)
        adj[idx] = running_max
    return [round(float(x), 5) for x in adj]


def score_all():
    truth = load_truth()
    ans_files = sorted(glob.glob(os.path.join(ANS_DIR, "*.jsonl")))
    assert ans_files, "No answer files found in experiments/exp_a_answers/"

    # model -> (case_id, cond) -> metrics
    per_model: Dict[str, Dict[tuple, dict]] = {}
    for fp in ans_files:
        mname = os.path.basename(fp).replace(".jsonl", "")
        per_model[mname] = {}
        with open(fp, "r", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if not r.get("ok"):
                    continue
                cid = r["case_id"]
                cond = r["condition"]
                t = truth[cid]
                p = r["parsed"]
                try:
                    pred_band = int(p.get("action_band"))
                except Exception:
                    pred_band = -1
                try:
                    pred_p = float(p.get("p_event"))
                except Exception:
                    pred_p = 0.5
                pred_worst = str(p.get("worst_net", "")).strip()
                raw_miss = p.get("missing_axes") or []
                pred_miss = sorted(str(x).strip() for x in raw_miss) if isinstance(raw_miss, list) else []

                per_model[mname][(cid, cond)] = {
                    "h_a1_acc": float(pred_band == t["true_action_band"]),
                    "h_a2_brier": float((pred_p - t["y"]) ** 2),
                    "h_a3_worst": float(pred_worst in t["worst_ties"]),
                    "h_a3_missing": float(pred_miss == t["missing_axes"]),
                    "h_a4_tokens": float(r.get("total_tokens", 0)),
                    "h_a4_chars": float(r.get("prompt_chars", 0)),
                    "pred_band": pred_band,
                }

    # Find complete case_ids across all models and all 4 conditions
    models = sorted(per_model.keys())
    complete_cids = sorted(
        cid for cid in truth
        if all((cid, cond) in per_model[m] for m in models for cond in CONDS)
    )
    assert len(complete_cids) > 0, "No complete cases across all models and 4 conditions"

    # Aggregate per-condition averages across models for each case (for paired case-level bootstrap)
    cond_arrays: Dict[str, Dict[str, np.ndarray]] = {c: {} for c in CONDS}
    for cond in CONDS:
        for metric in ("h_a1_acc", "h_a2_brier", "h_a3_worst", "h_a3_missing", "h_a4_tokens", "h_a4_chars"):
            cond_arrays[cond][metric] = np.array([
                np.mean([per_model[m][(cid, cond)][metric] for m in models])
                for cid in complete_cids
            ])

    # Primary Holm-corrected comparisons: I vs J++
    metrics_list = ["h_a1_acc", "h_a2_brier", "h_a3_worst", "h_a3_missing", "h_a4_chars"]
    comps = {}
    p_raws = []
    for met in metrics_list:
        res = paired_bootstrap_ci(cond_arrays["I"][met], cond_arrays["J++"][met])
        comps[met] = res
        p_raws.append(res["p_raw"])
    p_holms = holm_bonferroni(p_raws)
    for met, ph in zip(metrics_list, p_holms):
        comps[met]["p_holm"] = ph

    # Ablation I vs I- (value of x) and I vs J+
    ablation_x = {met: paired_bootstrap_ci(cond_arrays["I"][met], cond_arrays["I-"][met]) for met in metrics_list}
    vs_jplus = {met: paired_bootstrap_ci(cond_arrays["I"][met], cond_arrays["J+"][met]) for met in metrics_list}

    # H-A5 Inter-reader agreement (pairwise exact agreement on action_band)
    agreement = {}
    if len(models) >= 2:
        m0, m1 = models[0], models[1]
        for cond in CONDS:
            agree = np.mean([per_model[m0][(cid, cond)]["pred_band"] == per_model[m1][(cid, cond)]["pred_band"] for cid in complete_cids])
            agreement[cond] = round(float(agree), 4)

    summary = {
        "models": models,
        "complete_cases": len(complete_cids),
        "by_domain_counts": {d: sum(1 for cid in complete_cids if truth[cid]["domain"] == d) for d in ("usgs_estuary", "skab_pump", "icu_sepsis")},
        "condition_means": {
            cond: {met: round(float(cond_arrays[cond][met].mean()), 4) for met in ("h_a1_acc", "h_a2_brier", "h_a3_worst", "h_a3_missing", "h_a4_tokens", "h_a4_chars")}
            for cond in CONDS
        },
        "primary_I_vs_Jpp_holm": comps,
        "ablation_I_vs_Iminus": ablation_x,
        "I_vs_Jplus": vs_jplus,
        "h_a5_inter_reader_agreement": agreement,
    }
    with open(os.path.join(HERE, "experiment_a_results_agent-X.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    score_all()
