"""Splits CV text into sections, because work counts for more than a list of skills."""

from __future__ import annotations

import re
from dataclasses import dataclass

HEADER, SUMMARY, WORK, INTERNSHIP, PROJECTS, SKILLS, EDUCATION, TRAINING, OTHER = (
    "header",
    "summary",
    "work",
    "internship",
    "projects",
    "skills",
    "education",
    "training",
    "other",
)

# Checked in order against a whole line, so the specific headings come first.
_HEADINGS = [
    (INTERNSHIP, r"(\w+ )?internships?( experience| details)?"),
    (PROJECTS, r"((\w+|m tech|b tech|b e) ){0,2}projects?( work| details| undertaken| experience| summary)?"),
    (
        TRAINING,
        r"((\w+) )?(trainings?|certifications?|certificates|courses|coursework)( (and|&) \w+| attended| details)?",
    ),
    (
        SUMMARY,
        r"((career|professional|executive|experience|profile|personal|technical) )?(summary|objective|profile|synopsis|overview)|about( me)?|objectives?",
    ),
    (
        WORK,
        r"((\w+) )?(experience|employment|work|career)( (history|details|record|background|profile|experience|summary))?|(professional|employment|work|career) (background|history|record)|current role|roles?( and| &) responsibilities|responsibilities",
    ),
    (
        SKILLS,
        r"((\w+) ){0,2}(skills?|tools|expertise|competenc(y|ies)|proficienc(y|ies)|strengths|skill ?set)( (and|&) \w+| used| known| set| summary)?|(eda|scripting|programming)( languages?| tools?)?|languages|tools and \w+",
    ),
    (
        EDUCATION,
        r"(\w+ )?(education|academics?|qualifications?|degree)( (qualifications?|details|background|profile|history|credentials|and \w+))?|scholastics?",
    ),
    (
        OTHER,
        r"(\w+ )?(achievements?|awards?|publications?|patents?|hobbies|interests|activities|declaration|references|personal (details|information)|honou?rs)( (and|&) \w+)?",
    ),
]
_COMPILED = [(kind, re.compile(pattern, re.IGNORECASE)) for kind, pattern in _HEADINGS]
_INLINE = re.compile(r"^([A-Za-z&/ .]{3,40}?)\s*(?::|\s[-–—]\s|:-)\s*(\S.*)$")


# "Dec 2023" / "– Present": the dash here is not a bullet.
_REST_OF_DATES = re.compile(
    r"\s*[-–—]\s*(present|current|now|till|to date|date|[a-z]{3,9}\.?\s*\d{4}|\d)", re.IGNORECASE
)


@dataclass
class Line:
    section: str
    text: str


def _heading(text: str) -> str | None:
    words = re.sub(r"[^A-Za-z& ]+", " ", text)
    words = re.sub(r"\s+", " ", words).strip()
    if not words or len(words.split()) > 6:
        return None
    return next((kind for kind, pattern in _COMPILED if pattern.fullmatch(words)), None)


def _continues(previous: str, raw: str) -> bool:
    """True when a line is the rest of the one above, wrapped at the edge of the column."""
    return raw[:1].islower() and len(previous) < 400 and not previous.endswith((".", ":", ";"))


def split(text: str) -> list[Line]:
    current, lines = HEADER, []
    for raw in text.splitlines():
        # A dash is kept at the end of a line: "Jul 2023 -" continues on the next one.
        plain = raw.lstrip(" \t•*–-—▪●>➢§|:").rstrip(" \t|:")
        if not plain:
            continue
        # Nor is a heading the tail of a sentence, or a word wrapped from the line above.
        kind = None if raw.rstrip().endswith((".", ",")) or plain[0].islower() else _heading(plain)
        if kind:
            current = kind
            continue
        inline = _INLINE.match(plain)
        if inline and (kind := _heading(inline[1])):
            current = kind
            plain = inline[2]
        if lines and lines[-1].text[-1:].isdigit() and _REST_OF_DATES.match(raw):
            lines[-1].text += " " + raw.strip()
        elif lines and lines[-1].section == current and _continues(lines[-1].text, raw):
            lines[-1].text += " " + plain
        else:
            lines.append(Line(current, plain))
    return lines
