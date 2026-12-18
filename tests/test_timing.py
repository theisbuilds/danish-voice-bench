"""The latency calculation: the clock starts at the caller's last word."""
import array
import math

import pytest

from voicebench.audio import CHUNK, RATE, caller_chunks, to_chunks, trim_trailing_silence, write_wav
from voicebench.timing import first_sound_ms, from_last_word_ms, median_ms


def tone(seconds, amplitude=8000):
    n = int(RATE * seconds)
    return array.array("h", (int(amplitude * math.sin(2 * math.pi * 220 * i / RATE)) for i in range(n)))


def silence(seconds):
    return array.array("h", [0] * int(RATE * seconds))


def test_trailing_silence_is_cut():
    clip = tone(0.5) + silence(0.2)
    cut, cut_ms = trim_trailing_silence(clip)
    assert cut_ms == 200
    assert len(cut) == len(tone(0.5))


def test_silence_before_and_inside_the_line_is_kept():
    clip = silence(0.3) + tone(0.2) + silence(0.4) + tone(0.2) + silence(0.23)
    cut, cut_ms = trim_trailing_silence(clip)
    assert cut_ms == 230
    assert len(cut) == len(clip) - int(RATE * 0.23)


def test_quiet_noise_at_the_end_counts_as_silence():
    hiss = array.array("h", [100, -100] * (RATE // 10))  # 0.2 s, RMS 100, under the speech level of 250
    _, cut_ms = trim_trailing_silence(tone(0.3) + hiss)
    assert cut_ms == 200


def test_a_clip_without_trailing_silence_is_not_shortened():
    clip = tone(0.5)
    cut, cut_ms = trim_trailing_silence(clip)
    assert cut_ms == 0 and len(cut) == len(clip)


def test_a_silent_clip_is_cut_to_nothing():
    cut, cut_ms = trim_trailing_silence(silence(0.5))
    assert len(cut) == 0 and cut_ms == 500


def test_chunks_are_20_ms_and_the_last_is_padded():
    chunks = to_chunks(tone(0.05))  # 50 ms is two and a half chunks
    assert len(chunks) == 3
    import base64
    assert all(len(base64.b64decode(c)) == CHUNK for c in chunks)


def test_caller_chunks_reads_a_wav_and_cuts_the_tail(tmp_path):
    write_wav(tmp_path / "01.wav", (tone(0.5) + silence(0.2)).tobytes())
    chunks, cut_ms = caller_chunks(tmp_path / "01.wav")
    assert cut_ms == 200
    assert len(chunks) == 25  # 0.5 s of speech, not 0.7 s


def test_first_sound_is_counted_in_whole_milliseconds():
    assert first_sound_ms(10.0, 11.4016) == 1402
    assert first_sound_ms(10.0, None) is None
    assert first_sound_ms(None, 11.0) is None


def test_old_records_get_the_clip_tail_added_back():
    tails = {"1": 190}
    logged_from_end_of_clip = {"n": 1, "first_sound_ms": 1571}
    logged_from_last_word = {"n": 1, "first_sound_ms": 1080, "clip_tail_cut_ms": 190}
    assert from_last_word_ms(logged_from_end_of_clip, tails) == 1761
    assert from_last_word_ms(logged_from_last_word, tails) == 1080
    assert from_last_word_ms({"n": 1, "first_sound_ms": None}, tails) is None


def test_median_rounds_halves_up():
    assert median_ms([1574, 1575]) == 1575   # 1574.5
    assert median_ms([1401, 1402]) == 1402   # 1401.5
    assert median_ms([900, 1000, 3000]) == 1000
    with pytest.raises(ValueError):
        median_ms([])
