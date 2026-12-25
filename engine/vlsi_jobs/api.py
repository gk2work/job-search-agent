"""The website's API. CVs are read in memory and never stored or logged."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import anyio
import anyio.to_process
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .cv.profile import build_profile
from .cv.read import MAX_BYTES, UnreadableCV, read_cv
from .places import CITIES, find_cities
from .store import Store
from .taxonomy import load_companies, load_skills, load_taxonomy

READ_SECONDS = 20
READERS = 2  # CVs read at the same time
MAX_JOBS = 100
WEBSITE = Path(__file__).parent.parent.parent / "web" / "dist"


class Search(BaseModel):
    domains: list[str] = Field(min_length=1, max_length=5)
    years: float = Field(ge=0, le=45)
    cities: list[str] = Field(default=[], max_length=len(CITIES))  # none means anywhere in India


def draft_profile(data: bytes) -> dict:
    """Runs in a separate process, so a file that hangs or crashes the reader cannot stop the site."""
    try:
        return build_profile(read_cv(data)).as_dict()
    except UnreadableCV as exc:
        return {"error": str(exc)}


async def _body(request: Request) -> bytes:
    """Stops reading as soon as the limit is passed, whatever size the browser claims."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "This file is larger than 5 MB. Please upload a smaller one.")
    if not data:
        raise HTTPException(422, "No file was received. Please choose your CV again.")
    return bytes(data)


def create_app(store: Store) -> FastAPI:
    app = FastAPI(title="VLSI jobs", docs_url=None, redoc_url=None, openapi_url=None)
    readers = anyio.CapacityLimiter(READERS)
    taxonomy = load_taxonomy()
    company_names = {c.id: c.name for c in load_companies()[0]}

    @app.middleware("http")
    async def headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/options")
    def options() -> dict:
        groups: dict[str, list[str]] = {}
        for skill in load_skills():
            groups.setdefault(skill.group, []).append(skill.name)
        return {
            "domains": [{"id": d.id, "name": d.name, "group": d.group} for d in taxonomy.domains.values()],
            "skills": groups,
            "cities": list(CITIES),
        }

    @app.post("/api/cv")
    async def cv(request: Request) -> dict:
        data = await _body(request)
        profile = None
        with anyio.move_on_after(READ_SECONDS):
            try:
                profile = await anyio.to_process.run_sync(
                    draft_profile, data, cancellable=True, limiter=readers
                )
            except anyio.BrokenWorkerProcess:
                profile = None
        if profile is None:
            raise HTTPException(422, "We could not read this file. Please try exporting it as a new PDF.")
        if "error" in profile:
            raise HTTPException(422, profile["error"])
        return profile

    @app.post("/api/jobs")
    def jobs(search: Search) -> dict:
        unknown = set(search.domains) - taxonomy.domains.keys() | set(search.cities) - CITIES.keys()
        if unknown:
            raise HTTPException(422, f"Unknown choice: {', '.join(sorted(unknown))}")
        rows = store.search(domains=search.domains, country="IN", years=search.years, limit=None)
        found = []
        for row in rows:
            cities = find_cities(row.location)
            if search.cities and not set(search.cities) & set(cities):
                continue
            found.append(
                {
                    "title": row.title,
                    "company": company_names.get(row.company_id, row.company_id),
                    "cities": cities,
                    "location": row.location,
                    "domain": taxonomy.domains[row.domain].name,
                    "experience_min": row.experience_min,
                    "experience_max": row.experience_max,
                    "posted_on": row.posted_on.isoformat() if isinstance(row.posted_on, date) else None,
                    "url": row.url if row.url.startswith("https://") else None,
                }
            )
        return {"total": len(found), "jobs": found[:MAX_JOBS]}

    if WEBSITE.is_dir():
        app.mount("/", StaticFiles(directory=WEBSITE, html=True))
    return app
