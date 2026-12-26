"""Where Vercel starts the server. The code is in ../engine, and vercel.json sends /api/... here."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
# CVs are read in a separate process, which has to find the same packages as this one.
os.environ["PYTHONPATH"] = os.pathsep.join(p for p in sys.path if p)

from vlsi_jobs.hosted import hosted_app  # noqa: E402

app = hosted_app()
