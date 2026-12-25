"""Score the voice model on 2 x 200 clips it never trained on: real speakers against six commercial voice generators."""
import collections
import io
import json
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf
import soxr
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
from voice import RATE, VoiceDetector

rows = [r for f in ("v0", "v1") for r in pq.read_table(ROOT / f"data/voice/{f}.parquet").to_pylist()]
rng = np.random.default_rng(5)
pick = [r for lab in (0, 1) for r in rng.permutation([r for r in rows if r["label"] == lab])[:200]]
det = VoiceDetector()
y, p, src = [], [], []
for r in pick:
    wav, sr = sf.read(io.BytesIO(r["audio"]["bytes"]), dtype="float32")
    if wav.ndim == 2:
        wav = wav.mean(1)
    if sr != RATE:
        wav = soxr.resample(wav, sr, RATE)
    y.append(r["label"])
    p.append(det.score(wav, calibrated=False))
    src.append("real" if not r["label"] else Path(r["audio"]["path"]).name[:2])
y, p, src = np.array(y), np.array(p), np.array(src)
np.savez(ROOT / "scores_voice.npz", y=y, p=p, src=src)
out = {"clips": len(y), "auc": round(roc_auc_score(y, p), 4)}
for t in (0.01, 0.05, 0.2, 0.5, 0.8):
    out[f"at {t}"] = {"fake_caught": round((p[y == 1] >= t).mean(), 3), "real_flagged": round((p[y == 0] >= t).mean(), 3)}
out["caught_per_generator_at_0.5"] = {s: round((p[src == s] >= 0.5).mean(), 2) for s in sorted(set(src))}
out["real_quantiles"] = np.quantile(p[y == 0], [0.5, 0.9, 0.95, 0.99]).round(4).tolist()
(ROOT / "results_voice.json").write_text(json.dumps(out, indent=2, default=float))
print(json.dumps(out, indent=1, default=float))
