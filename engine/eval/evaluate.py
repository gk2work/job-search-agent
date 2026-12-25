"""Measure the classifier against hand-labelled jobs.

    uv run python eval/evaluate.py test

labels.csv columns: url, company_id, title, split, label, also_ok, labelled_by
  label     the main domain, or not_vlsi
  also_ok   other domains a specialist could fairly choose, separated by spaces

Descriptions come from snapshot-<split>.jsonl, which is not committed.
"""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from vlsi_jobs.classify import classify

HERE = Path(__file__).parent
TARGET = 0.90


def main(split: str) -> int:
    texts = {j["url"]: j["description"] for j in map(json.loads, (HERE / f"snapshot-{split}.jsonl").open())}
    rows = [
        r for r in csv.DictReader((HERE / "labels.csv").open()) if r["split"] == split and r["url"] in texts
    ]
    if not rows:
        print("no labelled jobs with a stored description")
        return 1

    exact = fair = unclear = 0
    per_label = defaultdict(lambda: [0, 0])
    print("Disagreements (label -> engine):")
    for row in rows:
        result = classify(row["title"], texts[row["url"]])
        answer = result.domain or result.status
        exact += answer == row["label"]
        unclear += answer == "unclear"
        ok = answer == row["label"] or answer in row["also_ok"].split()
        fair += ok
        per_label[row["label"]][0] += ok
        per_label[row["label"]][1] += 1
        if not ok:
            print(f"  {row['label']} -> {answer}: {row['title']} ({row['company_id']}) {result.reasons}")

    n = len(rows)
    print(f"\n{'label':24} correct")
    for label, (right, total) in sorted(per_label.items(), key=lambda kv: -kv[1][1]):
        print(f"{label:24} {right}/{total}")
    print(f"\nCorrect: {fair}/{n} = {fair / n:.1%}   (main label only: {exact / n:.1%}, unclear: {unclear})")
    chip = [v for k, v in per_label.items() if k != "not_vlsi"]
    print(f"VLSI jobs only: {sum(v[0] for v in chip)}/{sum(v[1] for v in chip)}")
    return 0 if fair / n >= TARGET else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "test"))
