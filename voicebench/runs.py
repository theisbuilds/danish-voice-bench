"""Load the test data and the logged runs."""
from __future__ import annotations

import json
import pathlib

from . import paths

REQUIRED = ("n", "group", "line", "key", "heard", "said", "first_sound_ms")


class RunFileError(ValueError):
    pass


def _load(path: pathlib.Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_lines(data: pathlib.Path = paths.DATA) -> list[dict]:
    """The 20 caller lines with group (A to D), voice and answer key."""
    return _load(data / "lines.json")


def load_instructions(data: pathlib.Path = paths.DATA) -> str:
    """The agent's instructions and facts: facts-da.md without its heading."""
    return (data / "facts-da.md").read_text(encoding="utf-8").split("\n", 2)[2].strip()


def load_clip_tails(data: pathlib.Path = paths.DATA) -> dict[str, int]:
    """Milliseconds of silence at the end of each caller clip, by line number."""
    return _load(data / "clip_tails.json")


def load_verdicts(data: pathlib.Path = paths.DATA) -> dict:
    """The hand verdicts per setup: which lines were wrong and why."""
    return _load(data / "verdicts.json")


def load_number_keys(data: pathlib.Path = paths.DATA) -> dict[str, list[str]]:
    """Numbers a right answer must hold, for the lines where the key is a number."""
    return _load(data / "number_keys.json")


def load_run(path: pathlib.Path, expect_lines: int | None = 20) -> dict[int, dict]:
    """One run file as {line number: record}.

    A full run has one record per caller line. Trial files and reruns hold
    fewer; pass `expect_lines=None` for those.
    """
    raw = _load(path)
    run: dict[int, dict] = {}
    for key, rec in raw.items():
        if "error" in rec and "said" not in rec:
            raise RunFileError(f"{path.name}: line {key} failed: {rec['error']}")
        missing = [f for f in REQUIRED if f not in rec]
        if missing:
            raise RunFileError(f"{path.name}: line {key} lacks {', '.join(missing)}")
        if int(key) != rec["n"]:
            raise RunFileError(f"{path.name}: key {key} holds line {rec['n']}")
        run[rec["n"]] = rec
    if expect_lines is not None and sorted(run) != list(range(1, expect_lines + 1)):
        raise RunFileError(f"{path.name}: expected lines 1 to {expect_lines}, got {sorted(run)}")
    return run
