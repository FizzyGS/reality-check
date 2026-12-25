"""How the picture check does on edited posts: real YouTube thumbnails (2022-2023), and unseen test pictures with captions, bars and collages.

Usage: python bench/benchmark_posts.py <folder of our model> [<another> ...]
Asks the running engine for the big model's answer and runs our own model here, then joins them with every combine.json given by name.
The big model's answers are cached, so comparing versions of our own model is quick.
"""
import io
import json
import pickle
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
STORE = ROOT / "data" / "tests" / "posts.pkl"
MADE = ROOT / "data" / "tests" / "human_made.pkl"


def build(per=150):
    """[(jpeg bytes, group, label, use)] where use is 'fit' (to set the weights) or 'test'."""
    from PIL import Image
    from benchmark import feed_view, sample
    from dress import dress
    from train_phone import kept_for_fitting

    rng = np.random.default_rng(11)
    out = []

    def add(img, group, y, use, seed):
        img.thumbnail((1280, 1280))
        buf = io.BytesIO()
        feed_view(img, seed).save(buf, "PNG")
        out.append((buf.getvalue(), group, y, use))

    names = {"mrbeast": "thumbnail", "yt": "thumbnail", "teded": "drawing"}
    for file, use in (("train", "fit"), ("test", "test")):
        rows = [r for r in pickle.loads((ROOT / f"data/thumbs/{file}.pkl").read_bytes()) if use == "test" or kept_for_fitting(r[2])]
        for name, group in names.items():
            mine = [r for r in rows if r[1] == name]
            for k in rng.permutation(len(mine))[:per]:
                add(Image.open(io.BytesIO(mine[k][0])).convert("RGB"), f"{group} {name}", 0, use, int(k))
    half = {0: [], 1: []}
    for _, im, y, _, _ in sample(ROOT / "data/reddit_test0.parquet", 800):
        if len(half[y]) < 2 * per:
            im.thumbnail((1080, 1080))
            half[y].append(im)
    for y, ims in half.items():
        for k, im in enumerate(ims[: 2 * per]):
            add(dress(im, rng, ims[(k + 7) % len(ims)] if k % 3 == 0 else None), "edited picture", y, "fit" if k % 2 else "test", k)
    return out


def real_sites():
    """What get_real_sites.py collected. Only ever for testing."""
    out = []
    for f in sorted((ROOT / "data/tests").glob("real_sites_*.pkl")):
        for raw, site, y, _ in pickle.loads(f.read_bytes()):
            if y is not None:
                out.append((raw, site, y, "test"))
    return out


def human_made(per=140):
    """Thumbnails from 2019-2020, cartoons, other art and posters, all made by people (get_human_made.py)."""
    from PIL import Image
    from benchmark import feed_view
    from get_human_made import use

    rng = np.random.default_rng(12)
    out = []
    for part in ("trend", "art", "poster"):
        rows = pickle.loads((ROOT / f"data/human/{part}.pkl").read_bytes())
        group = lambda r: "older thumbnail" if part == "trend" else "poster" if part == "poster" else "cartoon" if r[1].endswith("cartoon") else "other art"
        for g in sorted({group(r) for r in rows}):
            for kind in ("fit", "test"):
                mine = [r for r in rows if group(r) == g and use(r[2]) == kind]
                for k in rng.permutation(len(mine))[:per]:
                    img = Image.open(io.BytesIO(mine[k][0])).convert("RGB")
                    buf = io.BytesIO()
                    feed_view(img, int(k)).save(buf, "PNG")
                    out.append((buf.getvalue(), g, 0, kind))
    return out


def big_answers(rows):
    from break_engine import scan

    got = []
    for i in range(0, len(rows), 8):
        got += [r.get("big") for r in json.loads(scan(*[r[0] for r in rows[i : i + 8]])[1])["results"]]
    return got


def load():
    if not STORE.exists():
        rows = build() + real_sites()
        STORE.write_bytes(pickle.dumps((rows, big_answers(rows))))
    if not MADE.exists():
        rows = human_made()
        MADE.write_bytes(pickle.dumps((rows, big_answers(rows))))
    rows, big = (a + b for a, b in zip(pickle.loads(STORE.read_bytes()), pickle.loads(MADE.read_bytes())))
    keep = [i for i, b in enumerate(big) if b is not None]
    return [rows[i] for i in keep], np.array([big[i] for i in keep])


def ours(folder, rows):
    from PIL import Image
    from benchmark import CommFor

    m = CommFor(folder)
    out = []
    for i in range(0, len(rows), 16):
        out += [r["p"] for r in m.score([Image.open(io.BytesIO(r[0])).convert("RGB") for r in rows[i : i + 16]])]
    return np.array(out)


def lo(p):
    p = np.clip(p, 1e-3, 1 - 1e-3)
    return np.log(p / (1 - p))


def table(rows, p, title):
    print(title)
    for g in dict.fromkeys((r[1], r[2]) for r in rows):
        m = np.array([(r[1], r[2]) == g and r[3] == "test" for r in rows])
        print(f"  {g[0]:18} {'AI  ' if g[1] else 'real'} n={m.sum():4}  called AI {(p[m] >= .8).mean():.3f}  unverified {((p[m] > .2) & (p[m] < .8)).mean():.3f}  called real {(p[m] <= .2).mean():.3f}")


if __name__ == "__main__":
    rows, big = load()
    w = json.loads((ROOT.parent / "engine/combine.json").read_text())
    for folder in sys.argv[1:]:
        o = ours(folder, rows)
        table(rows, o, f"{Path(folder).name} alone (phone)")
        table(rows, 1 / (1 + np.exp(-(w["big"] * lo(big) + w["ours"] * lo(o) + w["shift"]))), f"{Path(folder).name} + big model (laptop), weights as installed")
