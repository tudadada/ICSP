"""Agent B — Coordinator / A2A v1.0 Server for ICSP v0.8/v0.9 state handoff.

Receives A2A v1.0 Messages over HTTP JSON-RPC, verifies A2A-Extensions, extracts ICSP Parts,
routes deterministically with StatefulRouter, records human review decisions, and writes audit_log.jsonl.
"""
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Dict, Optional

import a2a.types as _a2a_types
from google.protobuf.json_format import ParseDict

from icsp_payload import expand_payload, load_policy, load_registry
from icsp_payload.export.a2a import (
    EXTENSION_URI,
    build_agent_card,
    extension_requested,
    from_a2a_part,
    route_to_task_state,
)
from icsp_payload.ops import StatefulRouter
from icsp_payload.router import RouterConfig


class CoordinatorAgent:
    """In-process A2A coordinator core used both by HTTP server and unit tests."""

    def __init__(
        self,
        reg: dict,
        policy: dict,
        ctx_store: Dict[str, dict],
        tier2_fn: Optional[Callable[[dict, dict], dict]] = None,
        review_fn: Optional[Callable[[dict, dict], dict]] = None,
        audit_path: Optional[str] = None,
        config: Optional[RouterConfig] = None,
    ) -> None:
        self.reg = reg
        self.policy = policy
        self.ctx_store = ctx_store
        self.cfg = config or RouterConfig(allow_auto_action=False)
        self.router = StatefulRouter(config=self.cfg, stuck_ticks=6, cooldown_ticks=3)
        self.tier2_fn = tier2_fn or self._default_tier2
        self.review_fn = review_fn or self._default_reviewer
        self.audit_path = audit_path
        self.audit_records = []

    def _default_tier2(self, payload_v08: dict, rr: dict) -> dict:
        dec = payload_v08["decision"]
        return {
            "analyst": "tier2_specialist_stub",
            "summary": f"Inspected body; p_event={dec.get('p_event')}, n_danger={dec['n_danger']}, reasons={rr['reasons']}",
        }

    def _default_reviewer(self, payload_v08: dict, rr: dict) -> dict:
        band = rr.get("action_band")
        return {
            "decision": "approved" if band in (1, 2) else "noted",
            "reviewer": "simulated_operator",
            "note": f"Reviewed action_band={band} for as_of={payload_v08.get('as_of')}",
            "reviewed_at": int(time.time()),
        }

    def handle_a2a_message(self, a2a_msg: dict, headers: Dict[str, str], now_ts: Optional[int] = None) -> dict:
        t0 = time.perf_counter_ns()
        if not extension_requested(headers):
            return {"taskState": "TASK_STATE_COMPLETED", "note": "A2A-Extensions not active; plain-text ack"}

        ParseDict(a2a_msg, _a2a_types.Message())
        icsp_parts = [p for p in a2a_msg.get("parts", []) if "data" in p]
        if not icsp_parts:
            raise ValueError("No ICSP data part in A2A message")
        raw_payload = from_a2a_part(icsp_parts[0])
        ctx_id = raw_payload.get("ctx")

        # Expand v0.9 provenance context if present before StatefulRouter
        if raw_payload.get("icsp") == "0.9":
            if ctx_id not in self.ctx_store:
                rr = {"route": "REJECT_INVALID", "action_band": None, "pull_body": False,
                      "reasons": [f"[E_CTX] Unknown ctx {ctx_id!r}"], "metrics": {}}
                expanded = raw_payload
            else:
                expanded = expand_payload(raw_payload, self.ctx_store)
                rr = self.router.route(expanded, self.reg, self.policy, source="water-station-01", now_ts=now_ts)
        else:
            expanded = raw_payload
            rr = self.router.route(expanded, self.reg, self.policy, source="water-station-01", now_ts=now_ts)

        routing_ms = (time.perf_counter_ns() - t0) / 1e6
        route = rr["route"]
        task_state = (
            "TASK_STATE_WORKING" if route == "DEGRADED_FALLBACK" else route_to_task_state(route)
        )

        tier2_out = None
        if route == "LLM_DEEP_INSPECT":
            try:
                tier2_out = self.tier2_fn(expanded, rr)
                self.router.breaker.record_success()
            except Exception as exc:
                self.router.breaker.record_failure(now_ts=now_ts)
                tier2_out = {"error": str(exc)}

        human_review = None
        if route == "PROPOSE_ACTION":
            human_review = self.review_fn(expanded, rr)

        rec = {
            "messageId": a2a_msg.get("messageId"),
            "as_of": raw_payload.get("as_of"),
            "route": route,
            "taskState": task_state,
            "action_band": rr.get("action_band"),
            "reasons": rr.get("reasons", []),
            "ctx": ctx_id,
            "routing_ms": round(routing_ms, 4),
            "tier2": tier2_out,
            "human_review": human_review,
        }
        self.audit_records.append(rec)
        if self.audit_path:
            with open(self.audit_path, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec


def start_http_server(coord: CoordinatorAgent, host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    def make_card(port):
        return build_agent_card(
            name="ICSP Coordinator B",
            description="Deterministic ICSP v0.8/v0.9 Tier-1 coordinator over A2A v1.0",
            url=f"http://{host}:{port}/a2a",
            registries=[coord.reg],
            policies=[coord.policy],
            contexts=list(coord.ctx_store.values()),
        )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def do_GET(self):  # noqa: N802
            if self.path == "/.well-known/agent-card.json":
                body = json.dumps(make_card(self.server.server_port)).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self):  # noqa: N802
            ln = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(ln).decode("utf-8"))
            hdrs = {k: v for k, v in self.headers.items()}
            res = coord.handle_a2a_message(req["params"]["message"], hdrs)
            resp = json.dumps({"jsonrpc": "2.0", "id": req.get("id"), "result": res}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)

    return ThreadingHTTPServer((host, port), Handler)
