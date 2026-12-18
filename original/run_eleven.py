"""Danish voice agent test, third system: OpenAI listens and thinks, ElevenLabs speaks.

gpt-realtime-2.1 hears the caller and writes the reply as text; the text is spoken by an ElevenLabs
Danish voice (eleven_v4_turbo), first sentence first so the caller hears something early.
This is NOT ElevenLabs Agents (the key here lacks that permission); it tests the voice.

  python3 run_eleven.py [--lines 1,2] [--run 1] [--voice teddy]

Needs OPENAI_API_KEY and ELEVENLABS_API_KEY. Output: runs/eleven-run<N>.json, clips/eleven-run<N>/NN.wav.
Time to first sound = first ElevenLabs audio byte received after the last caller audio was sent.
"""
import argparse, asyncio, base64, json, os, pathlib, re, time, urllib.request, wave
import websockets

HERE = pathlib.Path(__file__).parent
RATE = 24000
CHUNK = 960
SILENCE = base64.b64encode(b"\x00" * CHUNK).decode()
OKEY = os.environ["OPENAI_API_KEY"]
EKEY = os.environ["ELEVENLABS_API_KEY"]
INSTRUCTIONS = (HERE / "facts-da.md").read_text(encoding="utf-8").split("\n", 2)[2].strip()
VOICES = {"teddy": "EU14UTtflRFtOAuWCuVe", "isabella": "gIfqD5jrnhkFu8ENVbXC",
          "mathias": "ygiXC2Oa1BiHksD3WkJZ", "soren": "xj6X4BCUsv9oxohm1E8o"}
TTS_MODEL = "eleven_v4_turbo"
URL = "wss://api.openai.com/v1/realtime?model=gpt-realtime-2.1"
# a sentence ends after a letter + . ! ? and before a capital; "den 24. november" and "7.30" do not split
BOUNDARY = re.compile(r"(?<=[A-Za-zÆØÅæøå]{2}[.!?])\s+(?=[A-ZÆØÅ])")


def clip_chunks(n):
    w = wave.open(str(HERE / "callers" / f"{n:02d}.wav"))
    pcm = w.readframes(w.getnframes())
    if len(pcm) % CHUNK:
        pcm += b"\x00" * (CHUNK - len(pcm) % CHUNK)
    return [base64.b64encode(pcm[i:i + CHUNK]).decode() for i in range(0, len(pcm), CHUNK)]


def speak(text, voice, st):
    """Blocking: stream one piece of text from ElevenLabs as 24 kHz PCM; note when the first byte lands."""
    body = json.dumps({"text": text, "model_id": TTS_MODEL}).encode()
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{VOICES[voice]}/stream?output_format=pcm_24000",
        data=body, headers={"xi-api-key": EKEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        while True:
            b = r.read(4096)
            if not b:
                break
            if st["t_first"] is None:
                st["t_first"] = time.monotonic()
            st["audio"] += b
    st["chars"] += len(text)


async def one_call(line, voice):
    st = {"heard": "", "said": "", "audio": bytearray(), "t_end": None, "t_first": None, "t_text": None,
          "done": False, "usage": None, "errors": [], "chars": 0, "pieces": 0}
    async with websockets.connect(URL, additional_headers={"Authorization": f"Bearer {OKEY}"},
                                  max_size=None, open_timeout=20) as ws:
        tr = {"model": "gpt-4o-transcribe"}
        if line["n"] != 19:
            tr["language"] = "da"
        await ws.send(json.dumps({"type": "session.update", "session": {
            "type": "realtime", "instructions": INSTRUCTIONS, "output_modalities": ["text"],
            "audio": {"input": {"format": {"type": "audio/pcm", "rate": RATE}, "transcription": tr,
                                "turn_detection": {"type": "server_vad", "threshold": 0.5,
                                                   "prefix_padding_ms": 300, "silence_duration_ms": 500}}}}}))
        started = asyncio.Event()
        queue = asyncio.Queue()

        async def reader():
            spoken = 0  # characters of st["said"] already sent to the voice
            try:
                async for raw in ws:
                    ev = json.loads(raw)
                    t = ev.get("type", "?")
                    if t == "session.updated":
                        started.set()
                    elif t == "response.output_text.delta":
                        if st["t_text"] is None:
                            st["t_text"] = time.monotonic()
                        st["said"] += ev.get("delta", "")
                        if spoken == 0:  # send the first full sentence as soon as it exists
                            m = BOUNDARY.search(st["said"])
                            if m:
                                await queue.put(st["said"][:m.start()])
                                spoken = m.end()
                    elif t == "conversation.item.input_audio_transcription.completed":
                        st["heard"] += ev.get("transcript", "")
                    elif t == "response.done":
                        if (ev.get("response") or {}).get("status") != "completed" and spoken == 0:
                            # the caller paused and went on: the first reply was cancelled, wait for the real one
                            st["restarts"] = st.get("restarts", 0) + 1
                            st["said"] = ""
                            continue
                        st["usage"] = (ev.get("response") or {}).get("usage")
                        rest = st["said"][spoken:].strip()
                        if rest:
                            await queue.put(rest)
                        await queue.put(None)
                        st["done"] = True
                    elif t == "error":
                        st["errors"].append(ev.get("error") or ev)
                        started.set()
                        await queue.put(None)
            except websockets.ConnectionClosed:
                await queue.put(None)

        async def voice_worker():
            while True:
                text = await queue.get()
                if text is None:
                    return
                st["pieces"] += 1
                try:
                    await asyncio.to_thread(speak, text, voice, st)
                except Exception as e:
                    st["errors"].append({"tts": repr(e)[:300]})

        rtask = asyncio.create_task(reader())
        vtask = asyncio.create_task(voice_worker())
        await asyncio.wait_for(started.wait(), 20)

        async def send_paced(chunks, t0):
            for i, c in enumerate(chunks):
                await ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": c}))
                delay = t0 + (i + 1) * 0.02 - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)

        await send_paced([SILENCE] * 40, time.monotonic())
        await send_paced(clip_chunks(line["n"]), time.monotonic())
        st["t_end"] = time.monotonic()
        while not vtask.done() and time.monotonic() - st["t_end"] < 60:
            await send_paced([SILENCE] * 10, time.monotonic())
        await asyncio.sleep(1.5)  # let the input transcript arrive
        rtask.cancel()
        vtask.cancel()
    return st


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lines", default="")
    ap.add_argument("--run", default="1")
    ap.add_argument("--voice", default="teddy", choices=list(VOICES))
    a = ap.parse_args()
    lines = json.load(open(HERE / "lines.json", encoding="utf-8"))
    if a.lines:
        want = {int(x) for x in a.lines.split(",")}
        lines = [l for l in lines if l["n"] in want]
    tag = f"eleven-run{a.run}"
    outdir = HERE / "clips" / tag
    outdir.mkdir(parents=True, exist_ok=True)
    resfile = HERE / "runs" / f"{tag}.json"
    results = json.load(open(resfile)) if resfile.exists() else {}
    for l in lines:
        try:
            st = await one_call(l, a.voice)
        except Exception as e:
            results[str(l["n"])] = {"n": l["n"], "error": repr(e)}
            print(l["n"], "FAILED", repr(e)[:200])
            continue
        ms = round((st["t_first"] - st["t_end"]) * 1000) if st["t_first"] else None
        text_ms = round((st["t_text"] - st["t_end"]) * 1000) if st["t_text"] else None
        if st["audio"]:
            pcm = bytes(st["audio"][: len(st["audio"]) // 2 * 2])
            w = wave.open(str(outdir / f"{l['n']:02d}.wav"), "wb")
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm); w.close()
        results[str(l["n"])] = {"n": l["n"], "group": l["g"], "line": l["text"], "key": l["key"],
                                "heard": st["heard"].strip(), "said": st["said"].strip(),
                                "first_sound_ms": ms, "first_text_ms": text_ms,
                                "reply_seconds": round(len(st["audio"]) / 2 / RATE, 1), "voice": a.voice,
                                "tts_model": TTS_MODEL, "tts_chars": st["chars"], "tts_pieces": st["pieces"],
                                "usage": st["usage"], "errors": st["errors"], "restarts": st.get("restarts", 0)}
        json.dump(results, open(resfile, "w"), ensure_ascii=False, indent=1)
        print(f"{l['n']:2d} sound {ms} ms (text {text_ms} ms) | heard: {st['heard'].strip()[:80]}\n     said: {st['said'].strip()[:300]}")
        if st["errors"]:
            print("     ERRORS:", json.dumps(st["errors"], ensure_ascii=False)[:400])
    print("saved", resfile)


asyncio.run(main())
