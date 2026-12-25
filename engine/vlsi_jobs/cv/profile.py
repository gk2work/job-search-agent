"""Drafts a job-search profile from CV text. The person confirms or corrects every part of it.

Everything is found by rules from the VLSI knowledge base, and each finding keeps the CV line
that supports it. CV text is only ever searched for known terms; it is never executed or sent on.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date
from functools import lru_cache
from typing import Any

from ..classify import CLASSIFIED, NOT_VLSI, UNCLEAR, title_domains
from ..places import find_cities
from ..taxonomy import Taxonomy, Term, load_skills, load_taxonomy
from . import dates
from .sections import (
    EDUCATION,
    HEADER,
    INTERNSHIP,
    OTHER,
    PROJECTS,
    SKILLS,
    SUMMARY,
    TRAINING,
    WORK,
    Line,
    split,
)

# Work beats projects, and projects beat a list of skills: freshers often list every tool.
SECTION_WEIGHT = {
    WORK: 3.0,
    INTERNSHIP: 2.0,
    PROJECTS: 2.0,
    HEADER: 1.5,
    SUMMARY: 1.5,
    TRAINING: 1.0,
    SKILLS: 0.5,
    EDUCATION: 0.25,
    OTHER: 0.25,
}
PAST_JOB_WEIGHT = 2.0  # work before the most recent job
TITLE_POINTS = 12.0  # the current title or the headline
PAST_TITLE_POINTS = 5.0
SIGNATURE_POINTS, EVIDENCE_POINTS = 2.0, 1.0

MIN_POINTS = 7.0  # below this the CV is not about chip work
MIN_LEAD = 1.15  # the best domain must beat the second by this factor
MIN_SHARE = 0.35  # other domains are suggested from this share of the best score
MAX_DOMAINS = 3
QUOTES = 3

_ROLE = re.compile(
    r"\b(engineer|engineering|lead|manager|architect|designer|developer|intern|trainee|analyst|"
    r"director|scientist|consultant|specialist|technologist|head|fresher)\b",
    re.IGNORECASE,
)
_INTERN = re.compile(r"\b(intern|internship|trainee|apprentice)\b", re.IGNORECASE)
_DEGREES = [
    ("PhD", r"ph\.?\s?d|doctorate"),
    ("Master's", r"m\.?\s?tech|m\.\s?e\b|m\.?\s?sc?\b|\bme\b|mtech|master'?s?|\bms\b"),
    ("Bachelor's", r"b\.?\s?tech|b\.\s?e\b|\bbe\b|b\.?\s?sc\b|bachelor'?s?"),
    ("Diploma", r"diploma"),
]


@dataclass
class Evidence:
    quote: str
    section: str
    terms: list[str]


@dataclass
class DomainFit:
    id: str
    name: str
    weight: int  # per cent
    evidence: list[Evidence]


@dataclass
class Skill:
    name: str
    section: str  # the strongest place it was found


@dataclass
class Profile:
    status: str  # classified, unclear or not_vlsi
    domains: list[DomainFit] = field(default_factory=list)
    years: float | None = None
    years_basis: list[str] = field(default_factory=list)
    skills: list[Skill] = field(default_factory=list)
    degree: str | None = None
    cities: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _shorten(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    return text if len(text) <= 180 else text[:177].rsplit(" ", 1)[0] + "…"


@lru_cache
def _domain_terms() -> dict[str, list[tuple[Term, float]]]:
    return {
        d.id: [(t, SIGNATURE_POINTS) for t in d.signature] + [(t, EVIDENCE_POINTS) for t in d.evidence]
        for d in load_taxonomy().domains.values()
    }


def _is_title(line: Line) -> bool:
    if line.section not in (HEADER, SUMMARY, WORK, INTERNSHIP) or not _ROLE.search(line.text):
        return False
    # Titles sit on short lines, or share one with the employer and dates.
    return len(line.text.split()) <= 9 or bool(dates.ranges(line.text, date.today()))


def _title_part(text: str) -> str:
    """The piece of "Senior Engineer, Acme Semi, Jul 2024 - Present" that names the role."""
    pieces = re.split(r"\s*[,|;:@•]\s*|\s+[-–—]\s+|\s+at\s+|\s{3,}|\t", text)
    roles = [p for p in pieces if _ROLE.search(p)]
    return " / ".join(roles) if roles else text


def _jobs(lines: list[Line], today: date) -> tuple[list[dates.Months], list[str], dict[int, bool]]:
    """Employment periods, the lines that state them, and which lines belong to the latest job."""
    periods, basis, starts = [], [], []
    # Lines outside the work section are blanked so that a course's dates are never counted.
    by_line = dates.ranges_by_line([line.text if line.section == WORK else "" for line in lines], today)
    for i, line in enumerate(lines):
        found = by_line[i]
        if not found:
            continue
        starts.append((max(stop for _, stop in found), i))
        nearby = [line.text] + [
            lines[j].text
            for j in (i - 2, i - 1, i + 1)
            if 0 <= j < len(lines)
            and lines[j].section == WORK
            and len(lines[j].text.split()) <= 6
            and not by_line[j]
        ]
        if any(_INTERN.search(text) for text in nearby):
            continue
        periods += found
        basis.append(_shorten(line.text))
    latest: dict[int, bool] = {}
    if starts:
        order = sorted(i for _, i in starts)
        newest = max(starts, key=lambda s: (s[0], -s[1]))[1]
        after = next((i for i in order if i > newest), len(lines))
        # The employer or title can sit on the lines just above the dates.
        first = newest if newest == order[0] else newest - 1
        for i, line in enumerate(lines):
            if line.section == WORK:
                latest[i] = (first <= i < after) or (newest == order[0] and i < after)
    return periods, basis, latest


def _score(
    lines: list[Line], latest: dict[int, bool], taxonomy: Taxonomy
) -> tuple[dict[str, float], dict[str, list[Evidence]]]:
    scores: dict[str, float] = {}
    evidence: dict[str, list[tuple[float, Evidence]]] = {}

    def weight(i: int, line: Line) -> float:
        if line.section == WORK and not latest.get(i, True):
            return PAST_JOB_WEIGHT
        return SECTION_WEIGHT[line.section]

    title_points: dict[str, tuple[float, int, str]] = {}
    for i, line in enumerate(lines):
        if not _is_title(line):
            continue
        current = line.section in (HEADER, SUMMARY) or latest.get(i, True)
        points = TITLE_POINTS if current else PAST_TITLE_POINTS
        if line.section == INTERNSHIP:
            points = PAST_TITLE_POINTS
        for domain_id, phrase in title_domains(_title_part(line.text), taxonomy).items():
            if points > title_points.get(domain_id, (0, 0, ""))[0]:
                title_points[domain_id] = (points, i, phrase)

    for domain_id, terms in _domain_terms().items():
        total, by_line = 0.0, {}
        for term, points in terms:
            hits = [(weight(i, line), -i) for i, line in enumerate(lines) if term.pattern.search(line.text)]
            if not hits:
                continue
            best, at = max(hits)
            total += points * best
            value, labels = by_line.get(-at, (0.0, []))
            by_line[-at] = (value + points * best, [*labels, term.label])
        if domain_id in title_points:
            points, i, phrase = title_points[domain_id]
            total += points
            value, labels = by_line.get(i, (0.0, []))
            by_line[i] = (value + points, [phrase, *labels])
        if total:
            scores[domain_id] = total
            evidence[domain_id] = [
                (value, Evidence(_shorten(lines[i].text), lines[i].section, labels[:6]))
                for i, (value, labels) in by_line.items()
            ]
    best_lines = {
        d: [e for _, e in sorted(items, key=lambda x: -x[0])[:QUOTES]] for d, items in evidence.items()
    }
    return scores, best_lines


def _years(
    lines: list[Line], periods: list[dates.Months], basis: list[str]
) -> tuple[float | None, list[str], list[str]]:
    stated = next(
        (
            (years, _shorten(line.text))
            for line in lines
            if line.section in (HEADER, SUMMARY, WORK)
            and re.search(r"experience|expertise|years? (in|as|of)\b|yrs", line.text, re.IGNORECASE)
            and (years := dates.stated_years(line.text)) is not None
        ),
        None,
    )
    if periods:
        years = dates.total_years(periods)
        notes = []
        if stated and abs(stated[0] - years) > 1:
            notes.append(
                f"Your CV says {stated[0]:g} years, but the job dates add up to {years:g}. Please check the figure."
            )
        return years, basis, notes
    if stated:
        return stated[0], [stated[1]], []
    if any(line.section == WORK and not _INTERN.search(line.text) for line in lines):
        return None, [], ["We could not work out your experience from the dates. Please enter it."]
    return 0.0, [], []


def _skills(lines: list[Line]) -> list[Skill]:
    found = []
    for skill in load_skills():
        sections = [line.section for line in lines if any(t.pattern.search(line.text) for t in skill.terms)]
        if sections:
            found.append(Skill(skill.name, max(sections, key=SECTION_WEIGHT.__getitem__)))
    return found


def build_profile(text: str, today: date | None = None) -> Profile:
    today = today or date.today()
    taxonomy = load_taxonomy()
    lines = split(text)
    periods, basis, latest = _jobs(lines, today)
    scores, evidence = _score(lines, latest, taxonomy)
    years, years_basis, notes = _years(lines, periods, basis)

    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    best = ranked[0][1] if ranked else 0.0
    status = CLASSIFIED
    if best < MIN_POINTS:
        status = NOT_VLSI
    elif len(ranked) > 1 and best < MIN_LEAD * ranked[1][1]:
        status = UNCLEAR
    kept = [] if status == NOT_VLSI else [(d, s) for d, s in ranked if s >= MIN_SHARE * best][:MAX_DOMAINS]
    total = sum(s for _, s in kept)

    degree_text = "\n".join(line.text for line in lines if line.section == EDUCATION) or text
    return Profile(
        status=status,
        domains=[
            DomainFit(d, taxonomy.domains[d].name, round(100 * s / total), evidence[d]) for d, s in kept
        ],
        years=years,
        years_basis=years_basis,
        skills=_skills(lines),
        degree=next(
            (n for n, p in _DEGREES if re.search(rf"(?<!\w)(?:{p})", degree_text, re.IGNORECASE)), None
        ),
        cities=find_cities("\n".join(line.text for line in lines if line.section in (HEADER, SUMMARY, WORK)))[
            :1
        ],
        notes=notes,
    )
