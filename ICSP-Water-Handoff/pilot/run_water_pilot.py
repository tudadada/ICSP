"""Run the ICSP water pilot against an hourly export, without issuing commands."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from icsp_payload import encode, load_policy, load_registry
from icsp_payload.ops import StatefulRouter

SENSORS = {"do": "do_mgl", "temp": "temp_c", "cond": "cond_us", "ph": "ph", "turb": "turb_fnu"}
HOUR = timedelta(hours=1)
MODEL_PATH = ROOT / "experiments" / "calibrated_usgs_model@2.json"


def timestamp(value):
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ValueError("pilot timestamps must include a UTC offset")
    moment = moment.astimezone(timezone.utc)
    if moment != moment.replace(minute=0, second=0, microsecond=0):
        raise ValueError("pilot timestamps must align to the hour")
    return moment


def number(value):
    if not value or not value.strip():
        return None
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("use an empty field for a missing reading")
    return parsed


def read_rows(raw, historical):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    required = {"time", *SENSORS.values()}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError(f"missing CSV columns: {sorted(required.difference(reader.fieldnames or []))}")
    rows = {}
    for raw_row in reader:
        value = raw_row["time"]
        if historical:
            # The archived source uses naive timestamps. Preserve its hourly clock.
            moment = datetime.fromisoformat(value)
            if moment.tzinfo is None:
                value = moment.replace(tzinfo=timezone.utc).isoformat()
        moment = timestamp(value)
        if moment in rows:
            raise ValueError(f"duplicate timestamp: {moment.isoformat()}")
        values = {axis: number(raw_row[column]) for axis, column in SENSORS.items()}
        baseline = (raw_row.get("baseline_alert") or "").strip()
        if baseline not in ("", "0", "1"):
            raise ValueError("baseline_alert must be 0, 1 or empty")
        probability = number(raw_row.get("p_event"))
        basis = (raw_row.get("p_basis") or "").strip()
        name = (raw_row.get("model") or "").strip()
        base_rate = number(raw_row.get("base_rate"))
        model = None
        if probability is not None:
            if not 0 <= probability <= 1 or basis not in {"raw", "reweighted", "calibrated"} or not name:
                raise ValueError(f"invalid model provenance at {moment.isoformat()}")
            if basis in {"reweighted", "calibrated"} and (base_rate is None or not 0 < base_rate < 1):
                raise ValueError(f"missing or invalid base_rate at {moment.isoformat()}")
            model = {"name": name, "p_event": probability, "p_basis": basis}
            if base_rate is not None:
                model["base_rate"] = base_rate
        elif basis or name or base_rate is not None:
            raise ValueError(f"model provenance without p_event at {moment.isoformat()}")
        rows[moment] = (values, model, None if not baseline else baseline == "1")
    return rows


def frozen_model(moment, rows, artifact):
    current = rows[moment][0]
    oxygen = [rows.get(moment - i * HOUR, ({},))[0].get("do") for i in range(25)]
    if any(value is None for value in (*current.values(), *oxygen)):
        return None
    hour_angle = 2 * math.pi * moment.hour / 24
    year_angle = 2 * math.pi * moment.timetuple().tm_yday / 365.25
    features = {col: current[axis] for axis, col in SENSORS.items()}
    features.update(do_chg6=oxygen[0] - oxygen[6], do_chg24=oxygen[0] - oxygen[24],
                    do_range24=max(oxygen[:24]) - min(oxygen[:24]),
                    hod_sin=math.sin(hour_angle), hod_cos=math.cos(hour_angle),
                    doy_sin=math.sin(year_angle), doy_cos=math.cos(year_angle))
    z = artifact["lr_intercept"] + sum(
        (features[name] - mean) / scale * weight
        for name, mean, scale, weight in zip(
            artifact["features"], artifact["scaler_mean"], artifact["scaler_scale"], artifact["lr_coef"]
        )
    )
    z = max(-13.8155095579, min(13.8155095579, z))
    logit = z * artifact["platt_coef"] + artifact["platt_intercept"]
    return {"name": artifact["model_name"], "p_event": 1 / (1 + math.exp(-logit)),
            "p_basis": artifact["p_basis"], "base_rate": artifact["base_rate"]}


def event_within_12h(moment, rows):
    observed = [rows.get(moment + i * HOUR, ({},))[0].get("do") for i in range(1, 13)]
    return None if None in observed else min(observed) < 5.0


def evaluate(rows, start, end, station, artifact=None, audit=None):
    if end <= start:
        raise ValueError("end must be after start")
    registry = load_registry("usgs_estuary@4")
    policy = load_policy("usgs_estuary_actions@2")
    router = StatefulRouter()
    codes = []
    routes = Counter()
    totals = Counter()
    moment = start
    while moment < end:
        present = moment in rows
        values, model, baseline = rows.get(moment, ({}, None, None))
        if present and artifact is not None:
            model = frozen_model(moment, rows, artifact)
        expected_event = event_within_12h(moment, rows)
        stamp = moment.isoformat()
        payload = encode(registry, values, model=model, policy=policy, as_of=stamp,
                         prev_codes={"water": codes}, experimental=False)
        codes = [*codes, payload["nets"][0]["code"]][-registry["flips_window"]["n"]:]
        route = router.route(payload, registry, policy, source=station, now_ts=int(moment.timestamp()))
        name = route["route"]
        if name == "AUTO_ACTION":
            raise RuntimeError("automatic actions are prohibited in the pilot")
        routes[name] += 1
        totals["hours_with_input"] += present
        totals["hours_with_model"] += model is not None
        totals["labeled_hours"] += expected_event is not None
        totals["positive_hours"] += expected_event is True
        totals["labeled_pass_hours"] += expected_event is not None and name == "PASS"
        totals["positive_hours_in_pass"] += expected_event is True and name == "PASS"
        totals["baseline_recorded_hours"] += baseline is not None
        totals["baseline_alert_hours"] += baseline is True
        paired = baseline is not None and expected_event is not None
        totals["paired_labeled_hours"] += paired
        totals["paired_positive_hours"] += paired and expected_event
        totals["paired_baseline_positive_hours_without_alert"] += paired and expected_event and not baseline
        totals["paired_positive_hours_in_pass"] += paired and expected_event and name == "PASS"
        totals["paired_icsp_proposal_hours"] += paired and name == "PROPOSE_ACTION"
        totals["paired_baseline_alert_hours"] += paired and baseline
        if audit is not None:
            record = {"station": station, "as_of": stamp, "decision": payload["decision"],
                      "registry": registry["registry"], "reg_hash": registry["_hash"],
                      "policy": policy["policy"], "policy_hash": policy["_hash"],
                      "code": codes[-1], "route": name, "reasons": route["reasons"], "payload": payload,
                      "operator_review": "pending" if name in {"PROPOSE_ACTION", "ESCALATE_MISSING"} else None,
                      "baseline_alert": baseline, "event_within_12h": expected_event}
            audit.write(json.dumps(record, ensure_ascii=False) + "\n")
        moment += HOUR
    hours = int((end - start) / HOUR)
    positive = totals["positive_hours"]
    return {"station": station, "start_utc_inclusive": start.isoformat(), "end_utc_exclusive": end.isoformat(),
            "mode": "historical_frozen_hackberry_model" if artifact else "station_export",
            "hours": hours, **dict(totals), "routes": dict(routes),
            "pass_pct": round(100 * routes["PASS"] / hours, 4),
            "positive_hours_in_pass_pct": round(100 * totals["positive_hours_in_pass"] / positive, 4) if positive else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--start", required=True, type=timestamp)
    parser.add_argument("--end", required=True, type=timestamp)
    parser.add_argument("--station", required=True)
    parser.add_argument("--archive-hackberry", action="store_true",
                        help="Use the frozen Hackberry model for this station's historical export")
    parser.add_argument("--audit", type=Path, help="Write a new JSONL file of routed observations")
    args = parser.parse_args()
    if args.archive_hackberry and args.station != "USGS-073802512":
        parser.error("--archive-hackberry is only for USGS-073802512")
    if args.end <= args.start:
        parser.error("--end must be after --start")
    raw = args.csv.read_bytes()
    rows = read_rows(raw, args.archive_hackberry)
    model_raw = MODEL_PATH.read_bytes() if args.archive_hackberry else None
    model = json.loads(model_raw) if model_raw else None
    if args.audit:
        with args.audit.open("x", encoding="utf-8") as audit:
            summary = evaluate(rows, args.start, args.end, args.station, model, audit)
    else:
        summary = evaluate(rows, args.start, args.end, args.station, model)
    summary["input_sha256"] = hashlib.sha256(raw).hexdigest()
    summary["model_artifact_sha256"] = hashlib.sha256(model_raw).hexdigest() if model_raw else None
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

