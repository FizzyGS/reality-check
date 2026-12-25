"""A harder test: news, edited photos, AI thumbnails and posters, new picture makers, and joined real + AI pictures.

Usage: python bench/hard_test.py build         writes data/tests/hard.pkl from pictures that training never sees (see split() in train_mixed.py)
       python bench/hard_test.py smaug         the ready-made big model's answers, slow, once
       python bench/hard_test.py ours v4 [v5]  our models, each at three places in the picture
"""
import collections
import io
import pickle
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT.parent / "engine")]
STORE = ROOT / "data/tests/hard.pkl"


def build(per=110):
    """Rows: (jpeg, group, label 0 real / 1 AI / 2 mixed, use, share of the picture that is AI)"""
    import dress as D
    import train_mixed as T
    from benchmark import feed_view

    rng, out = np.random.default_rng(21), []

    def add(img, group, y, use, seed, share):
        img.thumbnail((1280, 1280))
        buf = io.BytesIO()
        feed_view(img, seed).save(buf, "JPEG", quality=95, subsampling=0)
        out.append((buf.getvalue(), group, y, use, share))

    pool = collections.defaultdict(list)
    for part in ("core", "civitai", "t2i", "reddit", "edit", "gpt2", "banana", "trend", "slop", "info", "ood"):
        for raw, y, kind, name, group in T.new_rows(part):
            use = {"train": None}.get(T.split(group), T.split(group)) if part != "ood" else "test"
            if use:
                k = "new makers" if part == "ood" and y else "other cameras" if part == "ood" else T.kind_of(part, y, kind)
                pool[k, y, use].append(raw)
    for (k, y, use), raws in sorted(pool.items()):
        for i in rng.permutation(len(raws))[:per * (3 if k in ("new makers", "other cameras") else 1)]:
            add(Image.open(io.BytesIO(raws[i])).convert("RGB"), k, y, use, int(i), float(y))
    for use in ("fit", "test"):
        real = [r for (k, y, u), v in pool.items() if u == use and y == 0 and k != "edit source" for r in v]
        fake = [r for (k, y, u), v in pool.items() if u == use and y == 1 and k in ("ai photo", "ai design", "new makers", "ai community") for r in v]
        op = lambda L: Image.open(io.BytesIO(L[int(rng.integers(len(L)))])).convert("RGB")
        n = 0
        while n < 200:
            a, b = op(real), op(fake)
            a.thumbnail((1000, 1000))
            m = T.shape(a.size, rng)
            img = Image.composite(T.fill(b, a.size), a, m)
            share = float((np.asarray(m) > 128).mean())
            if 0.12 < share < 0.88:
                img = D.text(img, rng) if rng.random() < 0.5 else img
                add(img, "real + AI joined", 2, use, n, share)
                n += 1
        for i in range(100):
            a, b = op(real), op(real)
            a.thumbnail((1000, 1000))
            add(Image.composite(T.fill(b, a.size), a, T.shape(a.size, rng)), "two real joined", 0, use, i, 0.0)
        for i in range(110):
            a = op(real if i % 2 else fake)
            add(T.news(a, rng), "news strip on real" if i % 2 else "news strip on AI", 0 if i % 2 else 1, use, i, float(1 - i % 2))
    STORE.write_bytes(pickle.dumps(out))
    print(len(out), collections.Counter((r[1], r[2], r[3]) for r in out))


def places(img, size=384, short=440):
    """Start, middle and end of the longer side."""
    s = short / min(img.size)
    img = img.resize((max(size, round(img.width * s)), max(size, round(img.height * s))), Image.BILINEAR)
    w, h = img.size
    cx, cy = (w - size) // 2, (h - size) // 2
    at = [(0, cy), (cx, cy), (w - size, cy)] if w >= h else [(cx, 0), (cx, cy), (cx, h - size)]
    return [img.crop((x, y, x + size, y + size)) for x, y in at]


def both():
    """The older test pictures and the new ones, as one list."""
    rows = []
    for f in ("posts.pkl", "human_made.pkl"):
        rows += [(*r, float(r[2])) for r in pickle.loads((ROOT / "data/tests" / f).read_bytes())[0]]
    rows += pickle.loads(STORE.read_bytes())
    seen, out = collections.Counter(), []
    for i in np.random.default_rng(8).permutation(len(rows)):  # at most 80 of each kind, so a whole test takes minutes
        k = (rows[i][1], rows[i][2], rows[i][3])
        seen[k] += 1
        if seen[k] <= 80:
            out.append(rows[i])
    return out


def smaug():
    from detectors import LaptopDetector

    d, rows, out = LaptopDetector(), both(), []
    for i in range(0, len(rows), 8):
        out += [r["crops"] for r in d.score([Image.open(io.BytesIO(r[0])).convert("RGB") for r in rows[i : i + 8]])]
        if i % 400 == 0:
            print(i, len(rows), flush=True)
    np.save(ROOT / "data/tests/hard_smaug.npy", np.array(out))


def ours(name):
    from concurrent.futures import ThreadPoolExecutor

    import torch
    from phone_model import to_tensor
    from train_mixed import Net

    big = (ROOT / name / "big.pt").exists()
    m = Net("fresh" if big else ROOT / name, big)
    if big:
        m.load_state_dict(torch.load(ROOT / name / "big.pt"))
    elif (ROOT / name / "tile.pt").exists():
        m.tile.load_state_dict(torch.load(ROOT / name / "tile.pt"))
    m = m.cuda().eval()
    rows, P, T = both(), [], []
    with ThreadPoolExecutor(8) as ex, torch.no_grad(), torch.autocast("cuda", torch.bfloat16):
        for i in range(0, len(rows), 64):
            x = [t for v in ex.map(lambda r: [to_tensor(c) for c in places(Image.open(io.BytesIO(r[0])).convert("RGB"))], rows[i : i + 64]) for t in v]
            p, t = m(torch.stack(x).cuda())
            P.append(p.view(-1, 3).cpu().numpy())
            T.append(t.view(-1, 3, 24, 24).cpu().numpy().astype(np.float16))
    np.savez(ROOT / f"data/tests/hard_{name}.npz", p=np.concatenate(P), t=np.concatenate(T))
    print(name, "done", len(rows))


if __name__ == "__main__":
    if sys.argv[1] == "ours":
        for n in sys.argv[2:]:
            ours(n)
    else:
        globals()[sys.argv[1]]()
