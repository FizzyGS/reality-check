"""Prepare every test picture once, then score any number of models quickly, including blends of two models' weights.

Usage: python bench/blend.py prepare      (once, uses several processor cores)
       python bench/blend.py score        (old, new and blends; writes data/tests/blend_scores.npz)
"""
import io
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
READY = ROOT / "data/tests/ready"


def one(raw):
    from PIL import Image
    from phone_model import preprocess

    return preprocess(Image.open(io.BytesIO(raw)).convert("RGB")).numpy().astype(np.float16)


def reddit(part):
    """The same pictures as in the big model's saved scores, plain and as seen in a feed."""
    from benchmark import feed_view, sample
    from phone_model import preprocess

    n = len(np.load(ROOT / "scores_smaug_reddit_test0.npz")["y"])
    ids, y, a, b = [], [], [], []
    for k, (i, im, lab, _, _) in enumerate(sample(ROOT / "data/reddit_test0.parquet", n)):
        if k % 5 == part:
            ids.append(i)
            y.append(lab)
            a.append(preprocess(im).numpy().astype(np.float16))
            b.append(preprocess(feed_view(im, i)).numpy().astype(np.float16))
    return ids, y, np.stack(a), np.stack(b)


def prepare():
    from benchmark_posts import load

    READY.mkdir(exist_ok=True)
    rows, big = load()
    with ProcessPoolExecutor(6) as ex:
        parts = [ex.submit(reddit, k) for k in range(5)]
        np.save(READY / "posts.npy", np.stack(list(ex.map(one, [r[0] for r in rows], chunksize=16))))
        parts = [p.result() for p in parts]
    ids = np.concatenate([p[0] for p in parts])
    order = np.argsort(ids)
    np.save(READY / "orig.npy", np.concatenate([p[2] for p in parts])[order])
    np.save(READY / "feed.npy", np.concatenate([p[3] for p in parts])[order])
    s = np.load(ROOT / "scores_smaug_reddit_test0.npz")
    o = np.argsort(s["ids"])
    assert (s["ids"][o] == ids[order]).all(), "not the same pictures as the big model saw"
    np.savez(READY / "meta.npz", big=big, group=[r[1] for r in rows], y=[r[2] for r in rows], use=[r[3] for r in rows],
             ry=s["y"][o], borig=s["orig"][o], bfeed=s["feed"][o])
    print("prepared", len(rows), "posts and", len(ids), "reddit pictures")


def mix(old, new, share):
    """share of the new model's weights, the rest from the old one"""
    from transformers import AutoModelForImageClassification as M

    a, b = M.from_pretrained(old), M.from_pretrained(new).state_dict()
    a.load_state_dict({k: (v * (1 - share) + b[k] * share) if v.is_floating_point() else v for k, v in a.state_dict().items()})
    return a


def score():
    import torch

    sets = {n: np.load(READY / f"{n}.npy") for n in ("posts", "orig", "feed")}
    out = {}
    for name in ("phone_human", "phone_human_last"):
        for share in (0, 0.3, 0.5, 0.7, 1):
            if share == 0 and name.endswith("last"):
                continue
            m = mix(ROOT / "phone_mix", ROOT / name, share).cuda().eval()
            for n, x in sets.items():
                with torch.no_grad(), torch.autocast("cuda", torch.bfloat16):
                    p = [torch.sigmoid(m(pixel_values=torch.from_numpy(x[i : i + 64]).float().cuda()).logits[:, 0].float()).cpu() for i in range(0, len(x), 64)]
                out[f"{name}@{share}|{n}"] = torch.cat(p).numpy()
    np.savez(ROOT / "data/tests/blend_scores.npz", **out)
    print("scored", len(out) // 3, "models")


if __name__ == "__main__":
    {"prepare": prepare, "score": score}[sys.argv[1]]()
