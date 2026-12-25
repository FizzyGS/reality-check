"""Score detectors on held-out images, both as original files and as they look inside a phone feed.

Usage: python bench/benchmark.py --model smaug|commfor|<path to our phone model> --data reddit_test0 --n 1500
"""
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("USE_HUB_KERNELS", "NO")
import argparse
import io
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import torch
from PIL import Image
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))


def feed_view(img, seed):
    """Copy of the image as a feed shows it: shrunk to 600-1000 px wide and JPEG compressed."""
    rng = np.random.default_rng(seed)
    w = int(rng.integers(600, 1001))
    if img.width > w:
        img = img.resize((w, max(1, round(img.height * w / img.width))), Image.BILINEAR)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=int(rng.integers(70, 91)))
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def sample(path, n, seed=7):
    """n rows spread over the file, half real and half fake where possible. The pick is cached: the source is huge."""
    store = Path(path).with_name(f"{Path(path).stem}_{n}_{seed}.cache")
    if not store.exists():
        f = pq.ParquetFile(path)
        labels = np.array(f.read(columns=["label"])["label"].to_pylist())
        rng = np.random.default_rng(seed)
        pick = set()
        for lab in ("real", "fake"):
            idx = np.flatnonzero(labels == lab)
            pick |= set(rng.choice(idx, min(n // 2, len(idx)), replace=False).tolist())
        rows, start = [], 0
        for g in range(f.num_row_groups):
            size = f.metadata.row_group(g).num_rows
            want = [i - start for i in range(start, start + size) if i in pick]
            if want:
                t = f.read_row_group(g, columns=["image", "label", "model", "type"]).take(want).to_pylist()
                rows += [(start + i, r["image"]["bytes"], int(r["label"] == "fake"), r["model"], r["type"]) for i, r in zip(want, t)]
            start += size
        store.write_bytes(pickle.dumps(rows))
    for i, raw, lab, model, typ in pickle.loads(store.read_bytes()):
        try:
            img = Image.open(io.BytesIO(raw)).convert("RGB")
        except Exception:
            continue
        if min(img.size) >= 64:
            yield i, img, lab, model, typ


class CommFor:
    def __init__(self, path):
        from transformers import AutoModelForImageClassification

        self.m = AutoModelForImageClassification.from_pretrained(path).cuda().eval()

    @torch.no_grad()
    def score(self, imgs):
        from phone_model import preprocess

        x = torch.stack([preprocess(i) for i in imgs]).cuda()
        return [{"p": p} for p in torch.sigmoid(self.m(pixel_values=x).logits[:, 0]).tolist()]


def report(y, p):
    y, p = np.array(y), np.array(p)
    thr = np.quantile(p[y == 0], 0.95)
    return {
        "n_real": int((y == 0).sum()),
        "n_fake": int((y == 1).sum()),
        "auc": round(float(roc_auc_score(y, p)), 4),
        "fake_caught_at_0.5": round(float((p[y == 1] > 0.5).mean()), 4),
        "real_flagged_at_0.5": round(float((p[y == 0] > 0.5).mean()), 4),
        "fake_caught_at_5pct_false_alarms": round(float((p[y == 1] > thr).mean()), 4),
    }


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--model", required=True)
    a.add_argument("--data", default="reddit_test0")
    a.add_argument("--n", type=int, default=1500)
    a = a.parse_args()
    if a.model == "smaug":
        from detectors import LaptopDetector

        det = LaptopDetector()
    else:
        sys.path.insert(0, str(ROOT))
        det = CommFor("buildborderless/CommunityForensics-DeepfakeDet-ViT" if a.model == "commfor" else a.model)

    y, orig, feed, kind, batch, ids = [], [], [], [], [], []
    t0 = time.time()

    def flush():
        if batch:
            orig.extend(r["p"] for r in det.score([b[0] for b in batch]))
            feed.extend(r["p"] for r in det.score([b[1] for b in batch]))
            batch.clear()

    for i, img, lab, _, typ in sample(ROOT / "data" / f"{a.data}.parquet", a.n):
        ids.append(i)
        y.append(lab)
        kind.append(typ)
        batch.append((img, feed_view(img, i)))
        if len(batch) == 8:
            flush()
    flush()
    out = {
        "model": a.model,
        "data": a.data,
        "original_files": report(y, orig),
        "as_seen_in_feed": report(y, feed),
        "seconds": round(time.time() - t0),
    }
    kinds = np.array(kind)
    for k in sorted(set(kind)):
        m = kinds == k
        if len(set(np.array(y)[m])) == 2:
            out[f"feed_{k}"] = report(np.array(y)[m], np.array(feed)[m])
    name = Path(a.model).name
    (ROOT / f"results_{name}_{a.data}.json").write_text(json.dumps(out, indent=2))
    np.savez(ROOT / f"scores_{name}_{a.data}.npz", ids=ids, y=y, orig=orig, feed=feed, kind=kinds)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
