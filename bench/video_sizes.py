"""How much does the display size and compression change the score of the same video frame?"""
import io
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
from detectors import LaptopDetector

det = LaptopDetector()
V = ROOT / "data/video"


def view(im, w, q):
    if w:
        im = im.resize((w, round(im.height * w / im.width)), Image.BILINEAR)
    if q:
        b = io.BytesIO()
        im.save(b, "JPEG", quality=q)
        im = Image.open(b).convert("RGB")
    return im


ways = [("original", 0, 0), ("orig q90", 0, 90), ("orig q75", 0, 75), ("1080", 1080, 0), ("1000", 1000, 0), ("846", 846, 0), ("846 q92", 846, 92), ("720", 720, 0), ("600", 600, 0)]
print(" " * 24 + "size       " + " ".join(f"{w[0]:>8}" for w in ways))
for name in sys.argv[1:]:
    for f in sorted(V.glob(name)):
        cap = cv2.VideoCapture(str(f))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        rows = []
        for i in (n // 4, n // 2, 3 * n // 4):
            cap.set(cv2.CAP_PROP_POS_FRAMES, i)
            ok, fr = cap.read()
            if ok:
                im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
                rows.append([r["p"] for r in det.score([view(im, w, q) for _, w, q in ways])])
        print(f"{f.name:24}{str(im.size):11}" + " ".join(f"{x:8.2f}" for x in np.mean(rows, 0)), flush=True)
