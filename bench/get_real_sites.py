"""Collects pictures from public search pages, to test on what people really scroll through. Only for testing, never for training.

Real: things posted before 2020, when nobody could make such pictures with AI. AI: videos whose makers say they are made with Sora or Veo
(their thumbnails can still hold real parts, so that group is a rough guide).
Opens each page once in a throwaway browser without an account and keeps the pictures shown. A login or robot check is left alone.
"""
import hashlib
import json
import pickle
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
YT = "https://www.youtube.com/results?search_query="
OLD = "&tbs=cdr:1,cd_min:1/1/2008,cd_max:12/31/2019&udm=2"
PAGES = [("youtube", 0, YT + quote(q + " before:2020-01-01")) for q in (
    "funny moments", "vlog", "minecraft", "street food", "football highlights", "tech review", "makeup tutorial", "prank", "cartoon episode", "news interview")]
PAGES += [("youtube", 1, YT + quote(q)) for q in ("sora 2 ai video", "veo 3 ai generated short film", "made with ai sora animals", "ai generated vlog veo 3")]
PAGES += [("google images", 0, "https://www.google.com/search?q=" + quote(q) + OLD) for q in ("family dinner", "dubai street", "football match", "concert crowd", "birthday party")]
PAGES += [("tiktok", None, "https://www.tiktok.com/tag/" + q) for q in ("funny", "aivideo")]
FIND = """[...document.querySelectorAll('img')].filter(i => i.complete && i.naturalWidth >= 140 && i.getBoundingClientRect().width >= 140
  && i.getBoundingClientRect().height >= 80).map(i => i.currentSrc || i.src).filter(u => /^(https|data:image\\/(jpeg|png|webp))/.test(u))"""


def main(shots, only, port):
    prof = tempfile.mkdtemp(prefix="rc-edge-")
    p = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={prof}", "--no-first-run", "--lang=en-US",
                          "--mute-audio", "--window-size=1400,1000", "about:blank"])
    found, n = {}, 0
    try:
        for _ in range(60):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                break
            except OSError:
                time.sleep(0.25)
        ws = connect(next(t for t in tabs if t["type"] == "page")["webSocketDebuggerUrl"], max_size=None)

        def call(m, **a):
            nonlocal n
            n += 1
            ws.send(json.dumps({"id": n, "method": m, "params": a}))
            while True:
                r = json.loads(ws.recv(timeout=30))
                if r.get("id") == n:
                    return r.get("result", r)

        call("Page.enable")
        last = None
        for site, y, url in [x for x in PAGES if x[0] == only]:
            call("Page.navigate", url=url)
            time.sleep(3.5)
            for _ in range(3):
                call("Runtime.evaluate", expression="scrollBy(0, 1500)")
                time.sleep(0.8)
            urls = call("Runtime.evaluate", expression=FIND, returnByValue=True)["result"].get("value") or []
            for u in urls:
                found.setdefault(u, (site, y))
            title = call("Runtime.evaluate", expression="document.title")["result"].get("value")
            print(site, y, len(urls), title, flush=True)
            if site != last or not urls:
                import base64
                (shots / f"site_{site.split()[0]}_{y}.png").write_bytes(base64.b64decode(call("Page.captureScreenshot", format="png")["data"]))
            last = site
    finally:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)

    def get(item):
        u, (site, y) = item
        try:
            with urllib.request.urlopen(u, timeout=15) as r:
                return r.read(), site, y, u[:200]
        except Exception:
            return None

    with ThreadPoolExecutor(8) as ex:
        rows = [r for r in ex.map(get, found.items()) if r]
    rows = list({hashlib.md5(r[0]).hexdigest(): r for r in rows}.values())
    (ROOT / f"data/tests/real_sites_{only.split()[0]}.pkl").write_bytes(pickle.dumps(rows))
    print("kept", {(s, y): sum(r[1] == s and r[2] == y for r in rows) for s, y in {(r[1], r[2]) for r in rows}})


if __name__ == "__main__":
    # python bench/get_real_sites.py <folder for screenshots> youtube|"google images"|tiktok <free port>
    main(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]))
