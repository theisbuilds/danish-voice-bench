"""Make the 20 caller clips with ElevenLabs Danish voices (eleven_v4), as 24 kHz mono PCM16 wav.
Usage: python3 make_callers.py   (reads ELEVENLABS_API_KEY from the environment)"""
import json, os, subprocess, sys, urllib.request, pathlib
HERE = pathlib.Path(__file__).parent
VOICES = {"teddy": "EU14UTtflRFtOAuWCuVe", "isabella": "gIfqD5jrnhkFu8ENVbXC",
          "mathias": "ygiXC2Oa1BiHksD3WkJZ", "soren": "xj6X4BCUsv9oxohm1E8o"}
key = os.environ["ELEVENLABS_API_KEY"]
chars = 0
for l in json.load(open(HERE / "lines.json", encoding="utf-8")):
    out = HERE / "callers" / f"{l['n']:02d}.wav"
    if out.exists():
        continue
    body = json.dumps({"text": l["text"], "model_id": "eleven_v4"}).encode()
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{VOICES[l['voice']]}?output_format=mp3_44100_128",
        data=body, headers={"xi-api-key": key, "Content-Type": "application/json"})
    mp3 = HERE / "callers" / f"{l['n']:02d}.mp3"
    try:
        mp3.write_bytes(urllib.request.urlopen(req, timeout=120).read())
    except urllib.error.HTTPError as e:
        sys.exit(f"line {l['n']}: HTTP {e.code} {e.read()[:300]}")
    af = "aresample=24000"
    if l.get("fx") == "badline":  # low, fast, phone band
        af = "atempo=1.12,highpass=f=300,lowpass=f=3400,volume=0.45,aresample=24000"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-af", af,
                    "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(out)], check=True)
    chars += len(l["text"])
    print(l["n"], l["voice"], out.name)
print("characters sent:", chars)
