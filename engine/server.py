"""Reality Check engine. Runs on the laptop; the phone app and the Chrome extension send it images.

    python engine/server.py          only this computer (and a phone connected by USB) can reach it
    python engine/server.py --lan    also phones on the same Wi-Fi/hotspot, with a pairing code

Images are scored in memory and never written to disk.
"""
import argparse
import hmac
import io
import json
import secrets
import socket
import time
from contextlib import asynccontextmanager
from pathlib import Path

import offline  # noqa: F401  must come before the model libraries
import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
import numpy as np
from PIL import Image, ImageOps

from credentials import read_credentials
from deep import deep_check, ready
from detectors import PairDetector
from text import TextDetector
from voice import RATE, VoiceDetector

Image.MAX_IMAGE_PIXELS = 60_000_000
HERE = Path(__file__).resolve().parent
# Band edges live in one file so the phone, the extension and the tests agree.
BANDS = json.loads((HERE / "bands.json").read_text())
MIN_SIDE = 96
MAX_BYTES = 25_000_000
state = {"detector": None, "voice": None, "text": None, "token": None}


def band(p, mixed=False):
    if mixed:
        return "mixed"
    if p >= BANDS["likely_ai"]:
        return "likely_ai"
    if p <= BANDS["likely_real"]:
        return "likely_real"
    return "unverified"


@asynccontextmanager
async def lifespan(_):
    det = PairDetector()
    det.score([Image.new("RGB", (640, 640), "gray")])  # warm up, so the first real scan is fast
    state["detector"] = det
    voice = VoiceDetector()
    voice.score(np.zeros(RATE * 4, np.float32))
    state["voice"] = voice
    text = TextDetector()
    text.score("warm up " * 60)
    state["text"] = text
    print("\n  Ready. The phone app and the browser extension can connect now.\n", flush=True)
    yield


app = FastAPI(title="Reality Check engine", lifespan=lifespan)


@app.middleware("http")
async def pairing(request: Request, call_next):
    """Requests from this computer or over USB are trusted; anything from the network needs the pairing code."""
    if request.client.host not in ("127.0.0.1", "::1"):
        given = request.headers.get("x-pairing-code", "")
        if not state["token"] or not hmac.compare_digest(given.encode(), state["token"].encode()):
            return JSONResponse({"error": "wrong pairing code"}, status_code=401)
    elif not request.headers.get("origin", "chrome-extension://").startswith("chrome-extension://"):  # also "null", a hidden frame
        return JSONResponse({"error": "web pages may not call the engine"}, status_code=403)
    return await call_next(request)


@app.get("/health")
def health():
    det = state["detector"]
    return {"ok": True, "model": det.name, "device": det.device, "bands": BANDS, "deep": ready()}


def is_blank(img):
    """One flat colour: a black video frame or an empty banner. The models answer "99% AI" to those."""
    low, high = np.percentile(np.asarray(img.resize((128, 128))), (2, 98), axis=(0, 1))
    if float((high - low).max()) < 8:
        return True
    # A logo or a line of text on one flat colour is a title card, not a picture. The models called those AI too.
    small = np.asarray(img.resize((128, 128))).reshape(-1, 3) // 12
    return np.unique(small, axis=0, return_counts=True)[1].max() > 0.85 * len(small)


def analyse(blobs, source):
    """source='file': original bytes, so credentials are readable. source='screen': pixels copied off a display. 'video': one frame of a video on a display."""
    out, todo, imgs = [], [], []
    for data, mime in blobs:
        r = {"band": "unverified", "p": None, "crops": None, "credentials": None, "reason": None}
        out.append(r)
        if source == "file":
            r["credentials"] = read_credentials(data, mime)
        else:
            r["credentials"] = {
                "found": False,
                "declares": None,
                "signed": False,
                "issuer": None,
                "detail": "Not readable from the screen, only from the original file",
            }
        try:
            img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        except Exception:
            r["reason"] = "Could not open this image"
            continue
        if min(img.size) < MIN_SIDE:
            r["reason"] = "Too small to judge"
            continue
        if max(img.size) > 6 * min(img.size):
            r["reason"] = "Too narrow to judge"
            continue
        if is_blank(img):
            r["reason"] = "Nothing in this picture to judge"
            continue
        todo.append(r)
        imgs.append(img)
    if imgs and source == "video":
        for r, s in zip(todo, state["detector"].score_video(imgs)):
            r.update(p=round(s["p"], 4), known=s["known"], band="known_fake" if s["known"] else "likely_ai" if s["p"] >= BANDS["video_likely_ai"] else "unverified")
    elif imgs:
        for r, s in zip(todo, state["detector"].score(imgs)):
            r.update({k: round(s[k], 4) for k in ("p", "big", "ours", "ours_big")})
            r.update(crops=[round(c, 4) for c in s["crops"]], ai_part=round(s["ai_part"], 2), known=s["known"], band=band(s["p"], s["mixed"]))
            if s["known"]:
                r["band"] = "known_fake"
    for r in out:  # a declaration in the file outranks the scan
        if r["credentials"]["declares"] == "ai" and r["band"] != "known_fake":
            r["band"] = "ai_declared"
        elif r["credentials"]["declares"] == "camera" and r["band"] not in ("likely_ai", "mixed", "known_fake"):
            r["band"] = "camera_signed"
    return out


@app.post("/scan")
async def scan(files: list[UploadFile] = File(...), source: str = Form("file")):
    if len(files) > 8:
        raise HTTPException(413, "at most 8 images per request")
    blobs = []
    for f in files:
        data = await f.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "image too large")
        blobs.append((data, f.content_type or "image/jpeg"))
    t = time.perf_counter()
    results = await run_in_threadpool(analyse, blobs, source)
    return {"results": results, "ms": round((time.perf_counter() - t) * 1000), "engine": state["detector"].name}


@app.post("/deep")
async def deep(files: list[UploadFile] = File(...)):
    """Only after a tap on Deep check in the app: passes one to three pictures on to Sightengine, an outside company."""
    if len(files) > 3:
        raise HTTPException(413, "at most 3 pictures")
    blobs = [await f.read(MAX_BYTES + 1) for f in files]
    if any(len(b) > MAX_BYTES for b in blobs):
        raise HTTPException(413, "image too large")
    return await run_in_threadpool(deep_check, blobs)


async def debug(request: Request):
    """Only with --testlog and the test build of the app (tools/testlog): writes down what TikTok's screen says."""
    raw = await request.body()
    with open(HERE / "tiktok-debug.log", "ab") as f:
        f.write(time.strftime("%H:%M:%S ").encode() + raw[:200_000] + b"\n")
    return {}


@app.post("/scan-audio")
async def scan_audio(request: Request):
    """Body: raw 16-bit mono sound at 16 kHz, 2 to 20 seconds."""
    raw = bytearray()
    async for part in request.stream():
        raw += part
        if len(raw) > RATE * 2 * 20:
            raise HTTPException(413, "at most 20 seconds")
    wav = np.frombuffer(bytes(raw[: len(raw) // 2 * 2]), "<i2").astype(np.float32) / 32768
    if len(wav) < RATE * 2:
        raise HTTPException(400, "at least 2 seconds")
    t = time.perf_counter()
    r = await run_in_threadpool(state["voice"].judge, wav)
    return {**r, "ms": round((time.perf_counter() - t) * 1000), "engine": state["voice"].name}


@app.post("/scan-text")
async def scan_text(request: Request):
    """Body: plain UTF-8 text the person selected."""
    raw = bytearray()
    async for part in request.stream():
        raw += part
        if len(raw) > 60_000:
            raise HTTPException(413, "text too long")
    t = time.perf_counter()
    r = await run_in_threadpool(state["text"].judge, bytes(raw).decode("utf-8", "replace"))
    return {**r, "ms": round((time.perf_counter() - t) * 1000), "engine": state["text"].name}


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # sends nothing, only picks the outgoing network card
        return s.getsockname()[0]
    finally:
        s.close()


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--lan", action="store_true")
    a.add_argument("--port", type=int, default=8756)
    a.add_argument("--testlog", action="store_true")
    a = a.parse_args()
    if a.lan:
        # Kept in a file, so a phone that was paired once stays paired after a restart. Delete the file for a new code.
        code = HERE / "pairing.txt"
        if not code.exists() or len(code.read_text().strip()) != 8:
            code.write_text(f"{secrets.randbelow(10**8):08d}")
        state["token"] = code.read_text().strip()
        print(f"\n  Phone address:  {lan_ip()}:{a.port}\n  Pairing code:   {state['token']}\n", flush=True)
    if a.testlog:
        app.post("/debug")(debug)
    uvicorn.run(app, host="0.0.0.0" if a.lan else "127.0.0.1", port=a.port, log_level="warning")
