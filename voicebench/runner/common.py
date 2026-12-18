"""What both pipelines share: keys, endpoints and real-time sending."""
from __future__ import annotations

import asyncio
import json
import os
import pathlib
import time
from dataclasses import dataclass


def load_dotenv(path: pathlib.Path) -> None:
    """Read KEY=value lines from a .env file into the environment. Set variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


@dataclass(frozen=True)
class Endpoints:
    """Where the calls go. The tests point these at local fake servers."""
    openai_ws: str = "wss://api.openai.com"
    openai_http: str = "https://api.openai.com"
    elevenlabs: str = "https://api.elevenlabs.io"

    @classmethod
    def from_env(cls) -> "Endpoints":
        d = cls()
        return cls(openai_ws=os.environ.get("OPENAI_WS_BASE", d.openai_ws),
                   openai_http=os.environ.get("OPENAI_HTTP_BASE", d.openai_http),
                   elevenlabs=os.environ.get("ELEVENLABS_BASE", d.elevenlabs))


@dataclass(frozen=True)
class Keys:
    openai: str
    elevenlabs: str | None = None

    @classmethod
    def from_env(cls, need_elevenlabs: bool) -> "Keys":
        missing = [k for k, needed in (("OPENAI_API_KEY", True), ("ELEVENLABS_API_KEY", need_elevenlabs))
                   if needed and not os.environ.get(k)]
        if missing:
            raise SystemExit(f"Set {' and '.join(missing)} in the environment or in .env (see .env.example).")
        return cls(openai=os.environ["OPENAI_API_KEY"], elevenlabs=os.environ.get("ELEVENLABS_API_KEY"))


async def send_paced(ws, event_type: str, chunks: list[str], t0: float) -> None:
    """Send 20 ms audio chunks at the speed a caller would speak them."""
    for i, chunk in enumerate(chunks):
        await ws.send(json.dumps({"type": event_type, "audio": chunk}))
        delay = t0 + (i + 1) * 0.02 - time.monotonic()
        if delay > 0:
            await asyncio.sleep(delay)
