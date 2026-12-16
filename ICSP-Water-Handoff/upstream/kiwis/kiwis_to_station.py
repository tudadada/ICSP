"""Convert local KiWIS dajson files into an ICSP station CSV and quality audit."""
import argparse
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path

STATION_COLUMNS = ("do_mgl", "temp_c", "cond_us", "ph", "turb_fnu")


def timestamp(value):
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ValueError("KiWIS timestamps must include a UTC offset")
    moment = moment.astimezone(timezone.utc)
    if moment.minute or moment.second or moment.microsecond:
        raise ValueError("KiWIS timestamps must align to the hour")
    return moment


def number(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("use null for a missing reading")
    return parsed


def convert(manifest_file, output):
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    if not manifest or not set(manifest).issubset(STATION_COLUMNS):
        raise ValueError("Map one or more supported ICSP station columns")
    rows, records = {}, []
    for name, config in manifest.items():
        path = manifest_file.parent / config["file"]
        dataset, = json.loads(path.read_text(encoding="utf-8"))
        names = [label.strip().casefold() for label in dataset["columns"].split(",")]
        t, v, q = (names.index(column) for column in ("timestamp", "value", "quality code"))
        accepted = set(config["accepted_quality_codes"])
        seen = set()
        for sample in dataset["data"]:
            moment = timestamp(sample[t])
            if moment in seen:
                raise ValueError(f"duplicate hourly value for {name} at {moment.isoformat()}")
            seen.add(moment)
            value = number(sample[v])
            quality = sample[q]
            usable = quality is not None and str(quality) in accepted and value is not None
            rows.setdefault(moment, {})[name] = value if usable else None
            records.append({"time": moment.isoformat(), "column": name, "quality_code": quality,
                            "value": value, "accepted": usable, "input_file": config["file"]})
    output.mkdir()
    with (output / "station.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["time", *STATION_COLUMNS])
        writer.writeheader()
        for moment, values in sorted(rows.items()):
            writer.writerow({"time": moment.isoformat(), **values})
    with (output / "quality.jsonl").open("w", encoding="utf-8") as file:
        for row in records:
            file.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("new_output_directory", type=Path)
    args = parser.parse_args()
    convert(args.manifest, args.new_output_directory)

