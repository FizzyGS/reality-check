"""New pictures for the third training: news, edited photos, AI-made thumbnails and posters, and human-made designs to balance them.

Usage: python bench/get_new.py <part>      writes data/new/<part>.pkl with rows (jpeg, label, kind, name, group)
Label 1 = made or edited with AI. The group keeps pictures of one origin (a source photo, a channel) in the same split.
"""
import collections
import hashlib
import io
import json
import pickle
import random
import sys
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq

from hfread import by_url, parquet

ROOT = Path(__file__).resolve().parent / "data"
OF = "ComplexDataLab/OpenFake"
HF = "https://huggingface.co/datasets/{}/resolve/main/{}"


def small(raw, side=1024):
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = 200_000_000
    try:
        img = Image.open(io.BytesIO(raw))
        img.draft("RGB", (side, side))
        img = img.convert("RGB")
        if min(img.size) < 200 or max(img.size) > 4 * min(img.size):
            return None
        img.thumbnail((side, side))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=93, subsampling=0)
        return buf.getvalue()
    except Exception:
        return None


def files(prefix):
    return [f["path"] for f in json.loads((ROOT / "new/tree.json").read_text()) if f["path"].startswith(prefix) and f["path"].endswith("parquet")]


def read_group(job):
    """Runs in its own process: downloads some row groups and shrinks the pictures at once, so memory stays small."""
    path, per_shard, cols, limit = job
    rows, rng = [], random.Random(path)
    try:
        pf = parquet(OF, path)
        have = [c for c in cols if c in pf.schema_arrow.names]
        for g in rng.sample(range(pf.metadata.num_row_groups), min(per_shard, pf.metadata.num_row_groups)):
            for b in pf.iter_batches(16, row_groups=[g], columns=have):
                for r in b.to_pylist():
                    if (r.get("nsfw_score") or 0) < 0.3 and len(rows) < limit:
                        for c in ("image", "source_image"):
                            if c in r:
                                r[c] = {"bytes": small(r[c]["bytes"])}
                        rows.append(r)
                if len(rows) >= limit:
                    break
    except Exception as e:
        print("skipped", path, repr(e)[:90], flush=True)
    return rows


def groups(prefix, shards, per_shard, cols, workers=6, skip=(), limit=10**6):
    names = [f for f in files(prefix) if not any(s in f for s in skip)]
    random.Random(7).shuffle(names)
    names = names[:shards]
    with ProcessPoolExecutor(workers) as ex:
        for i, rows in enumerate(ex.map(read_group, [(n, per_shard, cols, limit) for n in names])):
            if i % 10 == 0:
                print(prefix, i, "of", len(names), flush=True)
            yield from rows


def openfake(prefix, shards, per_shard, workers=6, skip=()):
    for r in groups(prefix, shards, per_shard, ["image", "label", "model", "type", "image_sha256", "nsfw_score"], workers, skip):
        yield r["image"]["bytes"], int(r["label"] == "fake"), f"{r['type']}|{r['model']}", r["image_sha256"], r["image_sha256"]


def core(): return openfake("core/train", 200, 1, 5)
def civitai(): return openfake("supplement/civitai", 59, 1, 2)
def t2i(): return openfake("supplement/t2i", 8, 5, 1)
def ood(): return openfake("core/test", 13, 1, 1)  # generators kept out of OpenFake's own training files: only for testing


def reddit():
    used = [p.stem.split("_")[-1] for p in ROOT.glob("reddit_train_*.parquet")]
    return openfake("supplement/reddit", 27, 5, 2, skip=[f"-{u}.parquet" for u in used])


def edit():
    """Real photos and the same photo after an AI edit, 40 pairs from each group."""
    seen = collections.Counter()
    for r in groups("supplement/edit", 90, 1, ["image", "source_image", "model", "edit_family", "edit_type", "image_sha256", "source_sha256"], 3, limit=50):
        if seen[r["model"]] >= 900:
            continue
        seen[r["model"]] += 1
        k = r["source_sha256"] or r["image_sha256"]
        yield r["image"]["bytes"], 1, f"edit|{r['edit_family']}|{r['edit_type']}|{r['model']}", r["image_sha256"], k
        yield r["source_image"]["bytes"], 0, "edit source", k, k


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return r.read()
    except Exception:
        return None


def goku(repo, count=4000):
    rows = [json.loads(x) for x in get(HF.format(repo, "metadata.jsonl")).decode("utf8").split("\n") if x.strip()]
    random.Random(3).shuffle(rows)
    word = lambda r: any(w in json.dumps(r.get("i18n", {}).get("en", {})).lower() for w in ("thumbnail", "news", "youtube", "poster", "headline", "banner", "magazine"))
    rows = sorted(rows, key=lambda r: not word(r))[: count // 2] + [r for r in rows if not word(r)][: count // 2]
    with ThreadPoolExecutor(4) as ex:
        for r, raw in zip(rows, ex.map(lambda r: get(HF.format(repo, r["media"]["images"][0])) if r["media"]["images"] else None, rows)):
            if raw:
                yield raw, 1, "design" if word(r) else "ai picture", r["id"], r["id"]


def gpt2(): return goku("Goku-OpenLab/gpt-image-2-prompts-datasets")
def banana(): return goku("Goku-OpenLab/nano-banana-pro-prompts-datasets")


def thumbs(ids, label, kind):
    def one(x):
        for n in ("maxresdefault", "hq720", "sddefault"):
            raw = get(f"https://i.ytimg.com/vi/{x[0]}/{n}.jpg")
            if raw:
                return raw
    with ThreadPoolExecutor(24) as ex:
        for (v, g), raw in zip(ids, ex.map(one, ids)):
            if raw:
                yield raw, label, kind, v, g


def trend():
    """More thumbnails from 2019 and 2020, made by people. Those already in use are left out."""
    t = pq.read_table(ROOT / "human/trend.parquet", columns=["video_id", "title"]).to_pandas().drop_duplicates("video_id")
    old = {r[2].split(" ")[0] for r in pickle.loads((ROOT / "human/trend.pkl").read_bytes())}
    t = t[~t.video_id.isin(old)]
    t = t.sample(min(9000, len(t)), random_state=6)
    return thumbs(list(zip(t.video_id, t.video_id)), 0, "human thumbnail")


def slop():
    """Shorts from channels that viewers marked as AI-made. The marks are per channel, so some are wrong."""
    rng, ids = random.Random(5), []
    for c in json.loads((ROOT / "new/slop.json").read_text(encoding="utf8")):
        if "SLOP" in str(c.get("labels", {}).get("slopChannel")):
            v = [s["videoId"] for s in c["shorts"] if not s.get("safe")]
            ids += [(x, c["channel"]) for x in rng.sample(v, min(5, len(v)))]
    return thumbs(ids, 1, "ai shorts")


def info():
    """Infographics from before AI picture makers, and book covers."""
    for repo, n in (("ayoubkirouane/infographic-VQA", 3000), ("marvy/book-covers", 1500)):
        k, seen = 0, set()
        for u in json.loads(get(f"https://huggingface.co/api/datasets/{repo}/parquet"))["default"].values():
            for url in u[:5]:
                pf = by_url(url)
                col = next(c for c in pf.schema_arrow.names if c in ("image", "images"))
                for b in pf.iter_batches(50, columns=[col]):
                    for r in b.to_pylist():
                        x = (r[col][0] if isinstance(r[col], list) else r[col])["bytes"]
                        h = hashlib.md5(x).hexdigest()
                        if h not in seen and k < n:
                            seen.add(h)
                            k += 1
                            yield x, 0, "human design", h, h
                    if k >= n:
                        break
                if k >= n:
                    break
        print(repo, k, flush=True)


DONE_SMALL = ("core", "civitai", "t2i", "ood", "reddit", "edit")

if __name__ == "__main__":
    part, seen = sys.argv[1], collections.Counter()
    with open(ROOT / f"new/{part}.part", "wb") as f:
        for r in globals()[part]():
            raw = r[0] if part in DONE_SMALL else small(r[0])
            if raw:
                pickle.dump((raw, *r[1:]), f)  # one after the other, see rows() in train_mixed.py
                seen[r[2].split("|")[-1]] += 1
                seen[f"label {r[1]}"] += 1
    (ROOT / f"new/{part}.part").replace(ROOT / f"new/{part}.rows")
    print("DONE", part, sum(v for k, v in seen.items() if k.startswith("label")), seen.most_common(16), flush=True)
