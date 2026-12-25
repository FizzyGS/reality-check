"""Real TikTok videos, as TikTok itself squeezed them, through the same screen cut-out and checks as in the app.

    python bench/tiktok_real.py list     (add "second" for the check round: other accounts, never used to choose anything) pick videos: AI accounts, and posts from before 2023 or by news and nature channels
    python bench/tiktok_real.py get      download the small 540p version of each, and read TikTok's own AI label
    python bench/tiktok_real.py scan [width] [old]   score them with the running laptop engine; "old" uses the three-way vote for pictures
    python bench/tiktok_real.py table

For testing only: the clips stay in bench/data and are not shared or trained on.
"""
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests

import tiktok_squeeze as t

ROOT = Path(__file__).resolve().parent
DIR = ROOT / "data/tiktok"
LIST, OUT = DIR / "list.json", ROOT / "results_tiktok_real.json"
AI = ["bigfootvlogs", "bigfoot.vlogs", "chloevshistory", "klingai_official", "veo3ai", "kling_ai", "aicatsofficial", "higgsfield_ai", "hailuoai_official"]
NEWS = ["natgeo", "bbcnews", "aljazeeraenglish", "nasa", "cnn", "skynews", "bbcearth"]
BEFORE_2023 = ["khaby.lame", "zachking", "gordonramsayofficial", "dudeperfect", "charlidamelio", "nba", "redbull", "willsmith", "bellapoarch",
               "washingtonpost", "therock", "ladbible", "cznburak", "davidbeckham", "fcbarcelona", "premierleague"]

SECOND = {
    "news": ["abcnews", "nbcnews", "france24_en", "theguardian", "espn", "f1", "guinnessworldrecords", "thedodo", "sandiegozoo", "smithsonianmagazine", "skysports", "cbsnews"],
    "old": ["mrbeast", "addisonre", "jlo", "brentrivera", "jasonderulo", "kevinhart", "theellenshow", "selenagomez", "spencerx", "justmaiko", "barstoolsports",
            "nickjonas", "nfl", "wwe", "netflix", "chipotle"],
}


def posts(user, extra, n):
    try:
        r = subprocess.run(["yt-dlp", "--no-warnings", "--flat-playlist", *extra, "--print", "%(id)s|%(timestamp)s", f"https://www.tiktok.com/@{user}"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=170).stdout
    except subprocess.TimeoutExpired as e:
        r = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else e.stdout or ""
    return [(user, *line.split("|")) for line in r.splitlines() if line[:1].isdigit()][-n:]


def pick():
    DIR.mkdir(parents=True, exist_ok=True)
    second = "second" in sys.argv
    old = ["--match-filter", "timestamp<1672531200", "--max-downloads", "4"]
    news, before = (SECOND["news"], SECOND["old"]) if second else (NEWS, BEFORE_2023)
    jobs = [("ai", u, ["-I", "7:12" if second else "1:6"], 6) for u in AI] + [("news", u, ["-I", "1:5"], 5) for u in news] + [("old", u, old, 4) for u in before]
    with ThreadPoolExecutor(10) as ex:
        rows = [(kind + "2" * second, *p) for (kind, *_), ps in zip(jobs, ex.map(lambda j: posts(*j[1:]), jobs)) for p in ps]
    LIST.write_text(json.dumps(rows))
    for k in ("ai", "news", "old"):
        print(k, sum(r[0] == k for r in rows), sorted({r[1] for r in rows if r[0] == k}))


def fetch(row):
    kind, user, vid, when = row
    url, f = f"https://www.tiktok.com/@{user}/video/{vid}", DIR / f"{kind}_{user}_{vid}.mp4"
    if not f.exists():
        subprocess.run(["yt-dlp", "-q", "--no-warnings", "-f", "b[format_id^=bytevc1_540p]/b[width<=576]/w[vcodec!=none]", "--download-sections", "*0-8", "-o", str(f), url],
                       capture_output=True, timeout=120)
    info = {"file": f.name, "kind": kind, "when": when}
    try:
        page = requests.get(url, timeout=25, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/143.0 Safari/537.36"}).text
        d = json.loads(re.search(r'__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', page, re.S)[1])
        item = d["__DEFAULT_SCOPE__"]["webapp.video-detail"]["itemInfo"]["itemStruct"]
        info |= {"desc": item["desc"], "label": {k: v for k, v in item.items() if "aigc" in k.lower() or "aigen" in k.lower()}, "images": "imagePost" in item}
    except Exception as e:
        info["error"] = type(e).__name__
    return info if f.exists() else {**info, "missing": True}


def get():
    with ThreadPoolExecutor(5) as ex:
        rows = list(ex.map(fetch, json.loads(LIST.read_text())))
    f = DIR / "info.json"
    before = {r["file"]: r for r in json.loads(f.read_text(encoding="utf-8"))} if f.exists() else {}
    f.write_text(json.dumps(list({**before, **{r["file"]: r for r in rows}}.values()), ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(rows), "videos,", sum("missing" in r for r in rows), "missing,", sum("error" in r for r in rows), "without page info")


def scan():
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    width, old = int(sys.argv[2]) if len(sys.argv) > 2 else 720, "old" in sys.argv
    key = str(width) if old else f"video{width}"
    for f in sorted(DIR.glob("*.mp4"), key=lambda f: f.stem[-4:]):  # mixed order, so a part of the run already says something
        if key in res.get(f.stem, {}):
            continue
        v = t.views(f)
        if not v:
            continue
        res.setdefault(f.stem, {})
        up = [("files", (str(i), t.png(t.shrink(x, width)), "image/png")) for i, x in enumerate(v)]
        r = requests.post("http://127.0.0.1:8756/scan", files=up, data={"source": "screen" if old else "video"}, timeout=120).json()["results"]
        res[f.stem][key] = [[x["p"], x.get("big"), x.get("ours"), x.get("ours_big"), x["band"]] for x in r if x["p"] is not None]
        OUT.write_text(json.dumps(res))
        print(f.stem, {w: round(t.join([x[0] for x in r]), 2) for w, r in res[f.stem].items() if r}, flush=True)


def phone():
    """The model inside the app, used when the laptop is away."""
    import onnxruntime

    from phone_view import preprocess

    o = onnxruntime.SessionOptions()
    o.intra_op_num_threads = 6
    net = onnxruntime.InferenceSession(str(ROOT.parent / "android/app/src/main/assets/phone_model.onnx"), o)
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    for f in sorted(DIR.glob("*.mp4"), key=lambda f: f.stem[-4:]):
        v = [] if "phone480" in res.get(f.stem, {}) else t.views(f)
        if v:
            z = np.concatenate([net.run(None, {"pixel_values": preprocess(t.shrink(x, 480)).numpy()[None]})[0].ravel()[:1] for x in v])
            res.setdefault(f.stem, {})["phone480"] = [[float(p)] for p in 1 / (1 + np.exp(-z))]
    OUT.write_text(json.dumps(res))


def table():
    res = json.loads(OUT.read_text())
    info = {Path(r["file"]).stem: r for r in json.loads((DIR / "info.json").read_text(encoding="utf-8"))}
    for w in sorted({w for v in res.values() for w in v}):
        print(f"\nwidth {w}: videos called AI after 4 frames / after 8")
        for name, start in (("AI accounts", "ai_"), ("news and nature", "news_"), ("before 2023", "old_"), ("2nd: AI accounts", "ai2_"), ("2nd: news", "news2_"), ("2nd: before 2023", "old2_")):
            c = [[x[0] for x in v[w]] for s, v in res.items() if s.startswith(start) and v.get(w)]
            if not c:
                continue
            print(f"  {name:16} of {len(c):3}  " + "   ".join(f"{e}: {sum(t.join(x[:4]) >= e for x in c)}/{sum(t.join(x) >= e for x in c)}" for e in (0.8, 0.85, 0.9, 0.95, 0.98)))
    print("\nTikTok's label on AI accounts:", sum(any(v in ("1", "2", True) for k, v in ((info.get(s) or {}).get("label") or {}).items() if k != "ShowAIGC") for s in res if s.startswith("ai")), "of", sum(s.startswith("ai") for s in res))


if __name__ == "__main__":
    {"list": pick, "get": get, "scan": scan, "phone": phone, "table": table}[sys.argv[1]]()
