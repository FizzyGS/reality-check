"""Choose a blend and its weights on the fitting pictures only, then show the untouched test pictures.

Usage: python bench/pick.py [false alarm target, default 0.04]
"""
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parent
m, s = np.load(ROOT / "data/tests/ready/meta.npz"), np.load(ROOT / "data/tests/blend_scores.npz")
target = float(sys.argv[1]) if len(sys.argv) > 1 else 0.04


def lo(p):
    p = np.clip(p, 1e-3, 1 - 1e-3)
    return np.log(p / (1 - p))


y, g, fit, ry = m["y"], m["group"], m["use"] == "fit", m["ry"]
half = np.random.default_rng(3).permutation(len(ry)) < len(ry) // 2
site = np.isin(g, ["youtube", "google images", "tiktok"])
hand = ~fit & ~site & (g != "edited picture")
print("target false alarms on fitting pictures", target)
print("FIT = used to choose. TEST = never used. all numbers: share called AI")
print(f"{'model':22}|FIT ai caught|TEST yt-AI edit-AI plain-AI feed-AI | yt-real google edit human-made plain feed | weights")
for name in dict.fromkeys(k.split("|")[0] for k in s.files):
    o, a, b = (s[f"{name}|{n}"] for n in ("posts", "orig", "feed"))
    for who in ("laptop", "phone"):
        big = (lambda v: lo(v)) if who == "laptop" else (lambda v: lo(v) * 0)
        X = {n: np.stack([big(m[k]), lo(v)], 1) for n, k, v in (("posts", "big", o), ("orig", "borig", a), ("feed", "bfeed", b))}
        FX, FY = np.concatenate([X["posts"][fit], X["orig"][half], X["feed"][half]]), np.concatenate([y[fit], ry[half], ry[half]])
        c = LogisticRegression(class_weight="balanced").fit(FX, FY)
        w = c.coef_[0]
        shift = min(c.intercept_[0], np.log(4) - np.quantile((FX @ w)[FY == 0], 1 - target))
        ai = {n: X[n] @ w + shift >= np.log(4) for n in X}
        p, t = ai["posts"], ~half
        r = lambda q: f"{q.mean() * 100:5.1f}"
        print(f"{name:19}{who[:2]} | {r((FX @ w + shift >= np.log(4))[FY == 1])} |", r(p[(g == 'youtube') & (y == 1)]), r(p[~fit & (g == 'edited picture') & (y == 1)]),
              r(ai['orig'][t & (ry == 1)]), r(ai['feed'][t & (ry == 1)]), "|", r(p[(g == 'youtube') & (y == 0)]), r(p[(g == 'google images') & (y == 0)]),
              r(p[~fit & (g == 'edited picture') & (y == 0)]), r(p[hand]), r(ai['orig'][t & (ry == 0)]), r(ai['feed'][t & (ry == 0)]), f"| {w[0]:.3f} {w[1]:.3f} {shift:+.3f}")
