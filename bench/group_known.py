"""Groups the collected copies of each fake and draws the best copy of each group, so a person can pick the true fakes. See get_known.py."""
import os

os.environ["OPENBLAS_NUM_THREADS"] = os.environ["OMP_NUM_THREADS"] = "1"  # many processes, one thread each
import io
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
from known import agree, points


def rows():
    return [r for i in range(3) for r in pickle.loads((ROOT / f"data/tests/known_{i}.pkl").read_bytes())]


def group(q):
    cv2.setNumThreads(1)
    R = [(i, r) for i, r in enumerate(rows()) if r[2] == q][:60]
    P = [points(Image.open(io.BytesIO(r[0])).convert("RGB"), 450) for _, r in R]
    n = len(R)
    M = np.zeros((n, n), int)
    for a in range(n):
        for b in range(a + 1, n):
            M[a, b] = M[b, a] = agree(P[a], P[b])
    left, out = set(range(n)), []
    while left:
        hub = max(left, key=lambda a: (sum(M[a, b] >= 14 for b in left), M[a].sum()))
        near = {b for b in left if M[hub, b] >= 14}
        if len(near) < 3:
            break
        out.append((q, R[hub][0], len(near)))
        left -= near | {hub}
    return out


if __name__ == "__main__":
    with ProcessPoolExecutor(14) as ex:
        G = [g for x in ex.map(group, range(16)) for g in x]
    R = rows()
    G = G[:77]
    S = Image.new("RGB", (11 * 145, 7 * 135))
    for k, (q, i, n) in enumerate(G):
        im = Image.open(io.BytesIO(R[i][0])).convert("RGB")
        size = im.size
        im.thumbnail((143, 118))
        x, y = k % 11 * 145, k // 11 * 135
        S.paste(im, (x, y + 14))
        ImageDraw.Draw(S).text((x + 2, y), f"{q}:{i} x{n} {size[0]}", fill="yellow")
    S.save(sys.argv[1], quality=90)
    (ROOT / "data/tests/known_groups.pkl").write_bytes(pickle.dumps(G))
    print(len(G), G)
