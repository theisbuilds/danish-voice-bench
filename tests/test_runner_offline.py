"""The runner, end to end, against local fake services. No key, no network.

Each test plays one made-up caller clip (0.5 s of tone, then 0.2 s of silence)
to a fake model that answers 0.3 s after the last loud chunk. If the runner
counts from the caller's last word the time to first sound is about 300 ms.
If it sent the trailing silence first, it would measure about 100 ms.
"""
import array
import asyncio
import json
import math

from fakes import FakeModel, FakeVoice

from voicebench.audio import RATE, read_wav, write_wav
from voicebench.runner import run_setup
from voicebench.runner.cascade import Voice, first_piece
from voicebench.runner.common import Endpoints, Keys
from voicebench.runs import load_run
from voicebench.setups import SETUPS, VOICES

LINE = {"n": 1, "g": "A", "voice": "teddy", "text": "Hej, hvad koster det i timen?", "key": "695 kroner med moms"}
REPLY = "Timeprisen er 695 kroner med moms. Du kan også ringe til kontoret."
KEYS = Keys(openai="test-key", elevenlabs="test-key")


def make_caller(folder):
    tone = array.array("h", (int(8000 * math.sin(2 * math.pi * 220 * i / RATE)) for i in range(RATE // 2)))
    write_wav(folder / "01.wav", (tone + array.array("h", [0] * (RATE // 5))).tobytes())


def run(setup, tmp_path, model, voice_url="http://unused", backend=False):
    async def go():
        async with model:
            return await run_setup(SETUPS[setup], [LINE], "Du er en digital assistent.", KEYS,
                                   Endpoints(openai_ws=model.url, elevenlabs=voice_url),
                                   callers=tmp_path / "callers", out=tmp_path / "out", log=lambda s: None)
    make_caller(tmp_path / "callers")
    resfile = asyncio.run(go())
    return load_run(resfile, expect_lines=None)[1]


def assert_counted_from_last_word(rec):
    assert rec["clip_tail_cut_ms"] == 200
    assert 250 <= rec["first_sound_ms"] <= 1500, rec["first_sound_ms"]


def test_cascade_setup_teddy(tmp_path):
    model = FakeModel("text", REPLY, heard=LINE["text"])
    with FakeVoice() as voice:
        rec = run("teddy", tmp_path, model, voice.url)
    assert_counted_from_last_word(rec)
    assert rec["said"] == REPLY and rec["heard"] == LINE["text"] and rec["errors"] == []
    assert rec["first_text_ms"] <= rec["first_sound_ms"]
    # the first sentence goes to the voice on its own, then the rest
    assert [r["text"] for r in voice.requests] == ["Timeprisen er 695 kroner med moms.",
                                                   "Du kan også ringe til kontoret."]
    assert rec["tts_pieces"] == 2 and rec["tts_chars"] == len(REPLY) - 1
    assert all(r["model_id"] == "eleven_v4_turbo" and VOICES["teddy"] in r["path"] for r in voice.requests)
    assert model.session["audio"]["input"]["turn_detection"]["silence_duration_ms"] == 500
    assert model.session["output_modalities"] == ["text"]
    assert model.paths == ["/v1/realtime?model=gpt-realtime-2.1"]
    # the reply audio is saved: two pieces of 0.1 s
    assert len(read_wav(tmp_path / "out" / "clips" / "teddy-run1" / "01.wav")) == RATE // 5


def test_cascade_setup_fast_counts_a_false_start_without_sound(tmp_path):
    reply = "Ja, vi kører også i Hvidovre, og vi har en ledig tid på fredag. Skal jeg give beskeden videre?"
    model = FakeModel("text", reply, heard=LINE["text"], false_start=True)
    with FakeVoice() as voice:
        rec = run("fast", tmp_path, model, voice.url)
    assert_counted_from_last_word(rec)
    assert rec["said"] == reply
    assert (rec["false_starts"], rec["false_starts_with_sound"]) == (1, 0)
    assert rec["false_start_texts"] == ["Et øjeblik"]
    # fast settings: shorter wait, smaller model, faster voice told to speak Danish, first clause first
    assert model.session["audio"]["input"]["turn_detection"]["silence_duration_ms"] == 250
    assert model.paths == ["/v1/realtime?model=gpt-realtime-2.1-mini"]
    assert voice.requests[0]["text"] == "Ja, vi kører også i Hvidovre,"
    assert all(r["model_id"] == "eleven_flash_v2_5" and r["language_code"] == "da" for r in voice.requests)
    assert "Et øjeblik" not in [r["text"] for r in voice.requests]


def test_speech_setup_realtime(tmp_path):
    model = FakeModel("audio", REPLY, heard=LINE["text"])
    rec = run("realtime", tmp_path, model)
    assert_counted_from_last_word(rec)
    assert rec["said"] == REPLY and rec["heard"] == LINE["text"] and rec["errors"] == []
    assert rec["reply_seconds"] == 0.3 and rec["spoke_over_caller_bytes"] == 0
    assert model.session["audio"]["output"]["voice"] == "marin"
    assert model.session["audio"]["input"]["transcription"] == {"model": "gpt-4o-transcribe", "language": "da"}


def test_speech_setup_live_ends_on_quiet_not_on_the_end_of_the_stream(tmp_path):
    model = FakeModel("live", REPLY, heard=LINE["text"])
    rec = run("live", tmp_path, model)
    assert_counted_from_last_word(rec)
    assert rec["said"] == REPLY and rec["heard"] == LINE["text"]
    assert model.session["model"] == "gpt-live-1" and model.paths == ["/v1/live/sessions"]
    assert rec["events"]["session.closed"] == 1 and rec["usage"] == {"seconds": 3.0}


def test_a_failed_call_is_logged_and_the_run_goes_on(tmp_path):
    make_caller(tmp_path / "callers")
    dead = Endpoints(openai_ws="ws://127.0.0.1:9")  # nothing listens here
    resfile = asyncio.run(run_setup(SETUPS["realtime"], [LINE], "x", KEYS, dead, callers=tmp_path / "callers",
                                    out=tmp_path / "out", log=lambda s: None))
    saved = json.loads(resfile.read_text())
    assert saved["1"]["n"] == 1 and "error" in saved["1"]


def test_two_pieces_on_one_connection_are_each_sent_once():
    """Before Python 3.12 the reply to the first piece was left open, so the second piece
    was sent, failed, and was sent again on a new connection: spoken once, billed twice."""
    with FakeVoice() as fake:
        voice = Voice("eleven_v4_turbo", VOICES["teddy"], "test-key", fake.url)
        gen, st = {"t_first": None, "audio": bytearray()}, {"chars": 0}
        for text in ("Første sætning.", "Anden sætning.", "Tredje sætning."):
            voice.speak(text, gen, st)
    assert [r["text"] for r in fake.requests] == ["Første sætning.", "Anden sætning.", "Tredje sætning."]
    assert voice.retries == 0
    assert len(gen["audio"]) == 3 * RATE // 10 * 2  # three pieces of 0.1 s, PCM16


def test_cascade_runs_log_no_voice_retries(tmp_path):
    model = FakeModel("text", REPLY, heard=LINE["text"])
    with FakeVoice() as voice:
        rec = run("teddy", tmp_path, model, voice.url)
    assert rec["tts_retries"] == 0 and len(voice.requests) == 2


def test_first_piece_for_the_voice():
    # a full sentence, in both modes
    assert first_piece("Timeprisen er 695 kroner. Du kan", "sentence") == ("Timeprisen er 695 kroner.", 26)
    # "den 24. november" and "7.30" are not sentence ends
    assert first_piece("Vi har tid den 24. november klokken 7.30 og", "sentence") is None
    # no piece until the next sentence has started
    assert first_piece("Timeprisen er 695 kroner.", "sentence") is None
    # clause mode: a comma at least 20 characters in is enough
    assert first_piece("Ja, vi kører også i Hvidovre, og vi", "clause") == ("Ja, vi kører også i Hvidovre,", 30)
    assert first_piece("Ja, vi kører også i Hvidovre, og vi", "sentence") is None
    assert first_piece("Ja, det gør vi", "clause") is None  # the comma comes too early
