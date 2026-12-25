"""Real posts collected on 24 December 2026 (get_live.py), looked at one by one before they count.

Usage: python bench/live_test.py smaug        the ready-made big model's answers (once)
       python bench/live_test.py ours <name> [...]
rows() gives (jpeg, group, label) with 0 real, 1 AI, 2 creator thumbnails that look like a person plus AI or graphics (truth not known).
"""
import pickle
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GOOGLE_AI = [1, 21, 27, 28, 34, 45, 71, 89, 93, 100, 103, 119, 125, 126, 128, 135, 138, 142, 147, 154, 161, 162, 171, 178, 181, 182, 187, 191, 192, 195, 207, 209,
             217, 225, 241, 245, 295, 308, 324, 349, 351, 369, 372, 376, 378, 391, 393, 394, 396, 400, 405, 410]
YOUTUBE_AI = [0, 1, 2, 3, 6, 9, 10, 13, 14, 16, 19, 20, 24, 28, 39, 69, 70, 71, 72, 73, 74, 83, 84, 85, 87, 90, 91, 93, 95, *range(123, 128), *range(131, 138), *range(140, 162)]
YOUTUBE_BOTH = [22, 56, 57, 64, 66, 67, 100, 104, 110, 129, 139, 162, 163, 164, 165, 166, 167, 168, 170, 174]


def rows():
    out = []
    for name, picks in (("google", {"famous AI fakes": (GOOGLE_AI, 1)}), ("youtube", {"AI on YouTube": (YOUTUBE_AI, 1), "creator thumbnails": (YOUTUBE_BOTH, 2)})):
        R = pickle.loads((ROOT / f"data/tests/live_{name}.pkl").read_bytes())
        ai = [r[0] for r in R if r[2] == 1]
        for g, (ids, y) in picks.items():
            out += [(ai[i], g, y) for i in ids]
        real = [r[0] for r in R if r[2] == 0]
        random.Random(2).shuffle(real)
        out += [(r, "news photos before 2020" if name == "google" else "YouTube before 2020", 0) for r in real[:240]]
    return out


if __name__ == "__main__":
    import hard_test as H
    import numpy as np

    H.both = lambda: [(*r, "test", 0) for r in rows()]
    H.ROOT = ROOT
    for n in ["smaug"] if sys.argv[1] == "smaug" else sys.argv[2:]:
        kept = {f: (ROOT / "data/tests" / f).read_bytes() for f in (f"hard_{n}.npy", f"hard_{n}.npz") if (ROOT / "data/tests" / f).exists()}
        H.smaug() if n == "smaug" else H.ours(n)
        for f in (f"hard_{n}.npy", f"hard_{n}.npz"):
            p = ROOT / "data/tests" / f
            if p.exists():
                p.replace(p.with_name("live_" + f[5:]))
        for f, b in kept.items():
            (ROOT / "data/tests" / f).write_bytes(b)
    print("done", len(rows()))
