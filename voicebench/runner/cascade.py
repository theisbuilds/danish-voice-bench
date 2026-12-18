"""Cascade pipeline: a model hears the caller and writes the reply, an ElevenLabs voice speaks it.

The first piece of the reply is sent to the voice as soon as it exists, so the
caller hears something early. A reply the model starts while the caller is
still talking (the caller paused) is counted as a false start; it is dropped
if the model cancels it.
"""
from __future__ import annotations

import asyncio
import http.client
import json
import re
import time
import urllib.parse

import websockets

from ..audio import RATE, SILENCE
from ..setups import VOICES, Setup
from ..timing import first_sound_ms
from .common import Endpoints, Keys, send_paced
from .speech import ENGLISH_LINE

# a sentence ends after a letter + . ! ? and before a capital; "den 24. november" and "7.30" do not split
SENTENCE = re.compile(r"(?<=[A-Za-zÆØÅæøå]{2}[.!?])\s+(?=[A-ZÆØÅ])")
# a clause ends in a comma after a small letter
CLAUSE = re.compile(r"(?<=[a-zæøå]),\s+")
CLAUSE_MIN_CHARS = 20


def first_piece(text: str, mode: str) -> tuple[str, int] | None:
    """The first piece of a growing reply that can go to the voice, and where the rest starts.

    mode "sentence": the first full sentence.
    mode "clause": the first full sentence, or else a clause that ends in a
    comma at least 20 characters in.
    Returns None while no piece is complete.
    """
    m = SENTENCE.search(text)
    if m:
        return text[:m.start()], m.end()
    if mode == "clause":
        m = CLAUSE.search(text, CLAUSE_MIN_CHARS)
        if m:
            return text[:m.start() + 1], m.end()  # keep the comma
    return None


class Voice:
    """ElevenLabs streaming text to speech over one kept-open connection."""

    def __init__(self, model: str, voice_id: str, key: str, base: str):
        self.model, self.voice_id, self.key = model, voice_id, key
        self.base = urllib.parse.urlsplit(base)
        self.conn = None
        self.retries = 0

    def warm(self) -> None:
        cls = http.client.HTTPSConnection if self.base.scheme == "https" else http.client.HTTPConnection
        self.conn = cls(self.base.netloc, timeout=120)
        self.conn.connect()

    def speak(self, text: str, gen: dict, st: dict) -> None:
        """Blocking: stream one piece of text as 24 kHz PCM and note when the first byte lands."""
        body = {"text": text, "model_id": self.model}
        if self.model.endswith("_v2_5"):
            body["language_code"] = "da"
        path = f"/v1/text-to-speech/{self.voice_id}/stream?output_format=pcm_24000"
        headers = {"xi-api-key": self.key, "Content-Type": "application/json"}
        for attempt in (0, 1):
            try:
                if self.conn is None:
                    self.warm()
                self.conn.request("POST", path, body=json.dumps(body).encode(), headers=headers)
                r = self.conn.getresponse()
                break
            except (http.client.HTTPException, OSError):
                self.conn = None
                self.retries += 1
                if attempt:
                    raise
        if r.status != 200:
            msg = r.read()[:300].decode("utf-8", "replace")
            self.conn = None
            raise RuntimeError(f"ElevenLabs {r.status}: {msg}")
        try:
            while True:
                b = r.read1(4096)
                if not b:
                    break
                if gen["t_first"] is None:
                    gen["t_first"] = time.monotonic()
                gen["audio"] += b
        except Exception:
            self.conn = None  # half-read reply: this connection cannot be used again
            raise
        finally:
            # Before Python 3.12, read1() does not mark a reply with a Content-Length as finished
            # when its last byte is read. Left open, the next piece on this connection is sent,
            # fails with ResponseNotReady, and is sent a second time by the retry above.
            r.close()
        st["chars"] += len(text)


async def one_call(setup: Setup, line: dict, chunks: list[str], cut_ms: int, instructions: str,
                   keys: Keys, endpoints: Endpoints) -> tuple[dict, bytes]:
    """Play one caller line and return (record, reply audio)."""
    st = {"heard": "", "t_end": None, "errors": [], "chars": 0, "usage": [], "speaking": False}
    gens: dict[str, dict] = {}   # one entry per reply the model started
    order: list[str] = []
    voice = Voice(setup.tts_model, VOICES[setup.voice], keys.elevenlabs, endpoints.elevenlabs)
    url = f"{endpoints.openai_ws}/v1/realtime?model={setup.model}"
    append = "input_audio_buffer.append"

    async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {keys.openai}"},
                                  max_size=None, open_timeout=20) as ws:
        transcription = {"model": "gpt-4o-transcribe"}
        if line["n"] != ENGLISH_LINE:
            transcription["language"] = "da"
        await ws.send(json.dumps({"type": "session.update", "session": {
            "type": "realtime", "instructions": instructions, "output_modalities": ["text"],
            "audio": {"input": {"format": {"type": "audio/pcm", "rate": RATE}, "transcription": transcription,
                                "turn_detection": {"type": "server_vad", "threshold": 0.5,
                                                   "prefix_padding_ms": 300,
                                                   "silence_duration_ms": setup.wait_ms}}}}}))
        started = asyncio.Event()
        queue: asyncio.Queue = asyncio.Queue()

        async def reader():
            cur = None
            try:
                async for raw in ws:
                    ev = json.loads(raw)
                    t = ev.get("type", "?")
                    now = time.monotonic()
                    if t == "session.updated":
                        started.set()
                    elif t == "response.created":
                        cur = (ev.get("response") or {}).get("id") or f"r{len(order)}"
                        gens[cur] = {"said": "", "spoken": 0, "status": "open", "t_text": None,
                                     "t_first": None, "audio": bytearray(), "pieces": 0, "done_t": None}
                        order.append(cur)
                    elif t == "response.output_text.delta" and cur:
                        rid = ev.get("response_id") or cur
                        g = gens[rid]
                        if g["t_text"] is None:
                            g["t_text"] = now
                        g["said"] += ev.get("delta", "")
                        if g["spoken"] == 0:
                            piece = first_piece(g["said"], setup.first_piece)
                            if piece:
                                await queue.put((rid, piece[0]))
                                g["spoken"] = piece[1]
                    elif t == "conversation.item.input_audio_transcription.completed":
                        st["heard"] += ev.get("transcript", "") + " "
                    elif t == "response.done":
                        r = ev.get("response") or {}
                        rid = r.get("id") or cur
                        g = gens.get(rid)
                        if g is None:
                            continue
                        g["status"] = r.get("status") or "?"
                        g["done_t"] = now
                        if r.get("usage"):
                            st["usage"].append(r["usage"])
                        if g["status"] == "completed":
                            rest = g["said"][g["spoken"]:].strip()
                            if rest:
                                await queue.put((rid, rest))
                    elif t == "error":
                        st["errors"].append(ev.get("error") or ev)
                        started.set()
            except websockets.ConnectionClosed:
                pass

        async def voice_worker():
            while True:
                rid, text = await queue.get()
                g = gens[rid]
                if g["status"] not in ("open", "completed"):
                    continue  # that reply was cancelled before the voice got to it
                st["speaking"] = True
                g["pieces"] += 1
                try:
                    await asyncio.to_thread(voice.speak, text, g, st)
                except Exception as e:
                    st["errors"].append({"tts": repr(e)[:300]})
                st["speaking"] = False

        rtask = asyncio.create_task(reader())
        vtask = asyncio.create_task(voice_worker())
        final = None
        try:
            await asyncio.wait_for(started.wait(), 20)
            warm = asyncio.create_task(asyncio.to_thread(voice.warm)) if setup.warm_voice else None
            await send_paced(ws, append, [SILENCE] * 40, time.monotonic())
            if warm:
                try:
                    await warm
                except Exception:
                    pass  # speak() opens the connection itself if this failed
            await send_paced(ws, append, chunks, time.monotonic())
            st["t_end"] = time.monotonic()  # the caller's last word: the clock starts here
            while time.monotonic() - st["t_end"] < 45 and not st["errors"]:
                await send_paced(ws, append, [SILENCE] * 10, time.monotonic())
                now = time.monotonic()
                if order and gens[order[-1]]["status"] == "completed" and now - gens[order[-1]]["done_t"] > 1.2 \
                        and queue.empty() and not st["speaking"]:
                    final = order[-1]
                    break
            await asyncio.sleep(1.0)  # let the input transcript arrive
        finally:
            rtask.cancel()
            vtask.cancel()

    g = gens.get(final) or {"said": "", "t_first": None, "t_text": None, "audio": b"", "pieces": 0}
    others = [gens[r] for r in order if r != final]
    record = {"n": line["n"], "group": line["g"], "line": line["text"], "key": line["key"],
              "heard": st["heard"].strip(), "said": g["said"].strip(),
              "first_sound_ms": first_sound_ms(st["t_end"], g["t_first"]),
              "first_text_ms": first_sound_ms(st["t_end"], g["t_text"]), "clip_tail_cut_ms": cut_ms,
              "reply_seconds": round(len(g["audio"]) / 2 / RATE, 1),
              "false_starts": len(others), "false_starts_with_sound": sum(1 for o in others if o["audio"]),
              "false_start_texts": [o["said"][:200] for o in others if o["said"]],
              "wait_ms": setup.wait_ms, "brain": setup.model, "tts_model": setup.tts_model,
              "voice": setup.voice, "tts_chars": st["chars"], "tts_pieces": g["pieces"],
              "tts_retries": voice.retries, "usage": st["usage"], "errors": st["errors"]}
    return record, bytes(g["audio"])
