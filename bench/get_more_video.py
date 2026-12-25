"""Fetch extra video frames for training the phone model: real people filmed by real cameras, and Veo 3 clips.

The ten Veo 3 clips in data/video are test clips, so they and their neighbours in the pick are left out here.
"""
import hashlib
import io
import pickle
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pyarrow.parquet as pq
from huggingface_hub import hf_hub_download
from PIL import Image

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"


def frames(raw, n):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        f = Path(d) / "v.mp4"
        f.write_bytes(raw)
        cap = cv2.VideoCapture(str(f))
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        out = []
        for i in np.linspace(total * 0.1, total * 0.9, n).astype(int):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
            ok, x = cap.read()
            if ok and min(x.shape[:2]) >= 200:
                img = Image.fromarray(cv2.cvtColor(x, cv2.COLOR_BGR2RGB))
                if img.width > 1080:
                    img = img.resize((1080, round(img.height * 1080 / img.width)), Image.LANCZOS)
                buf = io.BytesIO()
                img.save(buf, "JPEG", quality=96, subsampling=0)
                out.append(buf.getvalue())
        cap.release()
    return out


def save(name, raws, label, n):
    with ThreadPoolExecutor(6) as ex:
        rows = [(j, label, "video_frame", hashlib.sha256(j).hexdigest()) for part in ex.map(lambda r: frames(r, n), raws) for j in part]
    (DATA / name).write_bytes(pickle.dumps(rows))
    print(name, len(raws), "videos,", len(rows), "frames", flush=True)


def kinetics(i):
    p = hf_hub_download("mteb/Kinetics400VAZeroShot", f"queries/test-{i:05d}-of-00015.parquet", repo_type="dataset")
    t = pq.read_table(p)
    col = next(c for c in t.column_names if "video" in c)
    return [v["bytes"] for v in t[col].to_pylist() if v and v.get("bytes")]


def reddit(i):
    out = DATA / f"reddit_train_{i:05d}.parquet"
    if not out.exists():
        url = f"https://huggingface.co/datasets/ComplexDataLab/OpenFake/resolve/main/supplement/reddit/2026-11/supplement_reddit-2026-11-{i:05d}.parquet"
        part = out.with_suffix(".part")
        subprocess.run(["curl", "-sSL", "--retry", "8", "--retry-all-errors", "-C", "-", "-o", str(part), url], check=True)
        part.rename(out)
    print(out.name, "downloaded", flush=True)
    return out


with ThreadPoolExecutor(5) as ex:
    reals = ex.submit(lambda: kinetics(1) + kinetics(6))  # one after the other: same repository, same lock file
    veo = ex.submit(hf_hub_download, "34data/gen-videos-veo3", "data_001.zip", repo_type="dataset")
    files = [ex.submit(reddit, i) for i in (18, 20)]
    save("kinetics.pkl", reals.result(), 0, 5)
    z = zipfile.ZipFile(veo.result())
    vids = [i for i in z.infolist() if i.filename.lower().endswith((".mp4", ".webm", ".mov"))]
    step = max(1, len(vids) // 12)
    held = {i.filename for i in vids[::step]}
    save("veo3_train.pkl", [z.read(i) for i in vids if i.filename not in held][:400], 1, 4)
    for f in files:
        subprocess.run([sys.executable, str(ROOT / "prepare.py"), str(f.result())], check=True)
print("all done", flush=True)
