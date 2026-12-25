"""Refreshes the shared job pool: list, fetch new jobs, classify, store, close old ones."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field

from .classify import classify, is_plausible_title, names_chip_work
from .connectors import CONNECTORS
from .experience import parse_experience
from .http import FetchError, NotFound, PoliteClient
from .models import Company, Posting
from .store import Store
from .taxonomy import load_taxonomy

DETAIL_WORKERS = 4  # per company; the client also spaces out requests to each site


@dataclass
class Report:
    company: str
    listed: int = 0
    added: int = 0
    closed: int = 0
    failed: int = 0
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


async def refresh_company(
    client: PoliteClient, store: Store, company: Company, india_only: bool = True
) -> Report:
    report = Report(company.name)
    connector = CONNECTORS[company.platform]
    try:
        listing = await connector.list_postings(client, company, load_taxonomy().search_terms, india_only)
    except (FetchError, KeyError, IndexError, TypeError) as exc:
        # Keep the stored jobs: a site we cannot read has not closed its jobs.
        report.error = f"{type(exc).__name__}: {exc}"
        return report

    report.listed, report.warnings = len(listing.postings), listing.warnings
    wanted = names_chip_work if company.mixed else is_plausible_title
    relevant = [p for p in listing.postings if wanted(p.title)]
    known = store.open_titles(company.id)
    new = [
        p
        for p in relevant
        if p.external_id not in known or (not listing.titles_are_guesses and known[p.external_id] != p.title)
    ]
    seen = {p.external_id for p in listing.postings}
    store.touch(company.id, [i for i in known if i in seen])

    workers = asyncio.Semaphore(DETAIL_WORKERS)

    async def add(posting: Posting) -> None:
        async with workers:
            try:
                if not listing.has_details:
                    posting = await connector.add_details(client, company, posting)
            except NotFound:
                return
            except (FetchError, KeyError, TypeError, ValueError):
                report.failed += 1
                return
        store.save(
            posting,
            classify(posting.title, posting.description, mixed_employer=company.mixed),
            parse_experience(posting.title, posting.description),
        )
        report.added += 1

    async def still_open(external_id: str) -> bool:
        async with workers:
            probe = Posting(company.id, external_id, known[external_id], "")
            try:
                await connector.add_details(client, company, probe)
            except NotFound:
                return False
            except (FetchError, KeyError, TypeError, ValueError):
                report.failed += 1
            return True

    await asyncio.gather(*(add(p) for p in new))

    missing = [i for i in store.open_titles(company.id, listing.country) if i in known and i not in seen]
    if listing.complete:
        gone = missing
    else:
        # A search can miss an open job, so ask about each one before closing it.
        open_flags = await asyncio.gather(*(still_open(i) for i in missing))
        gone = [i for i, is_open in zip(missing, open_flags, strict=True) if not is_open]
    store.close(company.id, gone)
    report.closed = len(gone)
    return report


async def refresh(
    store: Store,
    companies: list[Company],
    *,
    india_only: bool = True,
    on_done: Callable[[Report], None] = lambda report: None,
    client: PoliteClient | None = None,
) -> list[Report]:
    async with client or PoliteClient() as shared:

        async def run(company: Company) -> Report:
            report = await refresh_company(shared, store, company, india_only)
            on_done(report)
            return report

        return list(await asyncio.gather(*(run(c) for c in companies)))
