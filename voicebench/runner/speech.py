"""Speech pipeline: one model hears the caller and speaks the reply.

Two protocols are covered, picked by `setup.protocol`:
- "realtime": wss /v1/realtime (gpt-realtime-2.1), reply ends with `response.done`.
- "live": wss /v1/live/sessions (gpt-live-1). This model sends audio all the
  time, silence included, so the end of a reply is found by loudness. It also
  hands hard questions to a second model (`session.delegation.created`); with
  `backend=True` a text model answers those.
"""
from __future__ import annotations

import asyncio
import base64
import json
import time
import urllib.request

import websockets

from ..audio import RATE, SILENCE, rms, LOUD
from ..setups import Setup
from ..timing import first_sound_ms
from .common import Endpoints, Keys, send_paced

BACKEND_MODEL = "gpt-5.4-mini"
ENGLISH_LINE = 19  # the caller who speaks English; the transcriber is not told "Danish" for this one


def backend_answer(heard: str, instructions: str, keys: Keys, endpoints: Endpoints):
    """The second model gpt-live-1 hands hard questions to. Same facts, text only."""
    body = json.dumps({"model": BACKEND_MODEL,
                       "instructions": instructions + "\n\nSvar i en til tre korte sætninger på dansk.",
                       "input": "Kunden sagde i telefonen: " + heard}).encode()
    req = urllib.request.Request(endpoints.openai_http + "/v1/responses", data=body,
                                 headers={"Authorization": f"Bearer {keys.openai}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read())
    text = "".join(c.get("text", "") for o in d.get("output", []) if o.get("type") == "message"
                   for c in o.get("content", []))
    return text.strip(), d.get("usage")


def _session_event(setup: Setup, line: dict, instructions: str) -> dict:
    if setup.protocol == "live":
        return {"type": "session.start", "event_id": "event_start", "session": {
            "model": setup.model, "instructions": instructions,
            "audio": {"format": {"type": "audio/pcm", "rate": RATE}}}}
    transcription = {"model": "gpt-4o-transcribe"}
    if line["n"] != ENGLISH_LINE:
        transcription["language"] = "da"
    return {"type": "session.update", "session": {
        "type": "realtime", "instructions": instructions, "output_modalities": ["audio"],
        "audio": {"input": {"format": {"type": "audio/pcm", "rate": RATE}, "transcription": transcription,
                            "turn_detection": {"type": "server_vad", "threshold": 0.5,
                                               "prefix_padding_ms": 300,
                                               "silence_duration_ms": setup.wait_ms}},
                  "output": {"format": {"type": "audio/pcm", "rate": RATE}, "voice": setup.builtin_voice}}}}


async def one_call(setup: Setup, line: dict, chunks: list[str], cut_ms: int, instructions: str,
                   keys: Keys, endpoints: Endpoints, backend: bool = False) -> tuple[dict, bytes]:
    """Play one caller line and return (record, reply audio)."""
    live = setup.protocol == "live"
    url = endpoints.openai_ws + ("/v1/live/sessions" if live else f"/v1/realtime?model={setup.model}")
    append = "session.input_audio.append" if live else "input_audio_buffer.append"
    st = {"heard": "", "said": "", "audio": bytearray(), "t_end": None, "t_first": None,
          "early_audio": 0, "last_audio": None, "done": False, "usage": None, "errors": [], "events": {}}
    t0 = time.monotonic()

    async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {keys.openai}"},
                                  max_size=None, open_timeout=20) as ws:
        await ws.send(json.dumps(_session_event(setup, line, instructions)))
        started = asyncio.Event()
        closed = asyncio.Event()

        async def reader():
            try:
                async for raw in ws:
                    ev = json.loads(raw)
                    t = ev.get("type", "?")
                    st["events"][t] = st["events"].get(t, 0) + 1
                    now = time.monotonic()
                    if t in ("session.started", "session.updated"):
                        started.set()
                    elif t in ("session.output_audio.delta", "response.output_audio.delta"):
                        b = base64.b64decode(ev.get("delta", ""))
                        loud = rms(b) > LOUD
                        st["peak"] = max(st.get("peak", 0), round(rms(b)))
                        if st["t_end"] is None:
                            if loud:
                                st["early_audio"] += len(b)  # spoke before the caller finished
                        else:
                            if st["t_first"] is None and loud:
                                st["t_first"] = now
                            if st["t_first"] is not None:
                                st["audio"] += b
                        if loud:
                            st["last_audio"] = now
                    elif t in ("session.output_transcript.delta", "response.output_audio_transcript.delta"):
                        st["said"] += ev.get("delta", "")
                    elif t == "session.input_transcript.delta":
                        st["heard"] += ev.get("delta", "")
                    elif t == "conversation.item.input_audio_transcription.completed":
                        st["heard"] += ev.get("transcript", "")
                    elif t == "response.done":
                        st["usage"] = (ev.get("response") or {}).get("usage")
                        st["done"] = True
                    elif t in ("session.usage.updated", "session.closed"):
                        st["usage"] = ev.get("usage") or st["usage"]
                        if t == "session.closed":
                            closed.set()
                    elif t == "session.delegation.created":
                        st["delegations"] = st.get("delegations", 0) + 1
                        if backend:
                            st["pending"] = True
                            t_b = time.monotonic()
                            text, usage = await asyncio.to_thread(backend_answer, st["heard"], instructions,
                                                                  keys, endpoints)
                            st["backend"] = {"text": text, "usage": usage,
                                             "ms": round((time.monotonic() - t_b) * 1000)}
                            await ws.send(json.dumps({"type": "session.commentary.append", "event_id": "result_1",
                                                      "delegation_id": ev["delegation"]["id"], "content": text}))
                            st["last_audio"] = time.monotonic()
                            st["pending"] = False
                    elif t == "error":
                        st["errors"].append(ev.get("error") or ev)
                        started.set()
            except websockets.ConnectionClosed:
                pass
            closed.set()

        rtask = asyncio.create_task(reader())
        try:
            await asyncio.wait_for(started.wait(), 20)
            if not st["errors"]:
                # lead-in silence; if the agent greets first, let it finish before the caller speaks
                await send_paced(ws, append, [SILENCE] * 40, time.monotonic())
                g0 = time.monotonic()
                while st["last_audio"] and time.monotonic() - st["last_audio"] < 1.2 and time.monotonic() - g0 < 15:
                    await send_paced(ws, append, [SILENCE] * 10, time.monotonic())
                st["greeting_bytes"] = st["early_audio"]
                st["early_audio"] = 0
                await send_paced(ws, append, chunks, time.monotonic())
                st["t_end"] = time.monotonic()  # the caller's last word: the clock starts here
                # keep the line open with silence until the reply has ended
                while True:
                    await send_paced(ws, append, [SILENCE] * 10, time.monotonic())
                    now = time.monotonic()
                    if st["errors"]:
                        break
                    if st["t_first"]:
                        quiet = now - st["last_audio"]
                        played_until = st["t_first"] + len(st["audio"]) / 2 / RATE
                        if live:
                            # this model never stops sending audio, so wait for 2.5 s without a loud chunk
                            if (quiet > 2.5 and not st.get("pending")) or now - st["t_first"] > 50:
                                break
                        elif (st["done"] and quiet > 0.6 and now > played_until - 0.5) or now - st["t_first"] > 40:
                            break
                    elif now - st["t_end"] > 20:
                        break
                if live:
                    try:
                        await ws.send(json.dumps({"type": "session.close"}))
                        await asyncio.wait_for(closed.wait(), 15)
                    except Exception:
                        pass
                else:
                    await asyncio.sleep(1.5)  # let the input transcript arrive
        finally:
            rtask.cancel()

    record = {"n": line["n"], "group": line["g"], "line": line["text"], "key": line["key"],
              "heard": st["heard"].strip(), "said": st["said"].strip(),
              "first_sound_ms": first_sound_ms(st["t_end"], st["t_first"]), "clip_tail_cut_ms": cut_ms,
              "reply_seconds": round(len(st["audio"]) / 2 / RATE, 1),
              "spoke_over_caller_bytes": st["early_audio"], "greeting_bytes": st.get("greeting_bytes", 0),
              "usage": st["usage"], "session_seconds": round(time.monotonic() - t0, 1),
              "errors": st["errors"], "events": st["events"], "peak_rms": st.get("peak"),
              "delegations": st.get("delegations", 0), "backend": st.get("backend")}
    return record, bytes(st["audio"])
