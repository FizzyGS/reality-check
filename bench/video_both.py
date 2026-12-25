"""Compare the laptop model, our phone model and both joined on the test videos, eight frames each."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
sys.path.insert(0, str(ROOT))
from benchmark import CommFor

import cv2
import numpy as np
from detectors import LaptopDetector
from PIL import Image

big, small = LaptopDetector(), CommFor(str(ROOT / (sys.argv[1] if len(sys.argv) > 1 else "phone_vit2")))
W = json.loads((ROOT / "combine.json").read_text())


def mean(p):
    p = np.clip(p, 0.001, 0.999)
    return 1 / (1 + np.exp(-np.log(p / (1 - p)).mean()))


for f in sorted((ROOT / "data/video").iterdir()):
    cap = cv2.VideoCapture(str(f))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fr = []
    for i in np.linspace(n * 0.05, n * 0.95, 8).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, x = cap.read()
        if ok:
            im = Image.fromarray(cv2.cvtColor(x, cv2.COLOR_BGR2RGB))
            fr.append(im.resize((1000, round(im.height * 1000 / im.width)), Image.BILINEAR) if im.width > 1000 else im)
    a, b = [r["p"] for r in big.score(fr)], [r["p"] for r in small.score(fr)]
    la, lb = (np.log(np.clip(q, 0.001, 0.999) / (1 - np.clip(q, 0.001, 0.999))) for q in (np.array(a), np.array(b)))
    both = 1 / (1 + np.exp(-(W["big"] * la + W["ours"] * lb + W["shift"])))
    print(f"{f.name:24} both {mean(both):.3f} | laptop {mean(a):.2f}  phone {mean(b):.2f}   phone frames {np.round(b, 2).tolist()}", flush=True)
