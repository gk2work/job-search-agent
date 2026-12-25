"""Print a sample for labelling, without the classifier's answer.

uv run python eval/show.py test 0 50
"""

import json
import re
import sys
from pathlib import Path

START = re.compile(
    r"(responsibilit|what you.ll do|you will|the role|job description|about the role|in this role)",
    re.IGNORECASE,
)


def excerpt(text: str, size: int) -> str:
    match = START.search(text)
    start = match.start() if match and match.start() < len(text) - 300 else 0
    return re.sub(r"\s+", " ", text[start : start + size])


split, first, last = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
size = int(sys.argv[4]) if len(sys.argv) > 4 else 420
for i, line in enumerate((Path(__file__).parent / f"snapshot-{split}.jsonl").open()):
    if first <= i < last:
        job = json.loads(line)
        print(f"#{i} [{job['company_id']}] {job['title']}\n   {excerpt(job['description'], size)}")
