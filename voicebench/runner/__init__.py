"""The runner: play each caller line to one setup, one fresh call per line, and save what came back."""
from __future__ import annotations

import json
import pathlib

from .. import paths
from ..audio import caller_chunks, write_wav
from ..setups import Setup
from . import cascade, speech
from .common import Endpoints, Keys


async def run_setup(setup: Setup, lines: list[dict], instructions: str, keys: Keys,
                    endpoints: Endpoints = Endpoints(), run: str = "1",
                    callers: pathlib.Path = paths.CALLERS, out: pathlib.Path = paths.OUT,
                    backend: bool = False, log=print) -> pathlib.Path:
    """Run the given lines against one setup. Returns the path of the run file.

    The run file is written after every call, so a run that stops half way
    keeps what it has, and a second go with other `lines` fills in the rest.
    """
    tag = f"{setup.name}-run{run}"
    resfile = out / "runs" / f"{tag}.json"
    resfile.parent.mkdir(parents=True, exist_ok=True)
    results = json.loads(resfile.read_text(encoding="utf-8")) if resfile.exists() else {}
    for line in lines:
        chunks, cut_ms = caller_chunks(callers / f"{line['n']:02d}.wav")
        try:
            if setup.pipeline == "speech":
                record, audio = await speech.one_call(setup, line, chunks, cut_ms, instructions,
                                                      keys, endpoints, backend)
            else:
                record, audio = await cascade.one_call(setup, line, chunks, cut_ms, instructions,
                                                       keys, endpoints)
        except Exception as e:  # keep going; a failed call is a result too
            results[str(line["n"])] = {"n": line["n"], "error": repr(e)}
            resfile.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
            log(f"{line['n']:2d} FAILED {repr(e)[:200]}")
            continue
        record["setup"] = setup.name
        if audio:
            write_wav(out / "clips" / tag / f"{line['n']:02d}.wav", audio)
        results[str(line["n"])] = record
        resfile.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
        log(f"{line['n']:2d} {record['first_sound_ms']} ms | heard: {record['heard'][:90]}\n"
            f"     said: {record['said'][:300]}")
        if record["errors"]:
            log("     ERRORS: " + json.dumps(record["errors"], ensure_ascii=False)[:400])
    return resfile
