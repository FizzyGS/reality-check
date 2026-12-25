"""Add videos and voice clips to the demo feed. Voice posts share one real cover photo, so only the voice differs."""
import io
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf

ROOT = Path(__file__).resolve().parent
DEMO = ROOT.parent / "demo"
truth = {k: v for k, v in json.loads((DEMO / "answers.json").read_text()).items() if k[0] == "p"}
for n in ("ai_sora2_0", "ai_sora2_1", "ai_sora2_7", "ai_veo3_2"):
    out = f"v_{len([k for k in truth if k.startswith('v_')]):02d}.mp4"
    shutil.copy(ROOT / f"data/video/{n}.mp4", DEMO / "media" / out)
    truth[out] = {"truth": "ai", "source": n}

rows = [r for f in ("v0", "v1") for r in pq.read_table(ROOT / f"data/voice/{f}.parquet").to_pylist()]
want = {"real": lambda r: not r["label"], "luvvoice": lambda r: r["audio"]["path"].startswith("lv_"), "elevenlabs": lambda r: r["audio"]["path"].startswith("el_")}
for k, (name, test) in enumerate(want.items()):
    parts, total = [], 0
    for r in filter(test, rows):
        wav, sr = sf.read(io.BytesIO(r["audio"]["bytes"]), dtype="float32")
        wav = wav.mean(1) if wav.ndim == 2 else wav
        if parts and sr != parts[0][1]:
            continue
        parts.append((wav, sr))
        total += len(wav) / sr
        if total > 14:
            break
    with tempfile.TemporaryDirectory() as d:
        sf.write(f"{d}/a.wav", np.concatenate([w for w, _ in parts]), parts[0][1])
        out = f"s_{k:02d}.mp4"
        # Same real photo as the cover of every voice post, so only the voice differs.
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "10", "-i", str(DEMO / "media/p27.jpg"),
                        "-i", f"{d}/a.wav", "-vf", "scale=1080:-2,format=yuv420p", "-c:v", "libx264", "-crf", "12", "-tune", "stillimage",
                        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(DEMO / "media" / out)], check=True)
    truth[out] = {"truth": "real voice" if name == "real" else "ai voice", "source": name}
(DEMO / "answers.json").write_text(json.dumps(truth, indent=1))
print({k: v["truth"] for k, v in truth.items() if k[0] in "vs"})
