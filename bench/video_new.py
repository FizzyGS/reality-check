"""The laptop engine and the phone-only model on the test videos, eight frames each, joined the way the apps do it."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT.parent / "engine"), str(ROOT)]
import cv2
import numpy as np
from detectors import PairDetector
from PIL import Image

det = PairDetector()
lo = lambda p: np.log(np.clip(p, 0.001, 0.999) / (1 - np.clip(p, 0.001, 0.999)))
sig = lambda x: 1 / (1 + np.exp(-x))
for f in [f for f in sorted((ROOT / "data/video").iterdir()) if len(sys.argv) < 2 or f.name.startswith(sys.argv[1])]:
    cap = cv2.VideoCapture(str(f))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fr = []
    for i in np.linspace(n * 0.05, n * 0.95, 8).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, x = cap.read()
        if ok:
            im = Image.fromarray(cv2.cvtColor(x, cv2.COLOR_BGR2RGB))
            fr.append(im.resize((1000, round(im.height * 1000 / im.width)), Image.BILINEAR) if im.width > 1000 else im)
    r = det.score(fr, known=False)
    with det.big._lock:
        phone = np.clip(det.ours(fr)[0][:, 1], -6.9, 6.9)
    print(f"{f.name:22} laptop {sig(lo(np.array([x['p'] for x in r])).mean()):.3f}  phone alone {sig(phone.mean()):.3f} | smaug {np.mean([x['big'] for x in r]):.2f} small {np.mean([x['ours'] for x in r]):.2f} large {np.mean([x['ours_big'] for x in r]):.2f}  mixed frames {sum(x['mixed'] for x in r)}", flush=True)
