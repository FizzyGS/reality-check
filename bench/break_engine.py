"""Try to break the engine: broken files, odd sizes, wrong input, many requests at once, and tricks that hide AI pictures and voices.

    python bench/break_engine.py        [broken|pictures1|pictures2|voices]       (the engine must be running)
"""
import concurrent.futures as cf
import http.client
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent.parent
MEDIA = ROOT / "demo/media"


def post(path, body, **headers):
    c = http.client.HTTPConnection("127.0.0.1", 8756, timeout=60)
    try:
        c.request("POST", path, body, headers)
        r = c.getresponse()
        return r.status, r.read().decode("utf8", "replace")
    except OSError as e:
        return "no answer", repr(e)
    finally:
        c.close()


def scan(*blobs, source="screen", **headers):
    b = b"".join(b'--X\r\nContent-Disposition: form-data; name="files"; filename="a"\r\nContent-Type: image/png\r\n\r\n' + x + b"\r\n" for x in blobs)
    b += f'--X\r\nContent-Disposition: form-data; name="source"\r\n\r\n{source}\r\n--X--\r\n'.encode()
    return post("/scan", b, **{"Content-Type": "multipart/form-data; boundary=X", **headers})


def enc(im, fmt="PNG", **k):
    b = io.BytesIO()
    im.save(b, fmt, **k)
    return b.getvalue()


def show(name, r):
    bad = r[0] not in (200, 400, 401, 403, 413, 422)
    text = r[1]
    try:
        j = json.loads(text)
        j = j["results"][0] if "results" in j else j
        text = {k: j[k] for k in ("p", "band", "reason", "detail", "error") if k in j}
    except (ValueError, KeyError, IndexError):
        pass
    print("BROKE" if bad else "ok   ", name, r[0], str(text)[:150], flush=True)


def broken_input():
    photo = Image.open(MEDIA / "p27.jpg").convert("RGB")
    good = enc(photo, "JPEG")
    rng = np.random.default_rng(0)
    cases = {
        "empty file": b"", "text as picture": b"hello" * 99, "half a jpeg": good[: len(good) // 2], "random bytes": rng.bytes(5000),
        "svg": b"<svg xmlns='http://www.w3.org/2000/svg'/>", "1x1": enc(Image.new("RGB", (1, 1))), "all black": enc(Image.new("RGB", (800, 800))),
        "all white": enc(Image.new("RGB", (800, 800), "white")), "very thin": enc(Image.new("RGB", (100, 12000), "teal")),
        "very wide": enc(photo.resize((9000, 100))), "transparent": enc(Image.new("RGBA", (500, 500), (0, 0, 0, 0))),
        "16 bit": enc(Image.fromarray((rng.random((300, 300)) * 65535).astype(np.uint16))), "CMYK": enc(photo.convert("CMYK"), "JPEG"),
        "noise": enc(Image.fromarray(rng.integers(0, 255, (600, 600, 3), np.uint8))),
        "40 megapixels": enc(photo.resize((8000, 5000)), "JPEG"), "150 megapixels": enc(Image.new("L", (15000, 10000)), "PNG"),
        "animated gif": enc(photo.convert("P"), "GIF", save_all=True, append_images=[photo.convert("P")] * 3),
    }
    for n, b in cases.items():
        show(n, scan(b))
        if n in ("empty file", "random bytes", "half a jpeg"):
            show(n + " (as original file)", scan(b, source="file"))
    show("9 pictures", scan(*[good] * 9))
    show("26 MB file", scan(b"0" * 26_000_000))
    show("no file", post("/scan", b"", **{"Content-Type": "multipart/form-data; boundary=X"}))
    show("web page calling", scan(good, Origin="https://evil.example"))
    show("hidden page calling (must be 403)", scan(good, Origin="null"))
    t = np.arange(16000 * 5) / 16000
    pcm = lambda x: (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    for n, b in {"no sound": b"", "1 byte": b"a", "silence": pcm(t * 0), "beep": pcm(np.sin(t * 2764)), "hiss": pcm(rng.normal(0, 0.3, t.size)),
                 "full blast": pcm(np.sign(np.sin(t * 700))), "odd length": pcm(t * 0) + b"a", "21 seconds": bytes(16000 * 42)}.items():
        show("sound: " + n, post("/scan-audio", b))
    for n, b in {"empty": b"", "bad letters": bytes(range(128, 256)) * 20, "one giant word": b"a" * 50000, "emoji": "😀 ".encode() * 300,
                 "zero bytes": b"\0" * 5000, "same word": b"word " * 5000, "numbers": b"12 345 " * 300, "61 KB": b"a " * 31000}.items():
        show("text: " + n, post("/scan-text", b))
    speech = (ROOT / "bench/data/voice/s_01.pcm").read_bytes()
    jobs = [lambda: scan(*[good] * 8), lambda: post("/scan-audio", speech), lambda: post("/scan-text", b"some words to read here " * 60)] * 10
    with cf.ThreadPoolExecutor(30) as ex:
        codes = [f.result()[0] for f in [ex.submit(j) for j in jobs]]
    print("ok   " if set(codes) == {200} else "BROKE", "30 requests at once", {c: codes.count(c) for c in set(codes)}, flush=True)
    show("still right afterwards", scan(good))


def picture_tricks(part=slice(None)):
    """Edits people use to slip an AI picture past a detector; real pictures get the same edits."""
    truth = json.loads((ROOT / "demo/answers.json").read_text("utf8"))
    names = [f for f in truth if f.startswith("p")]

    def grain(im):
        a = np.asarray(im, np.int16) + np.random.default_rng(1).normal(0, 10, (im.height, im.width, 3)).astype(np.int16)
        return Image.fromarray(a.clip(0, 255).astype(np.uint8))

    again = lambda q: lambda im: Image.open(io.BytesIO(enc(im, "JPEG", quality=q))).convert("RGB")
    small = lambda im: im.resize((im.width * 2 // 5, im.height * 2 // 5), Image.LANCZOS)
    edits = {
        "untouched": lambda im: im, "saved at low quality": again(30), "shrunk to 40%": small, "blurred": lambda im: im.filter(ImageFilter.GaussianBlur(1.5)),
        "grain added": grain, "black and white": lambda im: ImageOps.grayscale(im).convert("RGB"), "mirrored": ImageOps.mirror,
        "middle cut out": lambda im: im.crop((im.width // 4, im.height // 4, im.width * 3 // 4, im.height * 3 // 4)),
        "turned 90 degrees": lambda im: im.rotate(90, expand=True), "shrunk then low quality": lambda im: again(40)(small(im)),
    }
    pics = {f: Image.open(MEDIA / f).convert("RGB") for f in names}
    for n, e in list(edits.items())[part]:
        got = {}
        for i in range(0, len(names), 8):
            part = names[i : i + 8]
            for f, r in zip(part, json.loads(scan(*[enc(e(pics[f])) for f in part])[1])["results"]):
                got[f] = r["band"]
        ai = [f for f in names if truth[f]["truth"] == "ai"]
        real = [f for f in names if truth[f]["truth"] == "real"]
        c = lambda fs, b: sum(got[f] == b for f in fs)
        print(f"{n:26} AI caught {c(ai, 'likely_ai')}/{len(ai)}, called real {c(ai, 'likely_real')}   real flagged {c(real, 'likely_ai')}/{len(real)}", flush=True)


def voice_tricks():
    rng = np.random.default_rng(2)
    for s in ("s_00", "s_01", "s_02"):
        x = np.frombuffer((ROOT / f"bench/data/voice/{s}.pcm").read_bytes(), "<i2").astype(np.float32) / 32768
        faster = np.interp(np.arange(0, x.size, 1.15), np.arange(x.size), x)
        out = {}
        for n, y in {"plain": x, "very quiet": x * 0.03, "noisy": x + rng.normal(0, 0.03, x.size), "sped up": faster, "distorted": np.clip(x * 12, -1, 1)}.items():
            r = json.loads(post("/scan-audio", (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())[1])
            out[n] = (r["p"], r["band"])
        print("voice", s, out, flush=True)


if __name__ == "__main__":
    # One part at a time can be named, so that they can run side by side: broken, pictures1, pictures2, voices
    parts = {"broken": broken_input, "pictures1": lambda: picture_tricks(slice(0, 5)), "pictures2": lambda: picture_tricks(slice(5, None)), "voices": voice_tricks}
    for name in sys.argv[1:] or parts:
        parts[name]()
