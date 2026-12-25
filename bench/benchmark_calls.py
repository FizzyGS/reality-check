"""The same voice clips after a phone call: narrow band + call codec, and the same played through a loudspeaker into a microphone.

The loudspeaker is simulated (room echo, small-speaker filter, background noise); it is not a recording of a real phone.
"""
import io
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf
import soxr
from scipy.signal import butter, fftconvolve, sosfilt
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
from voice import BANDS, RATE, VoiceDetector

RNG = np.random.default_rng(3)


def codec(wav, args_out, fmt):
    raw = (np.clip(wav, -1, 1) * 32767).astype("<i2").tobytes()
    base = ["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-"]
    enc = subprocess.run([*base, *args_out, "-f", fmt, "-"], input=raw, capture_output=True, check=True).stdout
    dec = subprocess.run(["ffmpeg", "-v", "error", "-f", fmt, "-i", "-", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-"], input=enc, capture_output=True, check=True).stdout
    return np.frombuffer(dec, "<i2").astype(np.float32) / 32768


def speaker(wav):
    sos = butter(2, [350, 7000], "bandpass", fs=RATE, output="sos")
    t = np.arange(int(0.25 * RATE)) / RATE
    room = RNG.normal(size=len(t)) * np.exp(-t / 0.05) * 0.04
    room[0] = 1
    out = fftconvolve(sosfilt(sos, wav), room)[: len(wav)]
    noise = RNG.normal(size=len(out)) * np.sqrt((out**2).mean()) * 10 ** (-25 / 20)
    return ((out + noise) * 0.5).astype(np.float32)


rows = [r for f in ("v0", "v1") for r in pq.read_table(ROOT / f"data/voice/{f}.parquet").to_pylist()]
rng = np.random.default_rng(5)
pick = [r for lab in (0, 1) for r in rng.permutation([r for r in rows if r["label"] == lab])[:200]]
half = np.random.default_rng(11).permutation(len(pick)) < len(pick) // 2
test = [r for r, h in zip(pick, half) if not h]  # the clips the calibration never saw
det = VoiceDetector()
kinds = {
    "clean": lambda w: w,
    "internet call": lambda w: codec(w, ["-c:a", "libopus", "-b:a", "20k", "-application", "voip"], "ogg"),
    "phone call (8 kHz)": lambda w: codec(w, ["-ar", "8000", "-c:a", "pcm_alaw"], "wav"),
}
kinds["internet call on loudspeaker"] = lambda w: speaker(kinds["internet call"](w))
kinds["phone call on loudspeaker"] = lambda w: speaker(kinds["phone call (8 kHz)"](w))
y = np.array([r["label"] for r in test])


def load(r):
    wav, sr = sf.read(io.BytesIO(r["audio"]["bytes"]), dtype="float32")
    wav = wav.mean(1) if wav.ndim == 2 else wav
    return soxr.resample(wav, sr, RATE)[: RATE * 8]


clips = [load(r) for r in test]
out, keep = {}, {"y": y}
for name, f in kinds.items():
    with ThreadPoolExecutor(8) as pool:
        p = [det.score(w.copy()) for w in pool.map(f, clips)]
    p = np.array(p)
    keep[name] = p
    out[name] = {"auc": round(roc_auc_score(y, p), 3), "AI caught": f"{(p[y == 1] >= BANDS['likely_ai']).sum()}/{(y == 1).sum()}",
                 "real flagged": f"{(p[y == 0] >= BANDS['likely_ai']).sum()}/{(y == 0).sum()}",
                 "real median": round(float(np.median(p[y == 0])), 3), "AI median": round(float(np.median(p[y == 1])), 3)}
    print(name, out[name], flush=True)
np.savez(ROOT / "scores_calls.npz", **{k.replace(" ", "_"): v for k, v in keep.items()})
(ROOT / "results_calls.json").write_text(json.dumps(out, indent=2))
