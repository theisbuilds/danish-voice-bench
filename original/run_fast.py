"""Danish voice agent test, speed run: the Teddy agent from run_eleven.py with the four speed changes.

  1. shorter wait before answering   (--wait 250, was 500 ms of silence)
  2. the voice starts sooner         (connection to ElevenLabs opened before the caller finishes,
                                      first clause sent instead of the first full sentence)
  3. a smaller thinking model        (--brain gpt-realtime-2.1-mini, was gpt-realtime-2.1)
  4. a faster voice model            (--tts eleven_flash_v2_5, was eleven_v4_turbo)

  python3 run_fast.py [--lines 1,2] [--run 1] [--wait 250] [--brain MODEL] [--tts MODEL] [--tag fast]

Same 20 caller clips, same facts, same voice (Teddy). Two things differ from run_eleven.py in the measuring:
- the silence at the end of each caller clip is cut off, so time to first sound runs from the caller's
  last word (the 18 Nov runs measured from the end of the clip, about 0.2 s later);
- a reply that starts while the caller is still talking is counted (false start, and whether sound came out).
Output: runs/<tag>-run<N>.json, clips/<tag>-run<N>/NN.wav (the final reply).
"""
import argparse, array, asyncio, base64, http.client, json, os, pathlib, re, time, wave
import websockets

HERE = pathlib.Path(__file__).parent
RATE = 24000
CHUNK = 960
SILENCE = base64.b64encode(b"\x00" * CHUNK).decode()
OKEY = os.environ["OPENAI_API_KEY"]
EKEY = os.environ["ELEVENLABS_API_KEY"]
INSTRUCTIONS = (HERE / "facts-da.md").read_text(encoding="utf-8").split("\n", 2)[2].strip()
VOICE = "EU14UTtflRFtOAuWCuVe"  # Teddy
LOUD = 250
# first piece for the voice: a full sentence, or a clause ending in a comma once it is 20+ characters long
SENTENCE = re.compile(r"(?<=[A-Za-zÆØÅæøå]{2}[.!?])\s+(?=[A-ZÆØÅ])")
CLAUSE = re.compile(r"(?<=[a-zæøå]),\s+")


def clip_chunks(n):
    """Caller clip as 20 ms chunks, with the silence after the last word cut off. Returns (chunks, ms cut)."""
    w = wave.open(str(HERE / "callers" / f"{n:02d}.wav"))
    a = array.array("h", w.readframes(w.getnframes()))
    win, last = 240, 0
    for i in range(0, len(a) - win, win):
        seg = a[i:i + win]
        if (sum(x * x for x in seg) / win) ** 0.5 > LOUD:
            last = i + win
    cut = len(a) - last
    pcm = a[:last].tobytes()
    if len(pcm) % CHUNK:
        pcm += b"\x00" * (CHUNK - len(pcm) % CHUNK)
    return [base64.b64encode(pcm[i:i + CHUNK]).decode() for i in range(0, len(pcm), CHUNK)], round(cut / RATE * 1000)


class Voice:
    """ElevenLabs streaming over one kept-open connection."""

    def __init__(self, model):
        self.model = model
        self.conn = None
        self.retries = 0

    def warm(self):
        self.conn = http.client.HTTPSConnection("api.elevenlabs.io", timeout=120)
        self.conn.connect()

    def speak(self, text, g, st):
        body = {"text": text, "model_id": self.model}
        if self.model.endswith("_v2_5"):
            body["language_code"] = "da"
        data = json.dumps(body).encode()
        path = f"/v1/text-to-speech/{VOICE}/stream?output_format=pcm_24000"
        headers = {"xi-api-key": EKEY, "Content-Type": "application/json"}
        for attempt in (0, 1):
            try:
                if self.conn is None:
                    self.warm()
                self.conn.request("POST", path, body=data, headers=headers)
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
        while True:
            b = r.read1(4096)
            if not b:
                break
            if g["t_first"] is None:
                g["t_first"] = time.monotonic()
            g["audio"] += b
        st["chars"] += len(text)


async def one_call(line, a):
    st = {"heard": "", "t_end": None, "errors": [], "chars": 0, "usage": [], "speaking": False, "speech_started": 0}
    gens, order = {}, []
    voice = Voice(a.tts)
    url = f"wss://api.openai.com/v1/realtime?model={a.brain}"
    async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {OKEY}"},
                                  max_size=None, open_timeout=20) as ws:
        tr = {"model": "gpt-4o-transcribe"}
        if line["n"] != 19:
            tr["language"] = "da"
        await ws.send(json.dumps({"type": "session.update", "session": {
            "type": "realtime", "instructions": INSTRUCTIONS, "output_modalities": ["text"],
            "audio": {"input": {"format": {"type": "audio/pcm", "rate": RATE}, "transcription": tr,
                                "turn_detection": {"type": "server_vad", "threshold": 0.5,
                                                   "prefix_padding_ms": 300, "silence_duration_ms": a.wait}}}}}))
        started = asyncio.Event()
        queue = asyncio.Queue()

        async def reader():
            cur = None
            try:
                async for raw in ws:
                    ev = json.loads(raw)
                    t = ev.get("type", "?")
                    now = time.monotonic()
                    if t == "session.updated":
                        started.set()
                    elif t == "input_audio_buffer.speech_started":
                        st["speech_started"] += 1
                    elif t == "response.created":
                        cur = (ev.get("response") or {}).get("id") or f"r{len(order)}"
                        gens[cur] = {"said": "", "spoken": 0, "status": "open", "created": now, "t_text": None,
                                     "t_first": None, "audio": bytearray(), "pieces": 0, "done_t": None,
                                     "early": st["t_end"] is None}
                        order.append(cur)
                    elif t == "response.output_text.delta" and cur:
                        g = gens[ev.get("response_id") or cur]
                        if g["t_text"] is None:
                            g["t_text"] = now
                        g["said"] += ev.get("delta", "")
                        if g["spoken"] == 0:
                            m = SENTENCE.search(g["said"])
                            if not m:
                                m = CLAUSE.search(g["said"], 20)
                            if m:
                                await queue.put((order[-1], g["said"][:m.start() + (1 if g["said"][m.start()] == "," else 0)]))
                                g["spoken"] = m.end()
                    elif t == "conversation.item.input_audio_transcription.completed":
                        st["heard"] += ev.get("transcript", "") + " "
                    elif t == "response.done":
                        r = ev.get("response") or {}
                        g = gens.get(r.get("id") or cur)
                        if g is None:
                            continue
                        g["status"] = r.get("status") or "?"
                        g["done_t"] = now
                        if r.get("usage"):
                            st["usage"].append(r["usage"])
                        if g["status"] == "completed":
                            rest = g["said"][g["spoken"]:].strip()
                            if rest:
                                await queue.put((r.get("id") or cur, rest))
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
        await asyncio.wait_for(started.wait(), 20)
        warm = asyncio.create_task(asyncio.to_thread(voice.warm))  # open the voice connection during the call

        async def send_paced(chunks, t0):
            for i, c in enumerate(chunks):
                await ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": c}))
                delay = t0 + (i + 1) * 0.02 - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)

        chunks, cut_ms = clip_chunks(line["n"])
        await send_paced([SILENCE] * 40, time.monotonic())
        try:
            await warm
        except Exception:
            pass
        await send_paced(chunks, time.monotonic())
        st["t_end"] = time.monotonic()
        final = None
        while time.monotonic() - st["t_end"] < 45 and not st["errors"]:
            await send_paced([SILENCE] * 10, time.monotonic())
            now = time.monotonic()
            if order and gens[order[-1]]["status"] == "completed" and now - gens[order[-1]]["done_t"] > 1.2 \
                    and queue.empty() and not st["speaking"]:
                final = order[-1]
                break
        await asyncio.sleep(1.0)  # let the input transcript arrive
        rtask.cancel()
        vtask.cancel()
    st["cut_ms"] = cut_ms
    st["tts_retries"] = voice.retries
    return st, gens, order, final


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lines", default="")
    ap.add_argument("--run", default="1")
    ap.add_argument("--tag", default="fast")
    ap.add_argument("--wait", type=int, default=250)
    ap.add_argument("--brain", default="gpt-realtime-2.1-mini")
    ap.add_argument("--tts", default="eleven_flash_v2_5")
    a = ap.parse_args()
    lines = json.load(open(HERE / "lines.json", encoding="utf-8"))
    if a.lines:
        want = {int(x) for x in a.lines.split(",")}
        lines = [l for l in lines if l["n"] in want]
    tag = f"{a.tag}-run{a.run}"
    outdir = HERE / "clips" / tag
    outdir.mkdir(parents=True, exist_ok=True)
    resfile = HERE / "runs" / f"{tag}.json"
    results = json.load(open(resfile)) if resfile.exists() else {}
    for l in lines:
        try:
            st, gens, order, final = await one_call(l, a)
        except Exception as e:
            results[str(l["n"])] = {"n": l["n"], "error": repr(e)}
            print(l["n"], "FAILED", repr(e)[:200])
            continue
        g = gens.get(final) or {"said": "", "t_first": None, "t_text": None, "audio": b"", "pieces": 0}
        ms = round((g["t_first"] - st["t_end"]) * 1000) if g["t_first"] else None
        text_ms = round((g["t_text"] - st["t_end"]) * 1000) if g["t_text"] else None
        if g["audio"]:
            pcm = bytes(g["audio"][: len(g["audio"]) // 2 * 2])
            w = wave.open(str(outdir / f"{l['n']:02d}.wav"), "wb")
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm); w.close()
        others = [gens[r] for r in order if r != final]
        results[str(l["n"])] = {
            "n": l["n"], "group": l["g"], "line": l["text"], "key": l["key"],
            "heard": st["heard"].strip(), "said": g["said"].strip(),
            "first_sound_ms": ms, "first_text_ms": text_ms, "clip_tail_cut_ms": st["cut_ms"],
            "reply_seconds": round(len(g["audio"]) / 2 / RATE, 1),
            "false_starts": len(others), "false_starts_with_sound": sum(1 for o in others if o["audio"]),
            "false_start_texts": [o["said"][:200] for o in others if o["said"]],
            "wait_ms": a.wait, "brain": a.brain, "tts_model": a.tts, "tts_chars": st["chars"],
            "tts_pieces": g["pieces"], "tts_retries": st["tts_retries"], "usage": st["usage"], "errors": st["errors"]}
        json.dump(results, open(resfile, "w"), ensure_ascii=False, indent=1)
        r = results[str(l["n"])]
        print(f"{l['n']:2d} sound {ms} ms (text {text_ms} ms) false starts {r['false_starts']}/{r['false_starts_with_sound']} "
              f"| heard: {r['heard'][:80]}\n     said: {r['said'][:300]}")
        if st["errors"]:
            print("     ERRORS:", json.dumps(st["errors"], ensure_ascii=False)[:400])
    print("saved", resfile)


asyncio.run(main())
