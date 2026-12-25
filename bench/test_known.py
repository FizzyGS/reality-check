"""Tests the known-fake check: copies found, and real pictures blamed by mistake.

Usage: python bench/test_known.py part <i> <of>      several can run side by side
       python bench/test_known.py show [folder for a sheet of the mistakes]
"""
import os

os.environ["OPENBLAS_NUM_THREADS"] = os.environ["OMP_NUM_THREADS"] = "1"
import collections
import io
import pickle
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT.parent / "engine")]
K = None


def one(raw):
    t = time.time()
    n = K.count(Image.open(io.BytesIO(raw)).convert("RGB"))
    return max(n), K.names[int(np.argmax(n))], time.time() - t


def pictures():
    from get_known import FAKES
    from get_places import REAL
    from live_test import GOOGLE_AI, rows as live

    load = lambda f: pickle.loads((ROOT / "data/tests" / f).read_bytes())
    used = {393, 396, 391}  # these are on the list themselves
    L = [r for r in load("live_google.pkl") if r[2] == 1]
    out = [("live famous AI fakes", L[i][0]) for i in GOOGLE_AI if i not in used]
    out += [(f"search: {FAKES[r[2]]}", r[0]) for i in range(3) for r in load(f"known_{i}.pkl")]
    out += [(f"REAL {REAL[r[2]]}", r[0]) for i in range(3) for r in load(f"places_{i}.pkl")]
    out += [("REAL " + g, raw) for raw, g, y in live() if y == 0]
    import hard_test as H

    out += [("REAL test pictures", r[0]) for r in H.both() if r[2] == 0]
    return out


if __name__ == "__main__":
    # part <i> <of>: work through a share of the pictures; show [folder]: join the shares and print
    P = pictures()
    g = np.array([p[0] for p in P])
    if sys.argv[1] == "part":
        import cv2
        from known import KnownFakes

        cv2.setNumThreads(3)
        i, of = int(sys.argv[2]), int(sys.argv[3])
        K = KnownFakes(device="cuda")
        R = [one(p[1]) for p in P[i::of]]
        (ROOT / f"data/tests/known_hits_{i}.pkl").write_bytes(pickle.dumps(R))
        sys.exit(print("part", i, "milliseconds", round(1000 * np.median([r[2] for r in R]))))
    shares = sorted((ROOT / "data/tests").glob("known_hits_*.pkl"), key=lambda f: int(f.stem.split("_")[-1]))
    R = [None] * len(P)
    for i, f in enumerate(shares):
        R[i :: len(shares)] = pickle.loads(f.read_bytes())
    n = np.array([r[0] for r in R])
    for name in dict.fromkeys(g):
        q = n[g == name]
        print(f"{name[:52]:52} n={len(q):4}  found at 10/14/18/24 points: {' '.join(f'{(q >= k).sum():4}' for k in (10, 14, 18, 24))}")
    wrong = [i for i in np.argsort(-n) if g[i].startswith("REAL") and n[i] >= 10][:40]
    print("real ones matched:", [(int(n[i]), g[i][5:30], R[i][1][:20]) for i in wrong])
    if len(sys.argv) > 2 and wrong:
        S = Image.new("RGB", (10 * 160, 4 * 150))
        for k, i in enumerate(wrong):
            im = Image.open(io.BytesIO(P[i][1])).convert("RGB")
            im.thumbnail((158, 134))
            S.paste(im, (k % 10 * 160, k // 10 * 150 + 14))
            ImageDraw.Draw(S).text((k % 10 * 160 + 2, k // 10 * 150), f"{n[i]} {R[i][1][:18]}", fill="yellow")
        S.save(Path(sys.argv[2]) / "wrong.jpg", quality=88)
