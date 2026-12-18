"""Danish voice agent test runner.

Plays each caller clip (callers/NN.wav, 24 kHz mono PCM16) into a voice system in real time,
one fresh session per line, and saves what came back.

  python3 run_test.py live     [--lines 1,2] [--run 1]   -> OpenAI gpt-live-1      (wss /v1/live/sessions)
  python3 run_test.py realtime [--lines 1,2] [--run 1]   -> OpenAI gpt-realtime-2.1 (wss /v1/realtime)

Needs OPENAI_API_KEY in the environment. Output: runs/<system>-run<N>.json and clips/<system>-run<N>/NN.wav.
Time to first sound = first reply audio received after the last caller audio was sent (network included,
phone network not included).
"""
import argparse, array, asyncio, base64, json, os, pathlib, sys, time, urllib.request, wave
import websockets

HERE = pathlib.Path(__file__).parent
RATE = 24000
CHUNK = 960  # 20 ms of PCM16 mono at 24 kHz
SILENCE = base64.b64encode(b"\x00" * CHUNK).decode()
KEY = os.environ["OPENAI_API_KEY"]
INSTRUCTIONS = (HERE / "facts-da.md").read_text(encoding="utf-8").split("\n", 2)[2].strip()

LOUD = 250  # RMS above this counts as speech; gpt-live-1 streams audio all the time, silence included


def rms(b):
    a = array.array("h", b[: len(b) // 2 * 2])
    return (sum(x * x for x in a) / len(a)) ** 0.5 if a else 0.0


BACKEND_MODEL = "gpt-5.4-mini"


def backend_answer(heard):
    """The second model gpt-live-1 hands hard questions to (client delegation). Same facts, text only."""
    body = json.dumps({"model": BACKEND_MODEL, "instructions": INSTRUCTIONS + "\n\nSvar i en til tre korte sætninger på dansk.",
                       "input": "Kunden sagde i telefonen: " + heard}).encode()
    req = urllib.request.Request("https://api.openai.com/v1/responses", data=body,
                                 headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    d = json.loads(urllib.request.urlopen(req, timeout=60).read())
    text = "".join(c.get("text", "") for o in d.get("output", []) if o.get("type") == "message" for c in o.get("content", []))
    return text.strip(), d.get("usage")


SYSTEMS = {
    "live": {"url": "wss://api.openai.com/v1/live/sessions", "model": "gpt-live-1"},
    "realtime": {"url": "wss://api.openai.com/v1/realtime?model=gpt-realtime-2.1", "model": "gpt-realtime-2.1"},
}


def clip_chunks(n):
    w = wave.open(str(HERE / "callers" / f"{n:02d}.wav"))
    assert w.getframerate() == RATE and w.getnchannels() == 1 and w.getsampwidth() == 2
    pcm = w.readframes(w.getnframes())
    if len(pcm) % CHUNK:
        pcm += b"\x00" * (CHUNK - len(pcm) % CHUNK)
    return [base64.b64encode(pcm[i:i + CHUNK]).decode() for i in range(0, len(pcm), CHUNK)]


async def one_call(system, line, backend=False):
    cfg = SYSTEMS[system]
    live = system == "live"
    st = {"heard": "", "said": "", "audio": bytearray(), "t_end": None, "t_first": None,
          "early_audio": 0, "last_audio": None, "done": False, "usage": None, "errors": [], "events": {}}
    append = "session.input_audio.append" if live else "input_audio_buffer.append"

    async with websockets.connect(cfg["url"], additional_headers={"Authorization": f"Bearer {KEY}"},
                                  max_size=None, open_timeout=20) as ws:
        if live:
            await ws.send(json.dumps({"type": "session.start", "event_id": "event_start", "session": {
                "model": cfg["model"], "instructions": INSTRUCTIONS,
                "audio": {"format": {"type": "audio/pcm", "rate": RATE}}}}))
        else:
            tr = {"model": "gpt-4o-transcribe"}
            if line["n"] != 19:
                tr["language"] = "da"
            await ws.send(json.dumps({"type": "session.update", "session": {
                "type": "realtime", "instructions": INSTRUCTIONS, "output_modalities": ["audio"],
                "audio": {"input": {"format": {"type": "audio/pcm", "rate": RATE}, "transcription": tr,
                                    "turn_detection": {"type": "server_vad", "threshold": 0.5,
                                                       "prefix_padding_ms": 300, "silence_duration_ms": 500}},
                          "output": {"format": {"type": "audio/pcm", "rate": RATE}, "voice": "marin"}}}}))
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
                            did = ev["delegation"]["id"]
                            t_b = time.monotonic()
                            text, busage = await asyncio.to_thread(backend_answer, st["heard"])
                            st["backend"] = {"text": text, "usage": busage, "ms": round((time.monotonic() - t_b) * 1000)}
                            await ws.send(json.dumps({"type": "session.commentary.append", "event_id": "result_1",
                                                      "delegation_id": did, "content": text}))
                            st["last_audio"] = time.monotonic()
                            st["pending"] = False
                    elif t == "error":
                        st["errors"].append(ev.get("error") or ev)
                        started.set()
            except websockets.ConnectionClosed:
                pass
            closed.set()

        rtask = asyncio.create_task(reader())
        await asyncio.wait_for(started.wait(), 20)
        if st["errors"]:
            rtask.cancel()
            return st

        async def send_paced(chunks, t0):
            for i, c in enumerate(chunks):
                await ws.send(json.dumps({"type": append, "audio": c}))
                delay = t0 + (i + 1) * 0.02 - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)

        # lead-in silence; if the agent greets first, let it finish before the caller speaks
        await send_paced([SILENCE] * 40, time.monotonic())
        g0 = time.monotonic()
        while st["last_audio"] and time.monotonic() - st["last_audio"] < 1.2 and time.monotonic() - g0 < 15:
            await send_paced([SILENCE] * 10, time.monotonic())
        st["greeting_bytes"] = st["early_audio"]
        st["early_audio"] = 0
        await send_paced(clip_chunks(line["n"]), time.monotonic())
        st["t_end"] = time.monotonic()
        # keep the line open with silence until the reply has ended
        while True:
            await send_paced([SILENCE] * 10, time.monotonic())
            now = time.monotonic()
            if st["errors"]:
                break
            if st["t_first"]:
                quiet = now - st["last_audio"]
                played_until = st["t_first"] + len(st["audio"]) / 2 / RATE
                if live:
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
        rtask.cancel()
    return st


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("system", choices=list(SYSTEMS))
    ap.add_argument("--lines", default="")
    ap.add_argument("--run", default="1")
    ap.add_argument("--backend", action="store_true", help="live only: answer delegations with a text model")
    a = ap.parse_args()
    lines = json.load(open(HERE / "lines.json", encoding="utf-8"))
    if a.lines:
        want = {int(x) for x in a.lines.split(",")}
        lines = [l for l in lines if l["n"] in want]
    tag = f"{a.system}-run{a.run}"
    outdir = HERE / "clips" / tag
    outdir.mkdir(parents=True, exist_ok=True)
    (HERE / "runs").mkdir(exist_ok=True)
    resfile = HERE / "runs" / f"{tag}.json"
    results = json.load(open(resfile)) if resfile.exists() else {}
    for l in lines:
        t0 = time.monotonic()
        try:
            st = await one_call(a.system, l, a.backend)
        except Exception as e:  # keep going; a failed call is a result too
            results[str(l["n"])] = {"n": l["n"], "error": repr(e)}
            print(l["n"], "FAILED", repr(e)[:200])
            continue
        ms = round((st["t_first"] - st["t_end"]) * 1000) if st["t_first"] and st["t_end"] else None
        secs = round(len(st["audio"]) / 2 / RATE, 1)
        if st["audio"]:
            w = wave.open(str(outdir / f"{l['n']:02d}.wav"), "wb")
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(bytes(st["audio"])); w.close()
        results[str(l["n"])] = {"n": l["n"], "group": l["g"], "line": l["text"], "key": l["key"],
                                "heard": st["heard"].strip(), "said": st["said"].strip(), "first_sound_ms": ms,
                                "reply_seconds": secs, "spoke_over_caller_bytes": st["early_audio"],
                                "greeting_bytes": st.get("greeting_bytes", 0), "usage": st["usage"],
                                "session_seconds": round(time.monotonic() - t0, 1), "errors": st["errors"],
                                "events": st["events"], "peak_rms": st.get("peak"),
                                "delegations": st.get("delegations", 0), "backend": st.get("backend")}
        json.dump(results, open(resfile, "w"), ensure_ascii=False, indent=1)
        print(f"{l['n']:2d} {ms} ms | heard: {st['heard'].strip()[:90]}\n     said: {st['said'].strip()[:300]}")
        if st["errors"]:
            print("     ERRORS:", json.dumps(st["errors"], ensure_ascii=False)[:400])
    print("saved", resfile)


asyncio.run(main())
