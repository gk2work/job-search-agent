"""Draw jobs to label by hand. Prints them without the classifier's answer.

    uv run python eval/sample.py dev 100
    uv run python eval/sample.py test 200

A sample is mostly random, topped up so that every domain appears. Jobs already labelled are
never drawn again, so the test set stays separate from the one used for tuning.
"""

import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

import sqlalchemy as sa

from vlsi_jobs.store import Store, jobs

HERE = Path(__file__).parent
MAX_PER_COMPANY = 0.12
TOP_UP_SHARE = 0.3


def main(split: str, size: int) -> None:
    labels = HERE / "labels.csv"
    used = {r["url"] for r in csv.DictReader(labels.open())} if labels.exists() else set()
    for path in HERE.glob("snapshot-*.jsonl"):
        used |= {json.loads(line)["url"] for line in path.open()}

    with Store("sqlite:///jobs.db").engine.connect() as db:
        rows = [
            r._asdict()
            for r in db.execute(sa.select(jobs).where(jobs.c.closed_at.is_(None)).order_by(jobs.c.url))
        ]
    unique = {r["fingerprint"]: r for r in rows if r["url"] not in used and len(r["description"]) > 200}
    pool = list(unique.values())
    random.Random(f"{split}-{size}").shuffle(pool)

    per_company, chosen = Counter(), []

    def take(row: dict) -> bool:
        if row in chosen or per_company[row["company_id"]] >= max(3, int(size * MAX_PER_COMPANY)):
            return False
        per_company[row["company_id"]] += 1
        chosen.append(row)
        return True

    by_domain = defaultdict(list)
    for row in pool:
        by_domain[row["domain"] or row["status"]].append(row)
    groups = sorted(by_domain)
    top_up = int(size * TOP_UP_SHARE)
    while len(chosen) < top_up and any(by_domain[g] for g in groups):
        for group in groups:
            while by_domain[group] and len(chosen) < top_up:
                if take(by_domain[group].pop()):
                    break
    for row in pool:
        if len(chosen) >= size:
            break
        take(row)

    random.Random(split).shuffle(chosen)
    keep = ("url", "company_id", "title", "description")
    with (HERE / f"snapshot-{split}.jsonl").open("w") as out:
        for row in chosen:
            out.write(json.dumps({k: row[k] for k in keep}) + "\n")
    print(f"{len(chosen)} jobs written to snapshot-{split}.jsonl")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
