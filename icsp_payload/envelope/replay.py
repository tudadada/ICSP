"""OPTIONAL anti-replay + TTL guard for the standalone envelope (monotonic seq per sender)."""
import time
from typing import Dict, Optional


class ReplayGuard:
    def __init__(self, max_clock_skew_s: int = 30) -> None:
        self.max_clock_skew_s = int(max_clock_skew_s)
        self.last_seq: Dict[str, int] = {}

    def check(self, sender: str, seq: int, ts: int, ttl: int, now_ts: Optional[int] = None) -> Optional[str]:
        if seq <= 0:
            return f"Invalid seq={seq}"
        if ttl <= 0:
            return f"Invalid ttl={ttl}"
        now = int(time.time()) if now_ts is None else int(now_ts)
        if now - ts > ttl:
            return f"Expired: age {now - ts}s > ttl {ttl}s"
        if ts - now > self.max_clock_skew_s:
            return f"Future timestamp beyond clock skew ({ts - now}s)"
        if seq <= self.last_seq.get(sender, 0):
            return f"Replay or out-of-order seq={seq} <= {self.last_seq.get(sender, 0)} for {sender!r}"
        return None

    def commit(self, sender: str, seq: int) -> None:
        """Advance only after signature AND payload checks succeed."""
        if seq > self.last_seq.get(sender, 0):
            self.last_seq[sender] = seq
