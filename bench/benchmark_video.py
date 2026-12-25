"""Score test videos the way the apps do: eight frames, each scored alone, then averaged in logit space."""
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
from benchmark import feed_view
from detectors import LaptopDetector

det = LaptopDetector()
for f in sorted((ROOT / "data/video").iterdir()):
    cap = cv2.VideoCapture(str(f))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frames = []
    for i in np.linspace(n * 0.05, n * 0.95, 8).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, fr = cap.read()
        if ok:
            frames.append(feed_view(Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)), int(i)))
    if not frames:
        print(f"{f.name:26} could not be read")
        continue
    p = np.clip([r["p"] for r in det.score(frames)], 0.001, 0.999)
    m = 1 / (1 + np.exp(-np.log(p / (1 - p)).mean()))
    print(f"{f.name:26} {m:.3f}  frames {np.round(p, 2).tolist()}", flush=True)
