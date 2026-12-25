"""Scores a job against a confirmed profile, in plain arithmetic, and says why.

    Domain       40   the job is in a domain the person chose
    Skills       35   how much of what the advert names the person has
    Experience   20   how close their years are to what the job asks
    Freshness     5   newer adverts first

A gap in experience also caps the total, so good skills cannot lift a job that is far too
senior or too junior to the top. Very large gaps are left out and counted.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache

from .taxonomy import load_skills, load_taxonomy

DOMAIN, SKILLS, EXPERIENCE, FRESHNESS = 40, 35, 20, 5

SECONDARY_DOMAIN = 0.6  # the job is mainly in another domain, but uses this one too
SAME_KIND_OF_TOOL = 0.7  # knows Innovus where the advert says ICC2
LANGUAGE_WEIGHT = 0.5  # nearly every advert asks for Python, so it says less about fit
PRIOR = 1.5  # an advert that names one skill should not score 0 or 100 per cent

OPEN_RANGE = 6  # "3+ years" is read as roughly 3 to 9
STALE_DAYS = 90

# (gap in years, highest score allowed). Beyond the last gap the job is left out.
SHORT_CAPS = ((0.5, 100), (1.5, 75), (3, 55))  # see also reach()
OVER_CAPS = ((1, 100), (3, 75), (6, 60))

STRONG, GOOD = 80, 65

# Years usually asked at each level: the median of 1,517 VLSI adverts that state both
# (December 2026). Used only when an advert does not state its years.
LEVELS = [
    (r"\bintern(ship)?\b|\bco-?op\b", "intern", 0, 0),
    (r"\b(new (college )?grad(uate)?|graduate|trainee|fresher|early career|university)\b", "graduate", 0, 1),
    (r"\b(fellow|distinguished|director|vice president|vp)\b", "director or fellow", 15, None),
    (r"\b(senior|sr\.?) principal\b", "senior principal", 12, None),
    (r"\b(principal|mts|member of technical staff)\b", "principal", 10, None),
    (r"\b(senior|sr\.?) (staff|manager)\b", "senior staff", 8, None),
    (r"\bmanager\b", "manager", 10, None),
    (r"\b(staff|architect|lead|leader)\b", "staff or lead", 5, None),
    (r"\b(senior|sr)\b", "senior", 4, None),
]
_LEVELS = [(re.compile(p, re.IGNORECASE), name, low, high) for p, name, low, high in LEVELS]


@dataclass
class Match:
    score: int
    band: str
    has: list[str] = field(default_factory=list)
    similar: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    experience: str = ""


@lru_cache(maxsize=50_000)
def job_skills(description: str) -> tuple[str, ...]:
    lowered = description.lower()
    return tuple(s.name for s in load_skills() if any(t.found_in(description, lowered) for t in s.terms))


@lru_cache
def _tool_kinds() -> dict[str, str]:
    known = {s.name for s in load_skills()}
    return {
        tool: kind
        for kind, tools in load_taxonomy().equivalent_tools.items()
        for tool in tools
        if tool in known
    }


@lru_cache
def _weights() -> dict[str, float]:
    return {s.name: LANGUAGE_WEIGHT if s.group == "Languages" else 1.0 for s in load_skills()}


def skills_fit(wanted: Iterable[str], have: set[str]) -> tuple[float, list[str], list[str], list[str]]:
    """(share covered, skills held, similar tools held, skills missing)."""
    kinds, weights = _tool_kinds(), _weights()
    # "VCS, Xcelium or Questa" is one need, not three.
    needs: dict[str, list[str]] = {}
    for skill in wanted:
        needs.setdefault(kinds.get(skill, skill), []).append(skill)

    earned, possible = PRIOR / 2, PRIOR
    has, similar, missing = [], [], []
    for kind, options in needs.items():
        weight = max(weights[o] for o in options)
        possible += weight
        held = [o for o in options if o in have]
        alike = [t for t in sorted(have) if kinds.get(t) == kind]
        if held:
            earned += weight
            has += held
        elif alike:
            earned += weight * SAME_KIND_OF_TOOL
            similar.append(f"{options[0]} (you know {alike[0]})")
        else:
            missing.append(" or ".join(options))
    missing.sort(key=lambda m: -weights.get(m, 1.0))
    return earned / possible, has, similar, missing


def expected_years(
    title: str, low: int | None, high: int | None
) -> tuple[int | None, int | None, str | None]:
    """(minimum, maximum, level it was inferred from or None if the advert states it)."""
    if low is not None:
        return low, high, None
    for pattern, name, level_low, level_high in _LEVELS:
        if pattern.search(title):
            return level_low, level_high, name
    return None, None, None


def _cap(gap: float, caps: tuple[tuple[float, int], ...]) -> int | None:
    return next((cap for limit, cap in caps if gap <= limit), None)


def reach(years: float) -> float:
    """How far short of the minimum is still worth showing: 2 years for a fresher, up to 3."""
    return min(3.0, 2 + years / 4)


def experience_fit(
    title: str, low: int | None, high: int | None, years: float
) -> tuple[float, int | None, str]:
    """(fit from 0 to 1, highest score allowed or None to leave the job out, explanation)."""
    low, high, level = expected_years(title, low, high)
    if low is None:
        # Not known to fit, so never a strong match; and rarely meant for very senior people.
        return 0.6 if years <= 8 else 0.3, STRONG - 1, "The advert doesn’t state the experience it wants"
    if level:
        asks = f"No years stated; {level} roles usually ask for {f'{low}+' if low else 'none'}"
    else:
        asks = f"Asks for {low}–{high} years" if high and high != low else f"Asks for {low}+ years"
    asks += f", you have {years:g}"

    short = low - years
    over = years - (high if high is not None else low + OPEN_RANGE)
    if short > 0:
        cap = _cap(short, SHORT_CAPS) if short <= reach(years) else None
        return max(0.0, 1 - short / 3), cap, asks
    if over > 0:
        return max(0.0, 1 - over / 6), _cap(over, OVER_CAPS), asks
    return 1.0, 100, asks


def score_job(
    *,
    title: str,
    wanted_skills: Iterable[str],
    domain: str,
    secondary_domains: list[str],
    experience_min: int | None,
    experience_max: int | None,
    posted_on: date | None,
    domains: set[str],
    skills: set[str],
    years: float,
    today: date,
) -> Match | None:
    """None when the job is out of reach, or outside the chosen domains."""
    if domain in domains:
        domain_fit = 1.0
    elif domains & set(secondary_domains):
        domain_fit = SECONDARY_DOMAIN
    else:
        return None
    years_fit, cap, asks = experience_fit(title, experience_min, experience_max, years)
    if cap is None:
        return None
    covered, has, similar, missing = skills_fit(wanted_skills, skills)
    if not skills:
        covered, missing = 0.5, []
    age = (today - posted_on).days if posted_on else STALE_DAYS / 2
    fresh = min(1.0, max(0.0, 1 - age / STALE_DAYS))

    total = DOMAIN * domain_fit + SKILLS * covered + EXPERIENCE * years_fit + FRESHNESS * fresh
    score = round(min(total, cap))
    band = "strong" if score >= STRONG else "good" if score >= GOOD else "partial"
    return Match(score, band, has, similar, missing, asks)


def rank(
    rows: Iterable, *, domains: set[str], skills: set[str], years: float, today: date
) -> tuple[list, int]:
    """([(match, row)] best first, number of jobs left out for their experience).

    `rows` are jobs in the chosen domains.
    """
    ranked, left_out = [], 0
    for row in rows:
        match = score_job(
            title=row.title,
            wanted_skills=job_skills(row.description) if row.skills is None else row.skills,
            domain=row.domain,
            secondary_domains=row.secondary_domains,
            experience_min=row.experience_min,
            experience_max=row.experience_max,
            posted_on=row.posted_on,
            domains=domains,
            skills=skills,
            years=years,
            today=today,
        )
        if match:
            ranked.append((match, row))
        else:
            left_out += 1
    ranked.sort(key=lambda pair: (-pair[0].score, -(pair[1].posted_on or date.min).toordinal(), pair[1].id))
    return ranked, left_out


def merge_repeats(ranked: list) -> list[tuple[Match, list]]:
    """Adverts with the same employer and title become one entry, best first."""
    groups: dict[tuple[str, str], tuple[Match, list]] = {}
    for match, row in ranked:
        key = (row.company_id, re.sub(r"[\W\d_]+", "", row.title).lower())
        groups.setdefault(key, (match, []))[1].append(row)
    return list(groups.values())
