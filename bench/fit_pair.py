"""Sets how much each of the two models counts, on edited posts and thumbnails as well as on plain pictures, and shows the result.

Usage: python bench/fit_pair.py <folder of our model> <its reddit_test0 scores> [install]
Only rows kept apart for fitting are used to fit; the tables show other rows. The real-site pictures are never fitted on.
"""
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

from benchmark_posts import ROOT, load, lo, ours, table

rows, big = load()
small = ours(sys.argv[1], rows)
a = np.load(ROOT / "scores_smaug_reddit_test0.npz")
b = np.load(ROOT / sys.argv[2])
half = np.random.default_rng(3).permutation(len(a["y"])) < len(a["y"]) // 2
fit = np.array([r[3] == "fit" for r in rows])
X = np.concatenate([np.stack([lo(big), lo(small)], 1)[fit]] + [np.stack([lo(a[v]), lo(b[v])], 1)[half] for v in ("orig", "feed")])
Y = np.concatenate([np.array([r[2] for r in rows])[fit], a["y"][half], a["y"][half]])
m = LogisticRegression(class_weight="balanced").fit(X, Y)
(wb, wo), shift = m.coef_[0], m.intercept_[0]


def pair(x, y, s):
    return 1 / (1 + np.exp(-(wb * lo(x) + wo * lo(y) + s)))


def plain(s, title):
    t = ~half
    for v in ("orig", "feed"):
        p = pair(a[v], b[v], s)[t]
        y = a["y"][t]
        print(f"  plain {v:5} caught {(p[y == 1] >= .8).mean():.3f}  real flagged {(p[y == 0] >= .8).mean():.3f}  AI called real {(p[y == 1] <= .2).mean():.3f}")


print("weights big %.3f ours %.3f shift %.3f" % (wb, wo, shift))
# Then move the scale until at most 3% of the real fitting pictures are called AI: a false alarm costs more trust than a miss.
real = pair(X[:, 0] * 0 + 1 / (1 + np.exp(-X[:, 0])), 1 / (1 + np.exp(-X[:, 1])), 0)[Y == 0]
q = np.quantile(lo(real), 0.97)
strict = float(np.log(0.8 / 0.2) - q)
for name, s in (("as fitted", shift), ("strict", min(strict, shift))):
    table(rows, pair(big, small, s), f"{name}, shift {s:.3f}")
    plain(s, name)
if "install" in sys.argv:
    s = min(strict, shift)
    (ROOT.parent / "engine/combine.json").write_text(json.dumps({"big": float(wb), "ours": float(wo), "shift": float(s)}))
    print("installed weights, shift", s)
