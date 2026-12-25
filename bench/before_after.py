"""Old installed version against the new one, on test pictures used neither for training nor for setting the weights. Needs blend.py first."""
import json
from pathlib import Path

import numpy as np

R = Path(__file__).resolve().parent
m, s = np.load(R / "data/tests/ready/meta.npz"), np.load(R / "data/tests/blend_scores.npz")
old, new = json.loads((R.parent / "engine/backup/combine-mix.json").read_text()), json.loads((R.parent / "engine/combine.json").read_text())
lo = lambda p: np.log(np.clip(p, 1e-3, 1 - 1e-3) / (1 - np.clip(p, 1e-3, 1 - 1e-3)))
half = ~(np.random.default_rng(3).permutation(len(m["ry"])) < len(m["ry"]) // 2)
g, y, test = m["group"], m["y"], m["use"] == "test"
out = {}
for who in ("laptop", "phone"):
    for tag, k, w, cut in (("before", "phone_human@0", old, 0.95), ("after", "phone_human@1", new, 0.87)):
        f = lambda big, o: (w["big"] * lo(big) + w["ours"] * lo(o) + w["shift"] >= np.log(4)) if who == "laptop" else o >= cut
        a, b = f(m["big"], s[k + "|posts"]), f(m["bfeed"], s[k + "|feed"])[half]
        r = {f"{n} {'AI' if v else 'real'}": round(float(a[test & (g == n) & (y == v)].mean() * 100), 1) for n in dict.fromkeys(g) for v in (0, 1) if (test & (g == n) & (y == v)).any()}
        made = test & (y == 0) & ~np.isin(g, ["youtube", "google images", "tiktok", "edited picture"])
        r |= {"all human-made": round(float(a[made].mean() * 100), 1), "reddit feed AI": round(float(b[m["ry"][half] == 1].mean() * 100), 1), "reddit feed real": round(float(b[m["ry"][half] == 0].mean() * 100), 1)}
        out[f"{who} {tag}"] = r
(R / "results_before_after.json").write_text(json.dumps(out, indent=1))
for n in out["laptop before"]:
    print(f"{n:24}", *(f"{k}: {v[n]:5}" for k, v in out.items()))
