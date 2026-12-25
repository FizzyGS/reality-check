"""How well do the checks hold up after TikTok has squeezed a video, and after the app has cut out its part of the screen?

    python bench/tiktok_squeeze.py get            download real clips that no model was trained on (Kinetics, shard 2)
    python bench/tiktok_squeeze.py laptop         score all clips with the running laptop engine, at several widths
    python bench/tiktok_squeeze.py phone          the same with the small model the phone has
    python bench/tiktok_squeeze.py deep           one frame per AI and real clip to Sightengine (costs 5 operations each)
    python bench/tiktok_squeeze.py table          print what came out

Every clip is re-encoded the way TikTok does it (short side 576, H.264, crf 30; "hard": long side 576), drawn on a 1080 x 2340 screen, and cut to the
area the app scans. The frames are the first ones a viewer sees: eight, 0.45 seconds apart.
"""
import io
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import requests
from PIL import Image

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT.parent / "engine"), str(ROOT)]
CLIPS, REAL, SMALL = ROOT / "data/video", ROOT / "data/video_real", ROOT / "data/video_squeezed"
OUT = ROOT / "results_tiktok.json"
SCREEN = (1080, 2340)
WIDTHS = (480, 576, 720, 907)
HARD = False
lo = lambda p: np.log(np.clip(p, 0.001, 0.999) / (1 - np.clip(p, 0.001, 0.999)))
join = lambda ps: float(1 / (1 + np.exp(-np.mean(lo(np.array(ps))))))


def squeeze(f):
    out = SMALL / (f.stem + ("_hard.mp4" if HARD else ".mp4"))
    if not out.exists():
        small = "scale='if(gt(iw,ih),min(576,iw),-2)':'if(gt(iw,ih),-2,min(576,ih))'" if HARD else "scale='if(gt(iw,ih),-2,min(576,iw))':'if(gt(iw,ih),min(576,ih),-2)'"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-t", "8", "-an", "-vf", small, "-c:v", "libx264", "-crf", "30",
                        "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def views(f):
    """What the app cuts out of the screen, for eight moments."""
    cap = cv2.VideoCapture(str(f))
    fps, total = cap.get(cv2.CAP_PROP_FPS) or 25, int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    out = []
    for k in range(8):
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(total - 2, int((0.5 + 0.45 * k) * fps)))
        ok, x = cap.read()
        if not ok:
            continue
        h = round(x.shape[0] * SCREEN[0] / x.shape[1])
        x = cv2.resize(x, (SCREEN[0], h), interpolation=cv2.INTER_LINEAR)
        top = max(0, (SCREEN[1] - h) // 2)
        a, b = max(top, int(SCREEN[1] * 0.12)), min(top + h, int(SCREEN[1] * 0.78))
        out.append(Image.fromarray(cv2.cvtColor(x[a - top : b - top, : int(SCREEN[0] * 0.84)], cv2.COLOR_BGR2RGB)))
    cap.release()
    return out


def shrink(img, w):
    return img if img.width <= w else img.resize((w, round(img.height * w / img.width)), Image.BILINEAR)


def png(img):
    b = io.BytesIO()
    img.save(b, "PNG", compress_level=1)
    return b.getvalue()


def files():
    """(name, squeezed file) for every test clip."""
    SMALL.mkdir(exist_ok=True)
    src = sorted(CLIPS.iterdir()) + (sorted(REAL.iterdir()) if REAL.exists() else [])
    with ThreadPoolExecutor(6) as ex:
        return list(zip([f.stem for f in src], ex.map(squeeze, src)))


def load():
    return json.loads(OUT.read_text()) if OUT.exists() else {}


def get():
    import os

    os.environ["HF_HUB_OFFLINE"] = "0"
    import pyarrow.parquet as pq
    from huggingface_hub import hf_hub_download

    REAL.mkdir(exist_ok=True)
    t = pq.read_table(hf_hub_download("mteb/Kinetics400VAZeroShot", "queries/test-00002-of-00015.parquet", repo_type="dataset"))
    col = next(c for c in t.column_names if "video" in c)
    n = 0
    for i, v in enumerate(t[col].to_pylist()):
        if v and v.get("bytes") and n < 100:
            (REAL / f"real_kinetics_{i:03d}.mp4").write_bytes(v["bytes"])
            n += 1
    print(n, "real clips saved")


def laptop():
    res = load()
    tail = "h" if HARD else ""
    for stem, f in files():
        widths = (720, 907) if HARD or "kinetics" in stem else WIDTHS
        todo = [w for w in widths if f"laptop{w}{tail}" not in res.get(stem, {})]
        if not todo:
            continue
        v = views(f)
        for w in todo:
            up = [("files", (str(i), png(shrink(x, w)), "image/png")) for i, x in enumerate(v)]
            r = requests.post("http://127.0.0.1:8756/scan", files=up, data={"source": "screen"}, timeout=120).json()["results"]
            res.setdefault(stem, {})[f"laptop{w}{tail}"] = [[x["p"], x.get("big"), x.get("ours"), x.get("ours_big"), x["band"]] for x in r if x["p"] is not None]
        OUT.write_text(json.dumps(res))
        print(stem, {k: round(join([x[0] for x in v]), 2) for k, v in res[stem].items() if v}, flush=True)


def phone():
    import onnxruntime

    from phone_view import preprocess

    net = onnxruntime.InferenceSession(str(ROOT.parent / "android/app/src/main/assets/phone_model.onnx"))
    res = load()
    for stem, f in files():
        x = np.stack([preprocess(shrink(v, 720)).numpy() for v in views(f)])
        z = np.concatenate([net.run(None, {"pixel_values": x[i : i + 1]})[0].ravel()[:1] for i in range(len(x))])
        res.setdefault(stem, {})["phoneh" if HARD else "phone"] = [[float(p)] for p in 1 / (1 + np.exp(-z))]
    OUT.write_text(json.dumps(res))


def deep():
    from deep import ask_one, keys

    res, k = load(), keys()
    if not k:
        return print("No keys in engine/keys.env")
    for stem, f in [x for x in files() if x[0].startswith(("ai_", "real_"))][:45]:
        if "deep" not in res.get(stem, {}):
            r = ask_one(views(f)[2], k)
            print(stem, r, flush=True)
            if "p" not in r:
                break
            res.setdefault(stem, {})["deep"] = [[r["p"]]]
            OUT.write_text(json.dumps(res))


def table():
    res = load()
    groups = [("Sora 2", "ai_sora2"), ("Veo 3", "ai_veo3"), ("real, own clips", "real_unidata"), ("real, Kinetics", "real_kinetics"), ("face swaps", "swap")]
    for key, edges in [*[(f"laptop{w}{t}", (0.7, 0.8, 0.9, 0.95)) for t in ("", "h") for w in WIDTHS], ("phone", (0.6, 0.75, 0.9)), ("phoneh", (0.6, 0.75, 0.9)), ("deep", (0.5, 0.7, 0.9))]:
        print(f"\n{key}: clips called AI after 3 frames / after 8, for each edge")
        for name, start in groups:
            c = [[x[0] for x in v[key]] for s, v in res.items() if s.startswith(start) and v.get(key)]
            if c:
                mixed = "laptop" in key and sum(sum(x[-1] == "mixed" for x in v[key]) * 2 >= len(v[key]) for s, v in res.items() if s.startswith(start) and v.get(key))
                print(f"  {name:16} of {len(c):3}  " + "   ".join(f"{e}: {sum(join(x[:3]) >= e for x in c)}/{sum(join(x) >= e for x in c)}" for e in edges)
                      + f"   highest {max(join(x) for x in c):.2f}  mixed {mixed}")


if __name__ == "__main__":
    HARD = "hard" in sys.argv
    {"get": get, "laptop": laptop, "phone": phone, "deep": deep, "table": table}[sys.argv[1]]()
