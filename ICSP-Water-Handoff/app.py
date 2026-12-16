"""Local, read-only station intake with a separate operator review journal."""
import argparse
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
from pathlib import Path
import sqlite3

from icsp_payload.export.a2a import to_a2a_message
from pilot.run_water_pilot import evaluate, read_rows, timestamp

ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT / "pilot" / "synthetic_station.csv"
REVIEW_ROUTES = {"PROPOSE_ACTION", "ESCALATE_MISSING", "LLM_DEEP_INSPECT", "DEGRADED_FALLBACK"}


def load_run(path, start, end, station, synthetic=False):
    raw = path.read_bytes()
    audit = io.StringIO()
    summary = evaluate(read_rows(raw, historical=False), start, end, station, audit=audit)
    records = []
    for line in audit.getvalue().splitlines():
        record = json.loads(line)
        # A changed payload or route requires a fresh review.
        key_fields = [synthetic, record["station"], record["payload"], record["route"], record["reasons"]]
        record["id"] = hashlib.sha256(json.dumps(key_fields, sort_keys=True).encode()).hexdigest()
        records.append(record)
    return {
        "source": "synthetic" if synthetic else "station CSV",
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "summary": summary,
        "records": records,
    }


def serve(run, db_path, port):
    records = {record["id"]: record for record in run["records"]}
    page = (ROOT / "web" / "index.html").read_bytes()
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS review (
            seq INTEGER PRIMARY KEY, id TEXT NOT NULL, operator TEXT NOT NULL,
            outcome TEXT NOT NULL, note TEXT NOT NULL, recorded_at TEXT NOT NULL
        )""")

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, value, raw=False):
            body = value if raw else json.dumps(value, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8" if raw else "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                return self.reply(200, page, raw=True)
            if self.path == "/api/run":
                reviews = [dict(row) for row in db.execute("SELECT * FROM review ORDER BY seq") if row["id"] in records]
                return self.reply(200, {**run, "reviews": reviews})
            parts = self.path.split("/")
            if len(parts) == 4 and parts[1:3] == ["api", "a2a"] and parts[3] in records:
                record = records[parts[3]]
                return self.reply(200, to_a2a_message(record["payload"], record["id"]))
            return self.reply(404, {"error": "Unknown resource"})

        def do_POST(self):
            if self.path != "/api/review":
                return self.reply(404, {"error": "Unknown resource"})
            origin = self.headers.get("Origin")
            allowed = {f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}"}
            if origin not in allowed or self.headers.get_content_type() != "application/json":
                return self.reply(403, {"error": "Open the local dashboard to record a review"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 8192:
                    raise ValueError()
                data = json.loads(self.rfile.read(length))
                key, operator, outcome, note = (data[field].strip() for field in ("id", "operator", "outcome", "note"))
                if key not in records or records[key]["route"] not in REVIEW_ROUTES:
                    raise ValueError()
                if not 1 <= len(operator) <= 80 or len(note) > 1000 or outcome not in {"acknowledged", "follow_up", "dismissed"}:
                    raise ValueError()
            except (ValueError, KeyError, AttributeError, TypeError):
                return self.reply(400, {"error": "Check the review fields and selected record"})
            reviewed_at = datetime.now(timezone.utc).isoformat()
            with db:
                db.execute("INSERT INTO review (id, operator, outcome, note, recorded_at) VALUES (?, ?, ?, ?, ?)",
                           (key, operator, outcome, note, reviewed_at))
            return self.reply(201, {"recorded_at": reviewed_at})

    try:
        with HTTPServer(("127.0.0.1", port), Handler) as server:
            print(f"ICSP Water Handoff: http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--station")
    parser.add_argument("--start", type=timestamp)
    parser.add_argument("--end", type=timestamp)
    parser.add_argument("--db", type=Path, default=ROOT / "reviews.sqlite3")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.csv:
        if not (args.station and args.start and args.end):
            parser.error("--csv requires --station, --start and --end")
        run = load_run(args.csv, args.start, args.end, args.station)
    else:
        if args.station or args.start or args.end:
            parser.error("station and time options require --csv")
        run = load_run(SAMPLE, timestamp("2026-12-01T00:00:00Z"),
                       timestamp("2026-12-02T00:00:00Z"), "SYNTHETIC-DEMO", synthetic=True)
    serve(run, args.db, args.port)


if __name__ == "__main__":
    main()

