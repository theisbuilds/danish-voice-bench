"""Make the 20 caller clips with ElevenLabs Danish voices, as 24 kHz mono PCM16 wav.

The caller audio is not in the repository. This makes it again from
data/lines.json. A new clip will not be the same recording as the one used on
18 Nov 2026, because the voice model does not say a line the same way twice.
Needs ELEVENLABS_API_KEY and ffmpeg.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import urllib.error
import urllib.request

from . import paths
from .setups import VOICES

CALLER_MODEL = "eleven_v4"
PLAIN = "aresample=24000"
BAD_LINE = "atempo=1.12,highpass=f=300,lowpass=f=3400,volume=0.45,aresample=24000"  # low, fast, phone band


def ffmpeg_filter(line: dict) -> str:
    return BAD_LINE if line.get("fx") == "badline" else PLAIN


def make_callers(lines: list[dict], key: str, base: str = "https://api.elevenlabs.io",
                 callers: pathlib.Path = paths.CALLERS, log=print) -> int:
    """Make the clips that do not exist yet. Returns the number of characters sent."""
    callers.mkdir(parents=True, exist_ok=True)
    chars = 0
    for line in lines:
        out = callers / f"{line['n']:02d}.wav"
        if out.exists():
            continue
        body = json.dumps({"text": line["text"], "model_id": CALLER_MODEL}).encode()
        req = urllib.request.Request(
            f"{base}/v1/text-to-speech/{VOICES[line['voice']]}?output_format=mp3_44100_128",
            data=body, headers={"xi-api-key": key, "Content-Type": "application/json"})
        mp3 = out.with_suffix(".mp3")
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                mp3.write_bytes(r.read())
        except urllib.error.HTTPError as e:
            raise SystemExit(f"line {line['n']}: HTTP {e.code} {e.read()[:300]!r}")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-af", ffmpeg_filter(line),
                        "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(out)], check=True)
        chars += len(line["text"])
        log(f"{line['n']:2d} {line['voice']} {out.name}")
    log(f"characters sent: {chars}")
    return chars
