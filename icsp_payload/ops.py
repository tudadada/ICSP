"""OPTIONAL stateful operational safeguards on top of route_message (carried over from v0.7):
stuck-sensor detection, anti-flapping hysteresis, Tier-2 circuit breaker.

Transport concerns (replay, signatures, idempotency, rate limiting) are NOT here: use the
envelope (A2A / MQTT / icsp_payload.envelope).
"""
import time
from typing import Dict, Iterable, List, Optional, Tuple

from .modes import to_axis_ids
from .router import RouterConfig, route_message


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, cooldown_s: int = 60) -> None:
        self.failure_threshold, self.cooldown_s = int(failure_threshold), int(cooldown_s)
        self.failures, self.opened_at = 0, None

    def record_failure(self, now_ts: Optional[int] = None) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.opened_at = int(time.time()) if now_ts is None else int(now_ts)

    def record_success(self) -> None:
        self.failures, self.opened_at = 0, None

    def is_open(self, now_ts: Optional[int] = None) -> bool:
        if self.opened_at is None:
            return False
        now = int(time.time()) if now_ts is None else int(now_ts)
        if now - self.opened_at >= self.cooldown_s:
            self.failures, self.opened_at = 0, None
            return False
        return True


class StatefulRouter:
    def __init__(self, config: Optional[RouterConfig] = None, stuck_ticks: int = 6, cooldown_ticks: int = 3,
                 t2_failure_threshold: int = 3, t2_cooldown_s: int = 60,
                 accepted_hashes: Optional[Iterable[str]] = None) -> None:
        self.cfg = config or RouterConfig()
        self.stuck_ticks, self.cooldown_ticks = int(stuck_ticks), int(cooldown_ticks)
        self.accepted_hashes = set(accepted_hashes or [])
        self.breaker = CircuitBreaker(t2_failure_threshold, t2_cooldown_s)
        self._last: Dict[Tuple[str, str], Dict[str, Tuple[float, int]]] = {}
        self._cool: Dict[Tuple[str, str], Tuple[int, int]] = {}

    def _stuck(self, key: Tuple[str, str], msg: dict) -> List[str]:
        tr = self._last.setdefault(key, {})
        seen, stuck = set(), []
        for n in msg.get("nets", []):
            for aid, row in (n.get("body") or {}).items():
                if row is None:
                    continue
                val = float(row[0])
                seen.add(aid)
                prev = tr.get(aid)
                cnt = prev[1] + 1 if prev is not None and prev[0] == val else 1
                tr[aid] = (val, cnt)
                if cnt >= self.stuck_ticks:
                    stuck.append(aid)
        for aid in list(tr):
            if aid not in seen:
                del tr[aid]
        return stuck

    def route(self, msg: dict, reg: dict, policy: Optional[dict] = None, source: str = "agent_a",
              now_ts: Optional[int] = None) -> dict:
        """`source` identifies the sender (taken from the envelope, not from the payload)."""
        rr = route_message(msg, reg, policy, self.cfg, accepted_hashes=self.accepted_hashes)
        if rr["route"] == "REJECT_INVALID":
            return rr
        key = (str(source), reg["registry"])
        stuck = self._stuck(key, to_axis_ids(msg, reg))
        if stuck and rr["route"] in ("PASS", "PROPOSE_ACTION", "AUTO_ACTION"):
            rr.update(route="LLM_DEEP_INSPECT", pull_body=True)
            rr["reasons"].append(f"sensor_stuck:{','.join(stuck)}")
        band = 0 if rr.get("action_band") is None else int(rr["action_band"])
        if rr["route"] == "LLM_DEEP_INSPECT":
            self._cool[key] = (self.cooldown_ticks, band)
        elif rr["route"] == "PASS" and key in self._cool:
            rem, prev_band = self._cool[key]
            if rem > 0 and band >= prev_band:
                self._cool[key] = (rem - 1, prev_band)
                rr.update(route="LLM_DEEP_INSPECT", pull_body=True)
                rr["reasons"].append(f"hysteresis_hold:{rem}")
            else:
                del self._cool[key]
        if rr["route"] == "LLM_DEEP_INSPECT" and self.breaker.is_open(now_ts):
            rr.update(route="DEGRADED_FALLBACK", pull_body=False)
            rr["reasons"].append("tier2_circuit_open")
        return rr
