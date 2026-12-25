"""Measure the CV reader on made-up CVs, each saved as a real PDF or Word file first.

uv run python eval/evaluate_cvs.py dev
uv run python eval/evaluate_cvs.py test
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "tests"))
from cv_files import docx, pdf, two_column_pdf

from vlsi_jobs.cv.profile import build_profile
from vlsi_jobs.cv.read import read_cv

TODAY = date(2026, 12, 25)
TARGET = 0.90
FORMATS = [pdf, docx, two_column_pdf]


def load(split: str) -> list[dict]:
    cases = []
    for block in (Path(__file__).parent / "cvs.txt").read_text().split("\n=== ")[1:]:
        head, text = block.split("\n", 1)
        name, part, label, also, years = (x.strip() for x in head.split("|"))
        if part == split:
            cases.append(
                {
                    "name": name,
                    "ok": {label, *also.split()},
                    "label": label,
                    "years": float(years),
                    "text": text,
                }
            )
    return cases


def main(split: str) -> int:
    cases = [(case, make) for case in load(split) for make in FORMATS]
    right = exact = right_years = 0
    for case, make in cases:
        profile = build_profile(read_cv(make(case["text"])), TODAY)
        answer = profile.domains[0].id if profile.status == "classified" else profile.status
        ok = answer in case["ok"]
        years_ok = profile.years is not None and abs(profile.years - case["years"]) <= 0.5
        right, exact, right_years = right + ok, exact + (answer == case["label"]), right_years + years_ok
        if not (ok and years_ok):
            fits = ", ".join(f"{d.id} {d.weight}%" for d in profile.domains)
            print(
                f"{case['name']} ({make.__name__}): wanted {case['label']} {case['years']}y, "
                f"got {answer} {profile.years}y [{fits}]"
            )
    n = len(cases)
    print(f"\n{n // len(FORMATS)} CVs, each in {len(FORMATS)} file layouts")
    print(f"Main domain right: {right}/{n} = {right / n:.1%} (main label only: {exact}/{n})")
    print(f"Years within half a year: {right_years}/{n}")
    return 0 if right / n >= TARGET else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "test"))
