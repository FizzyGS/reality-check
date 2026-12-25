"""Pictures that look designed but were made by people: edited thumbnails, cartoons, anime, digital art and film posters.

Without these the model learns "drawn or edited = AI", because almost every drawing in the other training files is AI-made.
- trend: thumbnails of videos that were trending on YouTube between April 2019 and April 2020, before AI picture makers existed.
- art: Human-Art (cartoons, digital art, paintings, sketches and more, made by people).
- poster: film posters.
A fifth of each (chosen by a hash of its name) is only used for testing, and another fifth only for setting the weights.
"""
import collections
import hashlib
import io
import json
import pickle
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from PIL import Image

ROOT = Path(__file__).resolve().parent / "data" / "human"
HF = "https://huggingface.co/datasets/{}/resolve/main/{}"
TREND = "astune/text_info_trending_youtube_videos_2019-04-15_to_2020-04-15"
ART_SHARDS = range(3, 219, 14)


def fetch(job):
    url, path = job
    if not path.exists():
        with urllib.request.urlopen(url, timeout=120) as r:
            raw = r.read()
        path.write_bytes(raw)
    return path


def small(raw, side=1280):
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    if min(img.size) < 200:
        return None
    img.thumbnail((side, side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=95)
    return buf.getvalue()


def thumb(vid):
    for name in ("hq720", "maxresdefault"):
        try:
            with urllib.request.urlopen(f"https://i.ytimg.com/vi/{vid}/{name}.jpg", timeout=15) as r:
                return vid, r.read()
        except Exception:
            continue
    return vid, None


def trend(count=6500):
    t = pq.read_table(fetch((HF.format(TREND, "data.parquet"), ROOT / "trend.parquet")), columns=["video_id", "title"]).to_pandas().drop_duplicates("video_id")
    t = t.sample(min(count, len(t)), random_state=5)
    names = dict(zip(t.video_id, t.title))
    out = []
    with ThreadPoolExecutor(24) as ex:
        for vid, raw in ex.map(thumb, names):
            raw = raw and small(raw)
            if raw:
                out.append((raw, "trend", f"{vid} {names[vid]}"))
    return out


def art():
    with ThreadPoolExecutor(5) as ex:
        files = list(ex.map(fetch, [(HF.format("limingcv/HumanArt", f"data/train-{i:05d}-of-00219.parquet"), ROOT / f"art_{i}.parquet") for i in ART_SHARDS]))
    out, seen = [], set()
    for f in files:
        for r in pq.read_table(f, columns=["image", "img_path"]).to_pylist():
            if r["img_path"] in seen:
                continue
            seen.add(r["img_path"])
            raw = small(r["image"]["bytes"])
            if raw:
                out.append((raw, "art:" + r["img_path"].split("/")[-2], r["img_path"]))
    return out


def poster(count=1500):
    f = fetch((HF.format("skvarre/movie_posters-100k", "data/train-00001-of-00088-57cd77a016768977.parquet"), ROOT / "poster.parquet"))
    rows = pq.read_table(f, columns=["id", "image"]).to_pylist()[:count]
    return [(raw, "poster", str(r["id"])) for r in rows if (raw := small(r["image"]["bytes"]))]


def use(name):
    """test, fit (to set the weights) or train"""
    return {0: "test", 1: "fit"}.get(int(hashlib.md5(name.encode()).hexdigest(), 16) % 5, "train")


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    part = sys.argv[1]
    rows = {"trend": trend, "art": art, "poster": poster}[part]()
    (ROOT / f"{part}.pkl").write_bytes(pickle.dumps(rows))
    print(part, len(rows), collections.Counter(r[1] for r in rows).most_common(25), collections.Counter(use(r[2]) for r in rows))
