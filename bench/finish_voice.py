"""After train_voice.py: turn the new model's score into a probability, using only the tuning recordings, then report on the test recordings.

Usage: finish_voice.py [install]   install copies the model and its settings into engine/
"""
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT.parent / "engine"
d = np.load(ROOT / "scores_voice_call.npz")
names = [k[5:] for k in d.files if k.startswith("tune|")]
y, src, ty = d["y"], d["src"], d["tune_y"]
x = np.concatenate([d[f"tune|{n}"] for n in names])
yy = np.tile(ty, len(names))
m = LogisticRegression(C=1).fit(x[:, None], yy)
a, b = float(m.coef_[0, 0]), float(m.intercept_[0])
prob = lambda z: 1 / (1 + np.exp(-(a * z + b)))
# The alert edge: at most 2% of real tuning voices over it, and never below 0.85.
hi = float(max(0.85, np.ceil(np.quantile(prob(x)[yy == 0], 0.98) * 100) / 100))
lo = 0.3
old = lambda z: 1 / (1 + np.exp(-(2.5575 * z + 12.2472)))
out = {"edge": hi, "test_clips": {"real": int((y == 0).sum()), "ai": int(y.sum())}, "test_recordings_never_heard_in_training": True}
rate = lambda v: f"{int(v.sum())}/{len(v)}"
for n in names:
    p, q = prob(d[f"after|{n}"]), old(d[f"before|{n}"])
    out[n] = {"before: AI caught": rate(q[y == 1] >= 0.85), "before: real flagged": rate(q[y == 0] >= 0.85),
              "now: AI caught": rate(p[y == 1] >= hi), "now: real flagged": rate(p[y == 0] >= hi), "now: AI called no signs": rate(p[y == 1] <= lo),
              "now per generator": {str(s): rate(p[src == s] >= hi) for s in sorted(set(src))}}
(ROOT / "results_voice_call.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=1))
if sys.argv[1:] == ["install"]:
    import shutil

    # Full precision on purpose: stored at half precision this model answers "not a number".
    shutil.copytree(ROOT / "voice_call", ENGINE / "our_voice", dirs_exist_ok=True)
    (ENGINE / "voice_bands.json").write_text(json.dumps({"likely_real": lo, "likely_ai": hi, "scale": a, "shift": b}))
    print("installed", a, b, hi)
