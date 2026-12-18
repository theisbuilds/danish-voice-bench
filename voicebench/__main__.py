"""Command line.

  python -m voicebench report                 score the logged runs (no key needed)
  python -m voicebench check                  run the two number checks on the logged runs (no key needed)
  python -m voicebench make-callers           make the caller audio (ElevenLabs key, ffmpeg)
  python -m voicebench run SETUP [--lines 1,2] [--run 1] [--backend]
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

from . import paths, runs
from .report import results_markdown, results_table, score_all
from .scoring import missing_numbers, unknown_numbers
from .setups import SETUPS


def cmd_report(args) -> int:
    results = score_all()
    if args.write:
        (paths.ROOT / "RESULTS.md").write_text(results_markdown(results), encoding="utf-8")
        print("wrote RESULTS.md")
    else:
        print(results_table(results))
    return 0


def cmd_check(args) -> int:
    facts = (paths.DATA / "facts-da.md").read_text(encoding="utf-8")
    keys = runs.load_number_keys()
    for name, setup in SETUPS.items():
        run = runs.load_run(paths.RUNS / setup.run_file)
        for n, rec in sorted(run.items()):
            missing = missing_numbers(rec["said"], keys.get(str(n), []))
            unknown = unknown_numbers(rec["said"], facts, rec["line"], rec["heard"])
            if missing:
                print(f"{name} line {n}: the reply lacks {', '.join(missing)}")
            if unknown:
                print(f"{name} line {n}: the reply holds {', '.join(sorted(unknown))}, "
                      "which is not in the facts or in what the caller said")
    return 0


def cmd_make_callers(args) -> int:
    from .callers import make_callers
    from .runner.common import Endpoints, load_dotenv
    load_dotenv(paths.ROOT / ".env")
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise SystemExit("Set ELEVENLABS_API_KEY in the environment or in .env (see .env.example).")
    make_callers(runs.load_lines(), key, Endpoints.from_env().elevenlabs)
    return 0


def cmd_run(args) -> int:
    from .runner import run_setup
    from .runner.common import Endpoints, Keys, load_dotenv
    load_dotenv(paths.ROOT / ".env")
    setup = SETUPS[args.setup]
    lines = runs.load_lines()
    if args.lines:
        want = {int(x) for x in args.lines.split(",")}
        lines = [line for line in lines if line["n"] in want]
    missing = [line["n"] for line in lines if not (paths.CALLERS / f"{line['n']:02d}.wav").exists()]
    if missing:
        raise SystemExit(f"No caller audio for lines {missing}. Run: python -m voicebench make-callers")
    keys = Keys.from_env(need_elevenlabs=setup.pipeline == "cascade")
    resfile = asyncio.run(run_setup(setup, lines, runs.load_instructions(), keys, Endpoints.from_env(),
                                    run=args.run, backend=args.backend))
    print("saved", resfile)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="voicebench", description="Danish voice agent test bench")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("report", help="score the logged runs against the pass mark")
    p.add_argument("--write", action="store_true", help="write RESULTS.md")
    p.set_defaults(fn=cmd_report)
    p = sub.add_parser("check", help="run the two number checks on the logged runs")
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("make-callers", help="make the caller audio with ElevenLabs")
    p.set_defaults(fn=cmd_make_callers)
    p = sub.add_parser("run", help="play the caller lines to one setup")
    p.add_argument("setup", choices=list(SETUPS))
    p.add_argument("--lines", default="", help="comma separated line numbers; default is all 20")
    p.add_argument("--run", default="1", help="run label; output goes to out/runs/<setup>-run<label>.json")
    p.add_argument("--backend", action="store_true",
                   help="live only: answer the model's hand-offs with a text model")
    p.set_defaults(fn=cmd_run)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
