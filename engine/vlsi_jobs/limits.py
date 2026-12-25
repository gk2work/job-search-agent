"""Limits on repeated requests, kept in memory. Enough for one server process; it forgets on restart."""

from __future__ import annotations

import ipaddress
import threading
import time
from collections import deque
from collections.abc import Callable

TIDY_ABOVE = 10_000  # visitors remembered before old ones are cleared out


class Limiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.seen: dict[tuple[str, str], tuple[int, deque[float]]] = {}

    def allow(self, action: str, who: str, most: int, seconds: int) -> bool:
        now = self.clock()
        with self.lock:
            if len(self.seen) > TIDY_ABOVE:
                self.seen = {k: v for k, v in self.seen.items() if v[1] and now - v[1][-1] < v[0]}
            _, times = self.seen.setdefault((action, who), (seconds, deque()))
            while times and now - times[0] >= seconds:
                times.popleft()
            if len(times) >= most:
                return False
            times.append(now)
            return True


def visitor(address: str | None) -> str:
    """One home or office. IPv6 networks hand each device many addresses, so those count as one."""
    try:
        ip = ipaddress.ip_address(address or "")
    except ValueError:
        return address or "unknown"
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else str(ip)
