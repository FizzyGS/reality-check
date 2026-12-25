"""Does the laptop do better when it asks both models? Weights are fitted on half of the pictures and tested on the other half."""
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parent
phone = sys.argv[1] if len(sys.argv) > 1 else "phone_vit2"
a = np.load(ROOT / "scores_smaug_reddit_test0.npz")
b = np.load(ROOT / f"scores_{phone}_reddit_test0.npz")
assert (a["ids"] == b["ids"]).all()
y, kind = a["y"], a["kind"]


def lo(p):
    p = np.clip(p, 1e-3, 1 - 1e-3)
    return np.log(p / (1 - p))


half = np.random.default_rng(3).permutation(len(y)) < len(y) // 2
# Original files and feed copies are fitted together: the laptop gets both kinds.
X = np.concatenate([np.stack([lo(a[v]), lo(b[v])], 1) for v in ("orig", "feed")])
Y, H = np.tile(y, 2), np.tile(half, 2)
m = LogisticRegression(class_weight="balanced").fit(X[H], Y[H])
w, c = m.coef_[0], float(m.intercept_[0])
print("weights big %.3f ours %.3f shift %.3f" % (w[0], w[1], c))
for v in ("orig", "feed"):
    both = 1 / (1 + np.exp(-(w[0] * lo(a[v]) + w[1] * lo(b[v]) + c)))
    for name, p in (("big", a[v]), ("ours", b[v]), ("both", both)):
        t = ~half
        cut = lambda q, lab, h: round(float((q[t & (y == lab)] >= h).mean()), 3)
        print(f"{v} {name:5} AUC {roc_auc_score(y[t], p[t]):.4f} | caught/false at .8 {cut(p, 1, .8)}/{cut(p, 0, .8)}  .9 {cut(p, 1, .9)}/{cut(p, 0, .9)}"
              f" | real video false .9 {(p[t & (y == 0) & (kind == 'video')] >= .9).mean():.3f} | AI called real(.2) {(p[t & (y == 1)] <= .2).mean():.3f} real called real {(p[t & (y == 0)] <= .2).mean():.3f}")
(ROOT / "combine.json").write_text(json.dumps({"big": float(w[0]), "ours": float(w[1]), "shift": c}))
