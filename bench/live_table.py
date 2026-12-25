"""Table of the real-world test for one version. Usage: python bench/live_table.py now"""
import json
import numpy as np
from live_test import ROOT, rows

lo = lambda p: np.log(np.clip(p, 1e-3, 1 - 1e-3) / (1 - np.clip(p, 1e-3, 1 - 1e-3)))


def show(p, title, g=None, bands=(0.2, 0.8)):
    g = np.array([r[1] for r in rows()]) if g is None else g
    print(title)
    for n in dict.fromkeys(g):
        q = p[g == n]
        print(f"  {n:26} n={len(q):4}  AI {100 * (q >= bands[1]).mean():5.1f}  unverified {100 * ((q > bands[0]) & (q < bands[1])).mean():5.1f}  real {100 * (q <= bands[0]).mean():5.1f}")


if __name__ == "__main__":
    s = np.load(ROOT / "data/tests/live_smaug.npy")
    o = np.load(ROOT / "data/tests/live_phone_human.npz")["p"]
    w = json.loads((ROOT.parent / "engine/combine.json").read_text())
    big = 1 / (1 + np.exp(-lo(s).mean(1)))
    mid = 1 / (1 + np.exp(-o[:, 1]))
    show(1 / (1 + np.exp(-(w["big"] * lo(big) + w["ours"] * lo(mid) + w["shift"]))), "installed today (laptop)")
    show(big, "ready-made big model alone")
    show(mid, "our model alone", bands=(0.1, 0.87))
