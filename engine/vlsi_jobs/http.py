"""A polite HTTP client: honest user agent, robots.txt, per-platform pacing, limited retries."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from typing import Any, Self
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "vlsi-job-engine/0.1"
MAX_COOL_DOWN = 120.0
MAX_INTERVAL = 10.0

# Seconds between requests. Workday was measured in December 2026: it accepts about one
# request every 2.5 seconds from one address and answers 429 to anything faster.
PACE = {"myworkdayjobs.com": 3.0}
DEFAULT_PACE = 0.5


def _platform(url: str) -> str:
    """Pacing is shared by every company on a platform, because the platform counts them together.

    intel.wd1.myworkdayjobs.com and nvidia.wd5.myworkdayjobs.com are both myworkdayjobs.com.
    """
    return ".".join(urlsplit(url).hostname.split(".")[-2:])


class FetchError(Exception):
    """The site could not be read. Says nothing about whether a job is still open."""


class NotFound(FetchError):
    """The site says the page no longer exists."""


class Blocked(FetchError):
    """The site refuses automated clients. We stop rather than work around it."""


class PoliteClient:
    def __init__(
        self,
        *,
        interval: float | None = None,
        retries: int = 5,
        cool_down: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._http = httpx.AsyncClient(
            timeout=25,
            follow_redirects=True,
            transport=transport,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        self._interval, self._retries, self._cool_down = interval, retries, cool_down
        self._slowdown: dict[str, float] = defaultdict(lambda: 1.0)
        self._resume_at: dict[str, float] = defaultdict(float)
        self._turn: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._robots: dict[str, RobotFileParser] = {}
        self._robots_lock: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._http.aclose()

    async def json(self, url: str, *, body: Any = None) -> Any:
        await self._check_robots(url)
        response = await self._send(url, body)
        if response.status_code in (404, 410):
            raise NotFound(url)
        if response.status_code in (401, 403, 406):
            raise Blocked(f"{response.status_code} from {url}")
        if response.status_code >= 400:
            raise FetchError(f"{response.status_code} from {url}")
        try:
            return response.json()
        except ValueError as exc:
            raise FetchError(f"not JSON: {url}") from exc

    async def _send(self, url: str, body: Any = None, accept: str | None = None) -> httpx.Response:
        platform = _platform(url)
        headers = {"Accept": accept} if accept else None
        for attempt in range(self._retries + 1):
            await self._wait_turn(platform)
            try:
                response = await (
                    self._http.get(url, headers=headers) if body is None else self._http.post(url, json=body)
                )
            except httpx.HTTPError as exc:
                if attempt == self._retries:
                    raise FetchError(f"{type(exc).__name__}: {url}") from exc
                delay = 2.0**attempt
            else:
                if response.status_code != 429 and response.status_code < 500:
                    return response
                if attempt == self._retries:
                    raise FetchError(f"{response.status_code} from {url}")
                retry_after = response.headers.get("retry-after", "")
                self._slowdown[platform] *= 1.25  # refused, so stay slower for the rest of the run
                delay = float(retry_after) if retry_after.isdigit() else self._cool_down * 2**attempt
            self._pause(platform, min(delay, MAX_COOL_DOWN))
        raise AssertionError("unreachable")

    def _pause(self, platform: str, seconds: float) -> None:
        """Hold back every request to the platform, not only the one that was refused."""
        self._resume_at[platform] = max(self._resume_at[platform], time.monotonic() + seconds)

    async def _wait_turn(self, platform: str) -> None:
        async with self._turn[platform]:
            # Checked again after sleeping, since another request may have been refused meanwhile.
            while (wait := self._resume_at[platform] - time.monotonic()) > 0:
                await asyncio.sleep(wait)
            pace = PACE.get(platform, DEFAULT_PACE) if self._interval is None else self._interval
            self._resume_at[platform] = time.monotonic() + min(pace * self._slowdown[platform], MAX_INTERVAL)

    async def _check_robots(self, url: str) -> None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        async with self._robots_lock[origin]:
            if origin not in self._robots:
                parser = RobotFileParser()
                response = await self._send(origin + "/robots.txt", accept="*/*")
                # RFC 9309: a missing or refused robots.txt places no limits.
                parser.parse(response.text.splitlines() if response.status_code < 400 else [])
                self._robots[origin] = parser
        if not self._robots[origin].can_fetch(USER_AGENT, url):
            raise Blocked(f"robots.txt disallows {url}")
