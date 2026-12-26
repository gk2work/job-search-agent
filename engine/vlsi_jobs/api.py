"""The website's API. CVs are read in memory and never stored or logged. See people.py for accounts."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Annotated

import anyio
import anyio.to_process
import anyio.to_thread
import sqlalchemy as sa
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi import Path as InPath
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .accounts import Accounts
from .apply import lines_for_job, what_they_ask
from .cv.profile import build_profile
from .cv.read import MAX_BYTES, UnreadableCV, read_cv
from .limits import Limiter, visitor
from .mail import Mailer, Settings
from .match import Match
from .people import MAX_ID, people_router
from .places import CITIES, find_cities
from .search import Search, find_matches, safe_link
from .store import Store
from .taxonomy import load_companies, load_skills, load_taxonomy

READ_SECONDS = 20
READERS = 2  # CVs read at the same time
MAX_JOBS = 500
MAX_JSON = 64 * 1024  # everything except a CV is small
CVS_PER_HOUR = 30  # from one visitor, as are the limits below
SEARCHES_PER_MINUTE = 60
JobId = Annotated[int, InPath(ge=1, le=MAX_ID)]
WEBSITE = Path(__file__).parent.parent.parent / "web" / "dist"


def draft_profile(data: bytes) -> dict:
    """Runs in a separate process, so a file that hangs or crashes the reader cannot stop the site."""
    try:
        return build_profile(read_cv(data)).as_dict()
    except UnreadableCV as exc:
        return {"error": str(exc)}


def _read_text(data: bytes) -> dict:
    """Runs in a separate process, like `draft_profile`."""
    try:
        return {"text": read_cv(data)}
    except UnreadableCV as exc:
        return {"error": str(exc)}


async def _body(request: Request) -> bytes:
    """Stops reading as soon as the limit is passed, whatever size the browser claims."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "This file is larger than 4 MB. Please upload a smaller one.")
    if not data:
        raise HTTPException(422, "No file was received. Please choose your CV again.")
    return bytes(data)


def _refusal(request: Request, hosted: bool) -> JSONResponse | None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return None
    # Another website may not act as a signed-in visitor. Every current browser sends this header.
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return JSONResponse({"detail": "This request came from another website."}, 403)
    if not re.fullmatch(r"/api/(jobs/\d+/)?cv", request.url.path):
        size = request.headers.get("content-length", "0")
        # A host has its own limit, and may pass requests on without saying their size.
        unsized = "transfer-encoding" in request.headers and not hosted
        if unsized or not size.isdecimal() or int(size) > MAX_JSON:
            return JSONResponse({"detail": "This request is too large."}, 413)
    return None


def create_app(store: Store, accounts: Accounts, mailer: Mailer, settings: Settings) -> FastAPI:
    app = FastAPI(title="VLSI Job", docs_url=None, redoc_url=None, openapi_url=None)
    readers = anyio.CapacityLimiter(READERS)
    taxonomy = load_taxonomy()
    company_names = {c.id: c.name for c in load_companies()[0]}

    limiter = Limiter()

    def limit(request: Request, action: str, most: int, seconds: int) -> None:
        # A host such as Vercel stands in between, and says who is really asking.
        address = request.headers.get("x-real-ip") if settings.hosted else None
        who = visitor(address or (request.client.host if request.client else None))
        if not limiter.allow(action, who, most, seconds):
            raise HTTPException(429, "That’s a lot of requests in a short time. Please try again later.")

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        # One sentence, and without repeating what was sent.
        reason = exc.errors()[0]["msg"].removeprefix("Value error, ")
        return JSONResponse({"detail": reason}, 422)

    @app.middleware("http")
    async def headers(request: Request, call_next) -> Response:
        response = _refusal(request, settings.hosted) or await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
        )
        if settings.secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def coverage() -> dict:
        jobs, companies, updated = store.coverage("IN")
        return {
            "jobs": jobs,
            "companies": sorted((company_names.get(c, c) for c in companies), key=str.lower),
            "updated": updated and updated.date().isoformat(),
        }

    @app.get("/api/options")
    def options() -> dict:
        groups: dict[str, list[str]] = {}
        for skill in load_skills():
            groups.setdefault(skill.group, []).append(skill.name)
        return {
            "domains": [{"id": d.id, "name": d.name, "group": d.group} for d in taxonomy.domains.values()],
            "skills": groups,
            "cities": list(CITIES),
            "coverage": coverage(),
        }

    async def read_upload(request: Request, reader: Callable[[bytes], dict]) -> dict:
        limit(request, "cv", CVS_PER_HOUR, 3600)
        data = await _body(request)
        found = None
        with anyio.move_on_after(READ_SECONDS):
            try:
                found = await anyio.to_process.run_sync(reader, data, cancellable=True, limiter=readers)
            except anyio.BrokenWorkerProcess:
                found = None
        if found is None:
            raise HTTPException(422, "We could not read this file. Please try exporting it as a new PDF.")
        if "error" in found:
            raise HTTPException(422, found["error"])
        return found

    @app.post("/api/cv")
    async def cv(request: Request) -> dict:
        return await read_upload(request, draft_profile)

    def find_job(job_id: int) -> sa.Row:
        job = store.job(job_id)
        if not job:
            raise HTTPException(404, "This job is no longer in our list.")
        return job

    @app.post("/api/jobs/{job_id}/help")
    def application_help(job_id: JobId, search: Search, request: Request) -> dict:
        limit(request, "jobs", SEARCHES_PER_MINUTE, 60)
        job = find_job(job_id)
        return {
            "title": job.title,
            "company": company_names.get(job.company_id, job.company_id),
            "cities": find_cities(job.location),
            "domain": job.domain,
            "url": safe_link(job.url),
            "closed": job.closed_at is not None,
            **what_they_ask(job, search),
        }

    @app.post("/api/jobs/{job_id}/cv")
    async def cv_for_job(job_id: JobId, request: Request) -> dict:
        """Lines from the CV that answer this advert. Like every CV, it is read and then forgotten."""
        job = await anyio.to_thread.run_sync(find_job, job_id)
        found = await read_upload(request, _read_text)
        return lines_for_job(found["text"], job)

    people, who_is = people_router(store, accounts, mailer, settings, limit, company_names)
    app.include_router(people)

    @app.post("/api/jobs")
    def jobs(search: Search, request: Request) -> dict:
        limit(request, "jobs", SEARCHES_PER_MINUTE, 60)
        rows = store.adverts("IN")
        entries, left_out = find_matches(rows, search, date.today())
        user = who_is(request)
        tracked = {(t.company_id, t.external_id): t for t in accounts.tracked(user.id)} if user else {}
        return {
            "total": len(entries),
            "left_out": left_out,
            "jobs": [entry(match, adverts, tracked) for match, adverts in entries[:MAX_JOBS]],
        }

    def entry(match: Match, adverts: list, tracked: dict) -> dict:
        row = adverts[0]
        mine = next((t for a in adverts if (t := tracked.get((a.company_id, a.external_id)))), None)
        return {
            "id": row.id,
            "tracked": mine and {"id": mine.id, "status": mine.status},
            "title": row.title,
            "company": company_names.get(row.company_id, row.company_id),
            "cities": list(dict.fromkeys(c for a in adverts for c in find_cities(a.location))),
            "location": row.location,
            "domain": taxonomy.domains[row.domain].name,
            "posted_on": row.posted_on.isoformat() if row.posted_on else None,
            "url": safe_link(row.url),
            "more": [link for a in adverts[1:] if (link := safe_link(a.url))],
            **asdict(match),
        }

    if WEBSITE.is_dir():
        app.mount("/", StaticFiles(directory=WEBSITE, html=True))
    return app
