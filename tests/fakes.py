"""Local stand-ins for the voice services, so the runner can be tested without a key.

FakeModel speaks the two websocket protocols the runner uses. It "hears" the
caller by loudness and answers a fixed time after the last loud chunk, like a
model that waits for a pause. FakeVoice stands in for ElevenLabs text to speech.
"""
import array
import asyncio
import base64
import http.server
import json
import math
import threading
import time

from websockets.asyncio.server import serve

from voicebench.audio import RATE, rms

LOUD_PCM = array.array("h", (int(8000 * math.sin(2 * math.pi * 220 * i / RATE))
                             for i in range(RATE // 10))).tobytes()  # 0.1 s tone


class FakeModel:
    """mode: "text" (cascade), "audio" (speech, realtime protocol) or "live" (speech, live protocol)."""

    def __init__(self, mode, reply, heard, delay=0.3, false_start=False):
        self.mode, self.reply, self.heard, self.delay, self.false_start = mode, reply, heard, delay, false_start
        self.session = None
        self.paths = []

    async def __aenter__(self):
        self.server = await serve(self.handler, "127.0.0.1", 0)
        self.url = f"ws://127.0.0.1:{self.server.sockets[0].getsockname()[1]}"
        return self

    async def __aexit__(self, *exc):
        self.server.close()
        await self.server.wait_closed()

    async def handler(self, ws):
        self.paths.append(ws.request.path)
        send = lambda **ev: ws.send(json.dumps(ev))
        last_loud, replied, false_started = None, False, False
        async for raw in ws:
            ev = json.loads(raw)
            t = ev["type"]
            if t == "session.update":
                self.session = ev["session"]
                await send(type="session.updated")
            elif t == "session.start":
                self.session = ev["session"]
                await send(type="session.started")
            elif t == "session.close":
                await send(type="session.closed", usage={"seconds": 3.0})
            elif t.endswith("audio.append") or t.endswith("audio_buffer.append"):
                if rms(base64.b64decode(ev["audio"])) > 250:
                    last_loud = time.monotonic()
                    if self.false_start and not false_started:
                        # the model takes a pause for the end, starts a reply, and drops it
                        false_started = True
                        await send(type="response.created", response={"id": "r0"})
                        await send(type="response.output_text.delta", response_id="r0", delta="Et øjeblik")
                        await send(type="response.done", response={"id": "r0", "status": "cancelled"})
                elif last_loud and not replied and time.monotonic() - last_loud >= self.delay:
                    replied = True
                    await getattr(self, "reply_" + self.mode)(send)

    async def reply_text(self, send):
        await send(type="response.created", response={"id": "r1"})
        for word in self.reply.split(" "):
            await send(type="response.output_text.delta", response_id="r1", delta=word + " ")
        await send(type="conversation.item.input_audio_transcription.completed", transcript=self.heard)
        await send(type="response.done", response={"id": "r1", "status": "completed",
                                                   "usage": {"total_tokens": 100}})

    async def reply_audio(self, send):
        await send(type="response.output_audio_transcript.delta", delta=self.reply)
        for _ in range(3):
            await send(type="response.output_audio.delta", delta=base64.b64encode(LOUD_PCM).decode())
        await send(type="conversation.item.input_audio_transcription.completed", transcript=self.heard)
        await send(type="response.done", response={"usage": {"total_tokens": 100}})

    async def reply_live(self, send):
        await send(type="session.input_transcript.delta", delta=self.heard)
        await send(type="session.output_transcript.delta", delta=self.reply)
        for _ in range(3):
            await send(type="session.output_audio.delta", delta=base64.b64encode(LOUD_PCM).decode())
        # this model keeps sending audio when it has nothing to say
        await send(type="session.output_audio.delta", delta=base64.b64encode(b"\x00" * 4800).decode())


class FakeVoice:
    """Answers POST /v1/text-to-speech/<voice>/stream with 0.1 s of PCM audio."""

    def __init__(self):
        self.requests = []
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append({"path": self.path, "key": self.headers.get("xi-api-key"), **body})
                self.send_response(200)
                self.send_header("Content-Length", str(len(LOUD_PCM)))
                self.end_headers()
                self.wfile.write(LOUD_PCM)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
