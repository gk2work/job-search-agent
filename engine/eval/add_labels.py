"""Append labels to labels.csv. Reads "index label [also_ok ...]" lines from standard input.

uv run python eval/add_labels.py test "reader name" < my_labels.txt
"""

import csv
import json
import sys
from pathlib import Path

from vlsi_jobs.taxonomy import load_taxonomy

HERE = Path(__file__).parent
split, reader = sys.argv[1], sys.argv[2]
allowed = {*load_taxonomy().domains, "not_vlsi"}
sample = [json.loads(line) for line in (HERE / f"snapshot-{split}.jsonl").open()]
path = HERE / "labels.csv"
done = {r["url"] for r in csv.DictReader(path.open())} if path.exists() else set()

rows = []
for line in filter(str.strip, sys.stdin):
    index, label, *also = line.split()
    if unknown := {label, *also} - allowed:
        sys.exit(f"line {line.strip()!r}: unknown label {unknown}")
    job = sample[int(index)]
    if job["url"] in done:
        sys.exit(f"job {index} is already labelled")
    rows.append([job["url"], job["company_id"], job["title"], split, label, " ".join(also), reader])

new = not path.exists()
with path.open("a", newline="") as out:
    writer = csv.writer(out)
    if new:
        writer.writerow(["url", "company_id", "title", "split", "label", "also_ok", "labelled_by"])
    writer.writerows(rows)
print(f"added {len(rows)} labels")
