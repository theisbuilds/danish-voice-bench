"""Where the bench keeps its files."""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"          # caller lines, facts, hand verdicts (in git)
RUNS = ROOT / "runs"          # the published run files of 18 Nov 2026 (in git, never overwritten)
CALLERS = ROOT / "callers"    # caller audio, made by `voicebench make-callers` (not in git)
OUT = ROOT / "out"            # new runs and reply audio (not in git)
