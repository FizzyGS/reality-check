"""Turn the raw voice score into an honest probability. Fitted on half of the clips, reported on the other half."""
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parent
d = np.load(ROOT / "scores_voice.npz")
y, src = d["y"], d["src"]
raw = np.clip(d["p"], 1e-5, 1 - 1e-5)
x = np.log(raw / (1 - raw))
half = np.random.default_rng(11).permutation(len(y)) < len(y) // 2
m = LogisticRegression(C=10).fit(x[half, None], y[half])
a, b = float(m.coef_[0, 0]), float(m.intercept_[0])
p = 1 / (1 + np.exp(-(a * x + b)))
t = ~half
out = {"clips_tested": int(t.sum())}
for lo, hi in ((0.3, 0.8), (0.3, 0.85), (0.3, 0.9)):
    f, r = p[t & (y == 1)], p[t & (y == 0)]
    out[f"bands {lo}/{hi}"] = {
        "fake: AI/unsure/real": [round((f >= hi).mean(), 3), round(((f > lo) & (f < hi)).mean(), 3), round((f <= lo).mean(), 3)],
        "real: AI/unsure/real": [round((r >= hi).mean(), 3), round(((r > lo) & (r < hi)).mean(), 3), round((r <= lo).mean(), 3)],
    }
out["called AI per generator (0.85)"] = {s: f"{(p[t & (src == s)] >= 0.85).sum()}/{(t & (src == s)).sum()}" for s in sorted(set(src))}
(ROOT / "results_voice_calibrated.json").write_text(json.dumps(out, indent=2, default=float))
(ROOT.parent / "engine/voice_bands.json").write_text(json.dumps({"likely_real": 0.3, "likely_ai": 0.85, "scale": a, "shift": b}))
print(json.dumps(out, indent=1, default=float), a, b)
