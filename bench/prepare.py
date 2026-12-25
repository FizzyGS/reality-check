"""Turn the training parquet files into feed-sized pictures, so training does not decode huge originals each time.

Usage: python bench/prepare.py data/reddit_train_00003.parquet [...]
Rows flagged as adult content are skipped. Each picture is shrunk to a phone feed's width (at most 1080 px).
"""
import io
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def shrink(raw):
    try:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        if min(img.size) < 200:
            return None
        if img.width > 1080:
            img = img.resize((1080, max(1, round(img.height * 1080 / img.width))), Image.LANCZOS)
        if img.height > 1600:
            y = (img.height - 1600) // 2
            img = img.crop((0, y, img.width, y + 1600))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=96, subsampling=0)
        return buf.getvalue()
    except Exception:
        return None


def main(path):
    path = Path(path)
    f = pq.ParquetFile(path)
    names = f.schema_arrow.names
    cols = [c for c in ("image", "label", "type", "image_sha256", "nsfw_score") if c in names]
    out = []
    with ProcessPoolExecutor(10) as pool:
        for batch in f.iter_batches(200, columns=cols):
            rows = [r for r in batch.to_pylist() if (r.get("nsfw_score") or 0) < 0.5]
            for r, jpg in zip(rows, pool.map(shrink, [r["image"]["bytes"] for r in rows], chunksize=8)):
                if jpg:
                    out.append((jpg, int(r["label"] == "fake"), r["type"], r["image_sha256"]))
    path.with_suffix(".pkl").write_bytes(pickle.dumps(out))
    fakes = sum(o[1] for o in out)
    print(path.name, "kept", len(out), "of", f.metadata.num_rows, "| fake", fakes, "| real", len(out) - fakes, flush=True)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)
