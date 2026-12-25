from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Company:
    id: str
    name: str
    platform: str
    options: dict[str, str]
    mixed: bool = False  # mostly other kinds of work, so a job must prove it is about chips


@dataclass
class Posting:
    """One job as published by the employer."""

    company_id: str
    external_id: str
    title: str
    url: str
    location: str = ""
    country: str | None = None  # ISO 3166 two-letter code
    posted_on: date | None = None
    description: str = ""


@dataclass
class Listing:
    postings: list[Posting]
    # True when the whole board was read, so a job missing from it has closed.
    complete: bool
    # Set when only one country's jobs were read; jobs elsewhere are then left alone.
    country: str | None = None
    # True when the listing already carries descriptions.
    has_details: bool = False
    # True when titles were guessed from web addresses; the real one comes with the details.
    titles_are_guesses: bool = False
    warnings: list[str] = field(default_factory=list)
