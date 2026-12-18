"""Time to first sound.

The clock starts at the caller's last word and stops at the first sound from
the agent. The first three runs on 18 Nov 2026 started the clock at the end of
the sound file, which is about 0.2 s later. Those run files are kept as they
were logged, and `from_last_word_ms` adds the missing silence back.
"""
from __future__ import annotations

import statistics


def first_sound_ms(t_last_word: float | None, t_first_sound: float | None) -> int | None:
    """Milliseconds between two clock readings in seconds. None if the agent never spoke."""
    if t_last_word is None or t_first_sound is None:
        return None
    return round((t_first_sound - t_last_word) * 1000)


def from_last_word_ms(record: dict, clip_tails: dict[str, int]) -> int | None:
    """Time to first sound for one logged call, counted from the caller's last word.

    A record that holds `clip_tail_cut_ms` was measured from the last word
    already. An older record was measured from the end of the clip, so the
    silence at the end of that clip is added.
    """
    ms = record.get("first_sound_ms")
    if ms is None:
        return None
    if "clip_tail_cut_ms" in record:
        return ms
    return ms + clip_tails[str(record["n"])]


def median_ms(values: list[int]) -> int:
    """Median in whole milliseconds, halves rounded up (1574.5 becomes 1575)."""
    if not values:
        raise ValueError("no times to take a median of")
    return int(statistics.median(values) + 0.5)
