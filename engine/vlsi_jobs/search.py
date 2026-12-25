"""What a person is looking for, and the open jobs that fit it. Used by the website and by alerts."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from pydantic import BaseModel, Field, field_validator

from .match import Match, merge_repeats, rank
from .places import CITIES, find_cities
from .taxonomy import load_skills, load_taxonomy


def _known(chosen: list[str], choices: Iterable[str]) -> list[str]:
    unknown = set(chosen) - set(choices)
    if unknown:
        raise ValueError(f"Unknown choice: {', '.join(sorted(unknown))}")
    return chosen


class Search(BaseModel):
    """A confirmed profile. It holds nothing else from the CV: no name, employer or contact details."""

    domains: list[str] = Field(min_length=1, max_length=5)
    years: float = Field(ge=0, le=45)
    cities: list[str] = Field(default=[], max_length=len(CITIES))  # none means anywhere in India
    skills: list[str] = Field(default=[], max_length=200)

    @field_validator("domains")
    @classmethod
    def _domains(cls, value: list[str]) -> list[str]:
        return _known(value, load_taxonomy().domains)

    @field_validator("cities")
    @classmethod
    def _cities(cls, value: list[str]) -> list[str]:
        return _known(value, CITIES)

    @field_validator("skills")
    @classmethod
    def _skills(cls, value: list[str]) -> list[str]:
        return _known(value, (s.name for s in load_skills()))


def find_matches(rows: Iterable, search: Search, today: date) -> tuple[list[tuple[Match, list]], int]:
    """([(match, adverts)] best first, number of adverts left out for their experience).

    `rows` should include repeat adverts: they are merged here, and each may name another city.
    """
    wanted, places = set(search.domains), set(search.cities)
    nearby = [
        row
        for row in rows
        if (row.domain in wanted or wanted & set(row.secondary_domains))
        and (not places or places & set(find_cities(row.location)))
    ]
    ranked, left_out = rank(
        nearby, domains=wanted, skills=set(search.skills), years=search.years, today=today
    )
    return merge_repeats(ranked), left_out


def safe_link(url: str) -> str | None:
    """Employers' text is untrusted: only ordinary web links reach a page or an email."""
    return url if url.startswith("https://") and not any(c.isspace() for c in url) else None
