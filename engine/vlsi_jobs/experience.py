"""Reads the years of experience a job asks for."""

from __future__ import annotations

import re

_WORDS = {
    w: i
    for i, w in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
        ]
    )
}
_NUM = r"(\d{1,2}|" + "|".join(_WORDS) + r")"
_RANGE = re.compile(
    rf"(?<![\w.]){_NUM}(?:\s*\([^)]{{1,12}}\))?\s*(\+)?\s*(?:(?:-|–|—|to)\s*{_NUM}\s*\+?\s*)?"
    r"(?:or more\s+|plus\s+|-\s*(?=years?\s+(?:of\s+)?(?:\w+\s+)?experience))?(?:years?|yrs?)\b",
    re.IGNORECASE,
)
_YEARS_FIRST = re.compile(  # "Years of experience: 5-10"
    rf"\byears of (?:\w+ )?experience\s*[:\-–]\s*{_NUM}\s*(\+)?\s*(?:(?:-|–|—|to)\s*{_NUM})?",
    re.IGNORECASE,
)
# The same minimum pasted into every advert at some companies: "Bachelor's degree and 2+ years of
# Hardware Engineering or related work experience". The figure for the job itself is elsewhere.
_STANDARD_TEXT = re.compile(r"[^.;•]{0,140}?\bor related work experience", re.IGNORECASE)
_CONTEXT = re.compile(
    r"experience|\bexp\b|minimum|at least|bachelor|master|\bB\.?S|\bM\.?S|B\.?Tech|M\.?Tech|degree|industry",
    re.IGNORECASE,
)
_FRESHER = re.compile(
    r"\b(intern|internship|new (?:college )?grad(?:uate)?|fresher|graduate trainee|co-?op|early career)\b",
    re.IGNORECASE,
)
# "8+ years in CPU verification", but not "4+ weeks and 2 years of paid leave".
_SKILL_FOLLOWS = re.compile(
    r"\s+(?:in|of)\s+(?!paid|the\b|our\b|a\b|leave|growth|innovation|history|business)", re.IGNORECASE
)
MAX_PLAUSIBLE = 25


def _number(token: str) -> int:
    return int(token) if token.isdigit() else _WORDS[token.lower()]


def parse_experience(title: str, description: str) -> tuple[int | None, int | None]:
    """(minimum, maximum) years; None means the posting does not say.

    Postings often list several figures, such as "5+ years with a Bachelor's or 3+ with a
    Master's". The first one stated as a requirement is used, which is normally the Bachelor's.
    A company's standard minimum gives way to a higher figure written for the job.
    """
    standard = None
    # "ASIC DFT Engineer - 4 to 8 yrs": what the title says is what the employer wants.
    for match in _RANGE.finditer(title):
        low, high = _number(match.group(1)), _number(match.group(3)) if match.group(3) else None
        if low <= MAX_PLAUSIBLE and (high is None or low <= high <= 40):
            return low, high
    for line in description.splitlines():
        for match in sorted([*_YEARS_FIRST.finditer(line), *_RANGE.finditer(line)], key=lambda m: m.start()):
            window = line[max(0, match.start() - 80) : match.end() + 80]
            whole_line = match.group(0).strip() == line.strip(" .•-*·")
            if not (_CONTEXT.search(window) or _SKILL_FOLLOWS.match(line, match.end()) or whole_line):
                continue
            low = _number(match.group(1))
            high = _number(match.group(3)) if match.group(3) else None
            if low > MAX_PLAUSIBLE or (high is not None and not low <= high <= 40):
                continue
            if _STANDARD_TEXT.match(line, match.end()):
                standard = standard or (low, high)
                continue
            if standard and low < standard[0]:
                return standard[0], high if high and high > standard[0] else None
            return low, high
    if standard:
        return standard
    if _FRESHER.search(title):
        return 0, 1
    return None, None
