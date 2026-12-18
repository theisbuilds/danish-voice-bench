"""The four setups that were tested, as configuration.

There are two pipelines:
- "speech": one model hears the caller and speaks the reply (speech to speech).
- "cascade": one model hears the caller and writes the reply as text, and an
  ElevenLabs voice speaks it.

Everything else that differs between the setups is a field here.
"""
from __future__ import annotations

from dataclasses import dataclass

# ElevenLabs voice ids of the four Danish voices used as callers. Teddy is also the agent's voice.
VOICES = {
    "teddy": "EU14UTtflRFtOAuWCuVe",
    "isabella": "gIfqD5jrnhkFu8ENVbXC",
    "mathias": "ygiXC2Oa1BiHksD3WkJZ",
    "soren": "xj6X4BCUsv9oxohm1E8o",
}


@dataclass(frozen=True)
class Setup:
    name: str
    label: str                    # the name used in the write-up
    pipeline: str                 # "speech" or "cascade"
    model: str                    # the model that hears the caller
    run_file: str                 # the logged run of 18 Nov 2026 in runs/
    protocol: str = "realtime"    # "realtime" (wss /v1/realtime) or "live" (wss /v1/live/sessions)
    wait_ms: int = 500            # silence the model waits for before it answers
    builtin_voice: str | None = None   # speech pipeline, realtime protocol
    tts_model: str | None = None       # cascade: the ElevenLabs voice model
    voice: str | None = None           # cascade: a key of VOICES
    first_piece: str = "sentence"      # cascade: what is sent to the voice first, "sentence" or "clause"
    warm_voice: bool = False           # cascade: open the connection to the voice while the caller talks


SETUPS = {s.name: s for s in (
    Setup(name="live", label="Newest voice model, built-in voice",
          pipeline="speech", protocol="live", model="gpt-live-1",
          run_file="live-run1.json"),
    Setup(name="realtime", label="Realtime model, built-in voice",
          pipeline="speech", protocol="realtime", model="gpt-realtime-2.1", builtin_voice="marin",
          run_file="realtime-run1.json"),
    Setup(name="teddy", label="Realtime model with a native Danish voice",
          pipeline="cascade", model="gpt-realtime-2.1",
          tts_model="eleven_v4_turbo", voice="teddy",
          run_file="eleven-run1.json"),
    Setup(name="fast", label="Smaller model, faster Danish voice, shorter pause",
          pipeline="cascade", model="gpt-realtime-2.1-mini", wait_ms=250,
          tts_model="eleven_flash_v2_5", voice="teddy", first_piece="clause", warm_voice=True,
          run_file="fast-run1.json"),
)}
