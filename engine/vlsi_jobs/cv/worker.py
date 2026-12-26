"""Reads one CV in a process of its own, so a file that hangs or crashes the reader cannot stop the site.

The file comes in on stdin and JSON goes out on stdout: a draft profile, or with "text" the plain text.
"""

import json
import sys

from .profile import build_profile
from .read import UnreadableCV, read_cv


def main() -> None:
    data = sys.stdin.buffer.read()
    try:
        text = read_cv(data)
        found = {"text": text} if sys.argv[1] == "text" else build_profile(text).as_dict()
    except UnreadableCV as exc:
        found = {"error": str(exc)}
    json.dump(found, sys.stdout)


if __name__ == "__main__":
    main()
