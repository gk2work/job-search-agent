"""A polite HTTP client: honest user agent, robots.txt, per-platform pacing, limited retries."""

from __future__ import annotations

import asyncio
import logging
import ssl
import time
from collections import defaultdict
from typing import Any, Self
from urllib.parse import urljoin, urlsplit

import httpx
import truststore
from protego import Protego

log = logging.getLogger(__name__)

USER_AGENT = "vlsi-job-engine/0.1"
MAX_COOL_DOWN = 120.0

# Seconds between requests to one platform, unless its robots.txt asks for longer.
PACE = 0.5
MAX_REDIRECTS = 5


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
            transport=transport,
            # Use the computer's own certificate store, as browsers do. Some career sites need it.
            verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT),
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        self._interval, self._retries, self._cool_down = interval, retries, cool_down
        self._refusals: dict[str, int] = defaultdict(int)  # in a row, per platform
        self._challenged: set[str] = set()  # platforms that asked for proof of a human
        self._resume_at: dict[str, float] = defaultdict(float)
        self._turn: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._robots: dict[str, Protego] = {}
        self._crawl_delay: dict[str, float] = defaultdict(float)  # asked for in robots.txt
        self._robots_lock: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._http.aclose()

    async def json(self, url: str, *, body: Any = None) -> Any:
        response = await self._fetch(url, body)
        try:
            return response.json()
        except ValueError as exc:
            raise FetchError(f"not JSON: {url}") from exc

    async def text(self, url: str) -> str:
        return (await self._fetch(url, accept="*/*")).text

    async def _fetch(self, url: str, body: Any = None, accept: str | None = None) -> httpx.Response:
        for _ in range(MAX_REDIRECTS + 1):
            # Asked again after a redirect: the page it leads to has rules of its own.
            await self._check_robots(url)
            response = await self._send(url, body, accept)
            if not response.is_redirect:
                break
            url, body = urljoin(url, response.headers["location"]), None
        else:
            raise FetchError(f"too many redirects, ending at {url}")
        if response.status_code in (404, 410):
            raise NotFound(url)
        if response.status_code in (401, 403, 406):
            raise Blocked(f"{response.status_code} from {url}")
        if response.status_code >= 400:
            raise FetchError(f"{response.status_code} from {url}")
        return response

    async def _send(
        self, url: str, body: Any = None, accept: str | None = None, follow: bool = False
    ) -> httpx.Response:
        platform = _platform(url)
        headers = {"Accept": accept} if accept else None
        for attempt in range(self._retries + 1):
            await self._wait_turn(platform)
            if platform in self._challenged:
                raise Blocked(f"{platform} asks for proof of a human visitor")
            try:
                response = await (
                    self._http.get(url, headers=headers, follow_redirects=follow)
                    if body is None
                    else self._http.post(url, json=body)
                )
            except httpx.HTTPError as exc:
                log.info("%s %s", type(exc).__name__, url)
                if attempt == self._retries:
                    raise FetchError(f"{type(exc).__name__}: {url}") from exc
                delay = 2.0**attempt
            else:
                log.debug("%s %s", response.status_code, url)
                if response.headers.get("cf-mitigated") == "challenge":
                    # Bot protection, whatever the status code says. Waiting and asking again
                    # would be working around it, so nothing more is sent to this platform.
                    self._challenged.add(platform)
                    raise Blocked(f"{platform} asks for proof of a human visitor")
                if response.status_code != 429 and response.status_code < 500:
                    self._refusals[platform] = 0
                    return response
                if attempt == self._retries:
                    raise FetchError(f"{response.status_code} from {url}")
                retry_after = response.headers.get("retry-after", "")
                delay = (
                    float(retry_after)
                    if retry_after.isdigit()
                    else self._cool_down * 2 ** self._refusals[platform]
                )
            self._refusals[platform] += 1
            delay = min(delay, MAX_COOL_DOWN)
            log.info("%s is refusing or failing; waiting %.0f s", platform, delay)
            self._pause(platform, delay)
        raise AssertionError("unreachable")

    def _pause(self, platform: str, seconds: float) -> None:
        """Hold back every request to the platform, not only the one that was refused."""
        self._resume_at[platform] = max(self._resume_at[platform], time.monotonic() + seconds)

    async def _wait_turn(self, platform: str) -> None:
        async with self._turn[platform]:
            # Checked again after sleeping, since another request may have been refused meanwhile.
            while (wait := self._resume_at[platform] - time.monotonic()) > 0:
                await asyncio.sleep(wait)
            pace = max(PACE if self._interval is None else self._interval, self._crawl_delay[platform])
            self._resume_at[platform] = time.monotonic() + pace

    async def _check_robots(self, url: str) -> None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        async with self._robots_lock[origin]:
            if origin not in self._robots:
                response = await self._send(origin + "/robots.txt", accept="*/*", follow=True)
                # RFC 9309: a missing or refused robots.txt places no limits.
                rules = Protego.parse(response.text if response.status_code < 400 else "")
                self._robots[origin] = rules
                platform = _platform(url)
                self._crawl_delay[platform] = max(
                    self._crawl_delay[platform], rules.crawl_delay(USER_AGENT) or 0.0
                )
        if not self._robots[origin].can_fetch(url, USER_AGENT):
            raise Blocked(f"robots.txt disallows {url}")
