"""Proves the fast GPU image prep gives the same scores as the model's own code, and times both."""
import io
import sys
import time
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from PIL import Image

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
from detectors import LaptopDetector

t = pq.ParquetFile(ROOT / "data/core_val4.parquet").read_row_group(3, columns=["image", "label"]).to_pylist()[:12]
imgs = [Image.open(io.BytesIO(r["image"]["bytes"])).convert("RGB") for r in t]
d = LaptopDetector()
d.score(imgs[:1])
a = time.time(); fast = [r["p"] for r in d.score(imgs)]; b = time.time()
slow = [r["p"] for r in d.score(imgs, stock=True)]; c = time.time()
one = time.time(); d.score(imgs[:1]); one = time.time() - one
for r, f, s in zip(t, fast, slow):
    print(r["label"], round(f, 4), round(s, 4))
print(f"largest difference {np.abs(np.array(fast) - slow).max():.4f} | 12 images: fast {b - a:.2f}s, stock {c - b:.2f}s | 1 image {one * 1000:.0f} ms")
