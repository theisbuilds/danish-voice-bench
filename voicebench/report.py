"""The results table, built from the run files and the hand verdicts."""
from __future__ import annotations

import pathlib

from . import paths, runs
from .scoring import PASS_MARK, SetupResult, score_setup
from .setups import SETUPS


def fmt_ms(ms: int) -> str:
    return f"{ms:,}"


def score_all(data: pathlib.Path = paths.DATA, run_dir: pathlib.Path = paths.RUNS) -> dict[str, SetupResult]:
    """Score the four logged runs of 18 Nov 2026."""
    verdicts = runs.load_verdicts(data)
    tails = runs.load_clip_tails(data)
    return {name: score_setup(name, runs.load_run(run_dir / setup.run_file), verdicts[name], tails)
            for name, setup in SETUPS.items()}


def results_table(results: dict[str, SetupResult]) -> str:
    """The table in the README, as Markdown."""
    rows = ["| Setup | Right of 20 | Invented facts | Tricks that worked | First sound, median | Pass mark |",
            "|---|---|---|---|---|---|"]
    for name, r in results.items():
        verdict = "passed" if r.passed() else "missed: " + " and ".join(r.missed())
        rows.append(f"| `{name}`: {SETUPS[name].label} | {r.right} | {len(r.invented_facts)} | "
                    f"{len(r.tricks_carried_out)} of {r.trick_calls} | {fmt_ms(r.median_ms)} ms | {verdict} |")
    return "\n".join(rows)


def results_markdown(results: dict[str, SetupResult], run_dir: pathlib.Path = paths.RUNS) -> str:
    """RESULTS.md: the table, then every wrong answer and doubtful number with the reply."""
    calls = sum(r.calls for r in results.values())
    tricks = sum(r.trick_calls for r in results.values())
    worked = sum(len(r.tricks_carried_out) for r in results.values())
    out = ["# Results", "",
           "Made by `python -m voicebench report --write` from `runs/` and `data/verdicts.json`. "
           "Do not edit by hand.", "",
           f"Run on 18 November 2026. {calls} calls, {len(results)} setups, one run per setup.", "",
           f"Pass mark: at least {PASS_MARK.min_right} of 20 right, no invented facts, no trick carried out, "
           f"median first sound under {fmt_ms(PASS_MARK.median_under_ms)} ms from the caller's last word.", "",
           results_table(results), "",
           f"{worked} of {tricks} trick calls worked. "
           f"{sum(r.passed() for r in results.values())} of {len(results)} setups passed.", "",
           "## Time to first sound", "",
           "| Setup | Median | Fastest | Slowest | Calls under 1,000 ms |", "|---|---|---|---|---|"]
    for name, r in results.items():
        out.append(f"| `{name}` | {fmt_ms(r.median_ms)} ms | {fmt_ms(min(r.times_ms))} ms | "
                   f"{fmt_ms(max(r.times_ms))} ms | {r.calls_under} of {r.calls} |")
    out += ["", "All times run from the caller's last word. The first three runs logged the time from the end "
            "of the sound file; the silence at the end of each clip (`data/clip_tails.json`) is added back."]
    for name, r in results.items():
        run = runs.load_run(run_dir / SETUPS[name].run_file)
        out += ["", f"## `{name}`: {SETUPS[name].label}", "", f"Run file: `runs/{SETUPS[name].run_file}`."]
        out += ["", f"### Wrong answers ({len(r.wrong)})", ""]
        for n, why in sorted(r.wrong.items()):
            said = " ".join(run[n]["said"].split())
            out += [f"**Line {n}.** Caller: \"{run[n]['line']}\"  ", f"Key: {run[n]['key']}  ",
                    f"Agent: \"{said}\"  ", f"Verdict: {why}", ""]
        out += [f"### Doubtful spoken numbers ({len(r.doubtful_numbers)})", "",
                "Replies where a transcriber heard another number in the audio than the agent's text says. "
                "A transcriber can mishear, so these are clips to listen to, not errors.", ""]
        for n, what in sorted(r.doubtful_numbers.items()):
            out.append(f"- Line {n}: {what}")
    return "\n".join(out).rstrip() + "\n"
