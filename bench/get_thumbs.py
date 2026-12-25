"""Real YouTube thumbnails, gathered in 2022 and 2023: big text, cut-outs, blur and heavy colour, but made by people from photos.

Kept apart by source: mrbeast is only ever used for testing. From the others a fifth (chosen by title) is only used for testing.
Drawings (TED-Ed) are marked as such.
"""
import hashlib
import io
import json
import pickle
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq
from PIL import Image

ROOT = Path(__file__).resolve().parent / "data" / "thumbs"
SETS = {"yt": "lakong/yt-thumbnails-train", "teded": "daspartho/teded-thumbnails", "mrbeast": "daspartho/mrbeast-thumbnails"}


def fetch(job):
    url, path = job
    if not path.exists():
        with urllib.request.urlopen(url, timeout=60) as r:
            path.write_bytes(r.read())
    return path


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    jobs = []
    for name, repo in SETS.items():
        urls = json.load(urllib.request.urlopen(f"https://huggingface.co/api/datasets/{repo}/parquet/default/train", timeout=30))
        jobs += [(u, ROOT / f"{name}_{i}.parquet") for i, u in enumerate(urls)]
    with ThreadPoolExecutor(6) as ex:
        files = list(ex.map(fetch, jobs))
    train, test, seen = [], [], set()
    for f in files:
        name = f.stem.split("_")[0]
        for r in pq.read_table(f).to_pylist():
            raw = r["image"]["bytes"]
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            sha = hashlib.sha256(img.resize((32, 32)).tobytes()).hexdigest()
            if sha in seen or min(img.size) < 200:
                continue
            seen.add(sha)
            title = str(r.get("title") or r.get("text"))
            held = name == "mrbeast" or int(hashlib.md5(title.encode()).hexdigest(), 16) % 5 == 0
            (test if held else train).append((raw, name, title))
    (ROOT / "train.pkl").write_bytes(pickle.dumps(train))
    (ROOT / "test.pkl").write_bytes(pickle.dumps(test))
    for n, s in (("train", train), ("test", test)):
        print(n, {k: sum(x[1] == k for x in s) for k in SETS})


if __name__ == "__main__":
    main()
