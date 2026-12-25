"""Helps someone prepare an application: what the advert asks, and which lines of their CV answer it.

Everything shown is a line from the advert or from the person's own CV. Nothing is invented, and
nothing is submitted: the person applies on the employer's own page.
"""

from __future__ import annotations

import re
from typing import Any

from .cv.profile import SECTION_WEIGHT, is_title
from .cv.sections import INTERNSHIP, PROJECTS, WORK, split
from .match import experience_fit, job_skills, tool_kinds
from .search import Search
from .taxonomy import load_skills, load_taxonomy
from .text import tidy

MAX_LINES = 6
MIN_WORDS = 5
MAX_QUOTE = 240
SKILL_POINTS, TERM_POINTS = 2.0, 1.0
DOMAIN_POINTS = 0.5  # the line is about this kind of work, but the advert, often short, doesn't say so

_SENTENCE = re.compile(r"(?<=[.;!?])\s+(?=[A-Z0-9])")


def _shorten(text: str) -> str:
    return text if len(text) <= MAX_QUOTE else text[: MAX_QUOTE - 1].rsplit(" ", 1)[0] + "…"


def _patterns() -> dict[str, list[re.Pattern[str]]]:
    return {s.name: [t.pattern for t in s.terms] for s in load_skills()}


def _advert_lines(description: str) -> list[str]:
    lines = [part.strip(" •*·-–\t") for line in description.splitlines() for part in _SENTENCE.split(line)]
    return [line for line in lines if line]


def what_they_ask(job: Any, search: Search) -> dict:
    """The skills the advert names, sorted by whether the person has them, each with its line."""
    description = tidy(job.description)
    lines, patterns, kinds = _advert_lines(description), _patterns(), tool_kinds()
    have, wanted = set(search.skills), job_skills(description)

    def quote(skill: str) -> str:
        return _shorten(next((x for x in lines if any(p.search(x) for p in patterns[skill])), ""))

    asks: dict[str, list[dict]] = {"has": [], "similar": [], "missing": []}
    for skill in wanted:
        kind = kinds.get(skill)
        alike = sorted(t for t in have if kind and kinds.get(t) == kind)
        if skill in have:
            asks["has"].append({"skill": skill, "line": quote(skill)})
        elif not alike:
            asks["missing"].append({"skill": skill, "line": quote(skill)})
        elif not set(alike) & set(wanted):  # "VCS or Questa" is met by either one
            asks["similar"].append({"skill": skill, "line": quote(skill), "knows": alike[0]})
    _, _, experience = experience_fit(job.title, job.experience_min, job.experience_max, search.years)
    return {**asks, "experience": experience}


def lines_for_job(cv_text: str, job: Any) -> dict:
    """The person's own lines about work and projects that answer this advert, best first."""
    description = tidy(job.description)
    wanted, patterns = job_skills(description), _patterns()
    domain = load_taxonomy().domains.get(job.domain)
    terms = [t.pattern for t in (*domain.signature, *domain.evidence)] if domain else []
    weighted = [(p, TERM_POINTS if p.search(description) else DOMAIN_POINTS) for p in terms]

    found = []
    for i, line in enumerate(split(cv_text)):
        if line.section not in (WORK, INTERNSHIP, PROJECTS) or is_title(line):
            continue
        if not MIN_WORDS <= len(line.text.split()) or len(line.text) > 2 * MAX_QUOTE:
            continue
        skills = [s for s in wanted if any(p.search(line.text) for p in patterns[s])]
        points = SKILL_POINTS * len(skills) + sum(w for p, w in weighted if p.search(line.text))
        if points:
            found.append((-points * SECTION_WEIGHT[line.section], i, line, skills))
    found.sort(key=lambda f: f[:2])
    return {
        "lines": [
            {"text": line.text, "section": line.section, "skills": skills}
            for _, _, line, skills in found[:MAX_LINES]
        ],
        "named": [s for s in wanted if any(p.search(cv_text) for p in patterns[s])],
    }
