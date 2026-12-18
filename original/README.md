# The scripts as they ran on 18 November 2026

These four files are unchanged. They made every file in `runs/`. They are kept so a number can be traced to the code that produced it.

| Script | Made | Setup |
|---|---|---|
| `make_callers.py` | the 20 caller clips | |
| `run_test.py` | `live-run*.json`, `realtime-run*.json` | `live`, `realtime` |
| `run_eleven.py` | `eleven-run*.json` | `teddy` |
| `run_fast.py` | `fast-run*.json` | `fast` |

They expect the caller lines, the facts file and a `callers/` folder next to them, so they do not run from this folder as it is. Use `python -m voicebench` instead.

## What differs in `voicebench/`

The three runners became one, with the setups as configuration. I kept the behaviour where I could. These things are different on purpose:

1. **The clock.** `run_test.py` and `run_eleven.py` sent the whole sound file and started the clock at its end. `voicebench` cuts the silence after the last word for every setup, as `run_fast.py` did. So a new `live`, `realtime` or `teddy` run logs times from the last word, and the old run files are corrected when they are scored.
2. **`teddy` runs on the `run_fast.py` pipeline.** `run_eleven.py` and `run_fast.py` were the same idea written twice. The second one tracks every reply the model starts, so a dropped reply is counted and never spoken. `teddy` now uses that, with its own settings: the full model, Eleven v4 Turbo, a 500 ms pause, the first full sentence sent first, and no connection opened ahead of time. A new `teddy` run therefore also logs false starts, which the old one did not.
3. **The end of the caller's audio.** `run_fast.py` skipped the last 10 ms window of a clip when it looked for the last word. On the 20 real clips this makes no difference: the new function gives the same cut on every one. On a clip with no silence at the end, the old one cut 10 ms of speech.
4. **A failed call is written to the run file at once.** Before, it was only written when a later call succeeded.
5. **New runs go to `out/`**, not to `runs/`, so the logs of the day cannot be overwritten.

`voicebench/` has been tested against local fake services. It has not made a live call. If a new live run behaves differently from the logs here, suspect the new code first.
