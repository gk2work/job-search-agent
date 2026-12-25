"""Works out years of experience from the dates in a CV."""

from __future__ import annotations

import re
from datetime import date

_MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1
    )
}
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_DATE = rf"(?:({_MONTH})[.,]?[\s\-/]*['’]?\s*(\d{{4}}|\d{{2}})|(\d{{1,2}})\s*[/.\-]\s*(\d{{4}})|((?:19|20)\d{{2}}))"
_NOW = r"(present|current(?:ly)?|now|date|today|ongoing|continuing)"
_RANGE = re.compile(
    rf"(?<![\w/]){_DATE}\s*(?:[-–—−]+|to|until|till|through)\s*(?:(?:till|to|until)\s+)?(?:{_DATE}|{_NOW})(?!\w)",
    re.IGNORECASE,
)
_SINCE = re.compile(rf"\bsince\s+{_DATE}", re.IGNORECASE)
_STATED = re.compile(
    r"(?<![\w.])(\d{1,2}(?:\.\d{1,2})?)\s*\+?\s*(?:years?|yrs?)\b(?:\s*(?:and|,|&)?\s*(\d{1,2})\s*(?:months?|mos?)\b)?",
    re.IGNORECASE,
)

Months = tuple[int, int]  # first month and the month after the last, counted from year 0


def _month(groups: tuple[str | None, ...], *, end: bool) -> int | None:
    name, named_year, number, numbered_year, year_only = groups
    if name:
        year = int(named_year)
        year += 0 if year > 99 else (2000 if year < 70 else 1900)
        return year * 12 + _MONTHS[name[:3].lower()] - 1 + end
    if number:
        if not 1 <= int(number) <= 12:
            return None
        return int(numbered_year) * 12 + int(number) - 1 + end
    return int(year_only) * 12


def ranges(line: str, today: date) -> list[Months]:
    now = today.year * 12 + today.month - 1
    found = []
    for match in _RANGE.finditer(line):
        groups = match.groups()
        start = _month(groups[:5], end=False)
        stop = now if groups[10] else _month(groups[5:10], end=True)
        found.append((start, stop))
    if not found:
        found = [(_month(m.groups(), end=False), now) for m in _SINCE.finditer(line)]
    return [(a, min(b, now)) for a, b in found if a is not None and b is not None and a < min(b, now)]


def ranges_by_line(lines: list[str], today: date) -> list[list[Months]]:
    """Ranges on each line, including ones that a narrow column wrapped onto the next line."""
    found = [ranges(line, today) for line in lines]
    for i in range(len(lines) - 1):
        if found[i] or not lines[i] or not lines[i + 1]:
            continue
        joined = ranges(f"{lines[i]} {lines[i + 1]}", today)
        # Changed by joining: "Jul" / "2018 - Jun 2021" left its month on the line above.
        if joined != found[i + 1]:
            found[i], found[i + 1] = joined, []
            lines = [*lines[: i + 1], "", *lines[i + 2 :]]  # its dates are now accounted for
    return found


def total_years(periods: list[Months]) -> float:
    """Overlapping jobs are counted once."""
    months, reached = 0, 0
    for start, stop in sorted(periods):
        months += max(0, stop - max(start, reached))
        reached = max(reached, stop)
    return round(months / 12, 1)


def stated_years(line: str) -> float | None:
    match = _STATED.search(line)
    if not match:
        return None
    years = float(match[1]) + int(match[2] or 0) / 12
    return round(years, 1) if years <= 45 else None
