"""Caller audio: loudness, the cut after the last word, and 20 ms chunks.

All audio in the bench is 24 kHz mono PCM16. Nothing here touches the network.
"""
from __future__ import annotations

import array
import base64
import pathlib
import wave

RATE = 24000
CHUNK = 960   # bytes: 20 ms of PCM16 mono at 24 kHz
LOUD = 250    # RMS above this counts as speech
WINDOW = 240  # samples: 10 ms


def rms(pcm: bytes) -> float:
    """Loudness (root mean square) of a block of PCM16 audio."""
    a = array.array("h", pcm[: len(pcm) // 2 * 2])
    return (sum(x * x for x in a) / len(a)) ** 0.5 if a else 0.0


def last_word_end(samples: array.array, loud: int = LOUD, window: int = WINDOW) -> int:
    """Index of the sample where the last loud 10 ms window ends. 0 if nothing is loud."""
    last = 0
    for i in range(0, len(samples), window):
        seg = samples[i:i + window]
        if (sum(x * x for x in seg) / len(seg)) ** 0.5 > loud:
            last = i + len(seg)
    return last


def trim_trailing_silence(samples: array.array, rate: int = RATE, loud: int = LOUD,
                          window: int = WINDOW) -> tuple[array.array, int]:
    """Cut the silence after the caller's last word. Returns (samples, milliseconds cut).

    The caller clips end with about 0.2 s of silence. If it is sent, the clock
    starts 0.2 s after the caller stopped talking and every time looks 0.2 s
    better than it is.
    """
    end = last_word_end(samples, loud, window)
    cut_ms = round((len(samples) - end) / rate * 1000)
    return samples[:end], cut_ms


def to_chunks(samples: array.array) -> list[str]:
    """Split audio into base64 chunks of 20 ms. The last chunk is padded with silence."""
    pcm = samples.tobytes()
    if len(pcm) % CHUNK:
        pcm += b"\x00" * (CHUNK - len(pcm) % CHUNK)
    return [base64.b64encode(pcm[i:i + CHUNK]).decode() for i in range(0, len(pcm), CHUNK)]


SILENCE = base64.b64encode(b"\x00" * CHUNK).decode()


def read_wav(path: pathlib.Path) -> array.array:
    with wave.open(str(path)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise ValueError(f"{path} must be 24 kHz mono PCM16")
        return array.array("h", w.readframes(w.getnframes()))


def write_wav(path: pathlib.Path, pcm: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm[: len(pcm) // 2 * 2])


def caller_chunks(path: pathlib.Path) -> tuple[list[str], int]:
    """A caller clip as 20 ms chunks with the trailing silence cut. Returns (chunks, ms cut)."""
    samples, cut_ms = trim_trailing_silence(read_wav(path))
    return to_chunks(samples), cut_ms
