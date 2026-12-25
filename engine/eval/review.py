"""Blind check of the ranking by people who know the work.

    uv run python eval/review.py make --cv my-cv.pdf --name asha      # or: --made-up t-dft-1
    (fill in the mark column of eval/reviews/asha.csv: 2 = I'd apply, 1 = maybe, 0 = no)
    uv run python eval/review.py score eval/reviews

The sheet mixes the ranking's top 10 with the 10 newest jobs in the same domains and experience
range, shuffled, so the person marking cannot tell which list a job came from. The key says which
is which: don't open it before marking.
"""

import argparse
import csv
import json
import random
from datetime import date
from pathlib import Path

from evaluate_cvs import TODAY, load

from vlsi_jobs.cv.profile import build_profile
from vlsi_jobs.cv.read import read_cv
from vlsi_jobs.match import merge_repeats, rank
from vlsi_jobs.store import Store

FOLDER = Path(__file__).parent / "reviews"
TOP = 10


def make(name: str, text: str, today: date, folder: Path) -> None:
    profile = build_profile(text, today)
    if profile.status != "classified" or profile.years is None:
        raise SystemExit(f"{name}: the domain or years could not be read from this CV")
    domains, skills = {d.id for d in profile.domains}, {s.name for s in profile.skills}
    store = Store()
    rows = [
        r
        for r in store.search(country="IN", limit=None)
        if r.domain in domains or domains & set(r.secondary_domains)
    ]
    ranked, _ = rank(rows, domains=domains, skills=skills, years=profile.years, today=today)
    ours = [adverts[0] for _, adverts in merge_repeats(ranked)[:TOP]]
    # What the site showed before jobs were ranked.
    plain = store.search(domains=sorted(domains), country="IN", years=profile.years, limit=None)
    newest = [adverts[0] for _, adverts in merge_repeats([(None, r) for r in plain])[:TOP]]

    pool = list({r.id: r for r in ours + newest}.values())
    random.Random(name).shuffle(pool)
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / f"{name}.csv", "x", newline="") as f:  # never overwrite someone's marks
        sheet = csv.writer(f)
        sheet.writerow(["job", "mark", "title", "company", "location", "url"])
        sheet.writerows([r.id, "", r.title, r.company_id, r.location, r.url] for r in pool)
    key = {
        "domains": sorted(domains),
        "years": profile.years,
        "skills": sorted(skills),
        "bands": {adverts[0].id: match.band for match, adverts in merge_repeats(ranked)[:TOP]},
        "ranking": [r.id for r in ours],
        "newest": [r.id for r in newest],
    }
    (folder / f"{name}.key.json").write_text(json.dumps(key, indent=1) + "\n")
    print(f"{name}: {len(pool)} jobs to mark in {folder / f'{name}.csv'}")


def score(folder: Path) -> None:
    totals: dict[str, list[int]] = {"ranking": [], "newest": []}
    bands: dict[str, list[int]] = {}
    for key_file in sorted(folder.glob("*.key.json")):
        name = key_file.name.removesuffix(".key.json")
        key = json.loads(key_file.read_text())
        with open(folder / f"{name}.csv", newline="") as f:
            marks = {int(row["job"]): row["mark"].strip() for row in csv.DictReader(f)}
        if bad := [job for job, mark in marks.items() if mark not in {"0", "1", "2"}]:
            print(f"{name:14} skipped: {len(bad)} jobs have no mark")
            continue
        line = f"{name:14}"
        for source, total in totals.items():
            got = [int(marks[job]) for job in key[source]]
            total += got
            line += f"  {source}: {got.count(2):2} apply, {got.count(1):2} maybe, {got.count(0):2} no"
        print(line)
        for job, band in key.get("bands", {}).items():
            bands.setdefault(band, []).append(int(marks[int(job)]))
    named = {f"{band} matches": got for band, got in sorted(bands.items())}
    for source, got in (totals | named).items():
        if got:
            print(
                f"{source:15} of {len(got)} jobs: {got.count(2) / len(got):.0%} apply, "
                f"{sum(m > 0 for m in got) / len(got):.0%} apply or maybe"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    maker = commands.add_parser("make")
    maker.add_argument("--cv", type=Path)
    maker.add_argument("--name")
    maker.add_argument("--made-up", nargs="+", default=[], help="CVs in eval/cvs.txt")
    maker.add_argument("--folder", type=Path, default=FOLDER)
    scorer = commands.add_parser("score")
    scorer.add_argument("folder", type=Path, nargs="?", default=FOLDER)
    args = parser.parse_args()

    if args.command == "score":
        score(args.folder)
    else:
        if args.cv:
            make(args.name or args.cv.stem, read_cv(args.cv.read_bytes()), date.today(), args.folder)
        made_up = {c["name"]: c["text"] for c in load("dev") + load("test")}
        for name in args.made_up:
            make(name, made_up[name], TODAY, args.folder)
