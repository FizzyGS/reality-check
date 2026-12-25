"""Films the PC tool for the pitch: the real extension with the real engine, frame by frame as the browser draws it.

Usage: python bench/record_video.py <work folder> demo|youtube|real
Needs the engine, and for "demo" also: python -m http.server 8800 --bind 127.0.0.1 --directory demo
Every scene becomes <work folder>/<scene>.mp4, 1920x1080, 30 pictures a second, no sound. Nothing is drawn on top.
"""
import base64
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parent.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
out, part = Path(sys.argv[1]), sys.argv[2]
out.mkdir(parents=True, exist_ok=True)
PORT = {"demo": 9341, "youtube": 9342, "real": 9343}[part]
ext = str(ROOT / "extension")
eid = "".join(chr(97 + int(c, 16)) for c in hashlib.sha256(ext.encode("utf-16le")).hexdigest()[:32])
SITE = "http://127.0.0.1:8800/show.html?"
p = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={tempfile.mkdtemp(prefix='rc-edge-')}",
                      f"--load-extension={ext}", f"--disable-extensions-except={ext}", f"--allowlisted-extension-id={eid}", "--no-first-run",
                      "--window-size=1920,1080", "--force-device-scale-factor=1", "--autoplay-policy=no-user-gesture-required",
                      "--disable-audio-output", "--hide-scrollbars", "about:blank"])


class Tab:
    def __init__(self, url="about:blank", zoom=1.5):
        r = urllib.request.Request(f"http://127.0.0.1:{PORT}/json/new?about:blank", method="PUT")
        self.ws, self.n, self.film = connect(json.load(urllib.request.urlopen(r))["webSocketDebuggerUrl"], max_size=None), 0, None
        self.call("Page.enable")
        self.w, self.h = round(1920 / zoom), round(1080 / zoom)
        self.call("Emulation.setDeviceMetricsOverride", width=self.w, height=self.h, deviceScaleFactor=zoom, mobile=False)
        self.call("Page.bringToFront")
        self.go(url)

    def go(self, url):
        self.call("Page.navigate", url=url)

    def read(self, timeout):
        """One message; film frames are stored and confirmed on the way."""
        r = json.loads(self.ws.recv(timeout=timeout))
        if r.get("method") == "Page.screencastFrame":
            q = r["params"]
            if self.film is not None:
                self.film.append((q["metadata"]["timestamp"], base64.b64decode(q["data"])))
            self.n += 1
            self.ws.send(json.dumps({"id": self.n, "method": "Page.screencastFrameAck", "params": {"sessionId": q["sessionId"]}}))
        return r

    def call(self, m, **a):
        self.n += 1
        me = self.n
        self.ws.send(json.dumps({"id": me, "method": m, "params": a}))
        while (r := self.read(40)).get("id") != me:
            pass
        return r.get("result", r)

    def wait(self, seconds):
        end = time.time() + seconds
        while (left := end - time.time()) > 0:
            try:
                self.read(left)
            except TimeoutError:
                break

    def js(self, code):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True, userGesture=True)
        return r["result"].get("value", r.get("exceptionDetails", {}).get("exception", {}).get("description"))

    def move(self, x, y):
        self.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)

    def click(self, x, y):
        for k in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=k, x=x, y=y, button="left", clickCount=1)

    def scroll(self, distance, speed=700):
        self.call("Input.synthesizeScrollGesture", x=self.w // 2, y=self.h // 2, yDistance=-distance, speed=speed, preventFling=True)

    def start(self):
        self.film = []
        self.call("Page.startScreencast", format="jpeg", quality=92, maxWidth=1920, maxHeight=1080, everyNthFrame=1)

    def save(self, name):
        end = time.time()
        self.call("Page.stopScreencast")
        film, self.film = self.film, None
        d = out / name
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
        lines = []
        for k, (t, raw) in enumerate(film):
            (d / f"{k:05}.jpg").write_bytes(raw)
            nxt = film[k + 1][0] if k + 1 < len(film) else max(end, t + 0.04)
            lines.append(f"file '{(d / f'{k:05}.jpg').as_posix()}'\nduration {max(nxt - t, 0.001):.4f}")
        (d / "list.txt").write_text("\n".join(lines))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(d / "list.txt"), "-an", "-vf",
                        "fps=30,scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos,pad=1920:1080:-1:-1,format=yuv420p",
                        "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", str(out / f"{name}.mp4")], check=True)
        print(f"{name}: {len(film)} frames in {film[-1][0] - film[0][0]:.1f} s", flush=True)


def corner(page, i=0):
    r = json.loads(page.js(f"JSON.stringify(document.querySelectorAll('img,video')[{i}].getBoundingClientRect())"))
    page.click(r["x"] + 40, r["y"] + 22)


def demo(page):
    page.start()
    page.go(SITE + "one=p21")
    page.wait(0.5)
    page.wait(4)
    page.move(page.w // 2, 24)
    page.wait(1.8)
    page.save("1-real-photo")
    page.move(200, 600)

    page.start()
    page.go(SITE + "one=p14")
    page.wait(0.5)
    page.wait(3.5)
    corner(page)
    page.wait(3)
    page.save("2-ai-photo")

    page.start()
    page.go(SITE + "grid=p18,p19,p04,p11,p27,p14,p15,p20,p24,p02,p05,p23,p00,p07,p12,p22,p10,p17")
    page.wait(0.5)
    page.wait(5)
    page.scroll(620, 420)
    page.wait(3)
    page.scroll(500, 420)
    page.wait(3)
    page.save("3-feed")

    page.start()
    page.go(SITE + "one=v_00")
    page.wait(0.5)
    page.wait(10)
    corner(page)
    page.wait(2.5)
    page.save("4-ai-video")


def youtube(page):
    links = lambda pat: json.loads(page.js("JSON.stringify([...new Set([...document.querySelectorAll('a[href*=\"%s\"]')].map(a=>a.href.split('&')[0]))])" % pat))
    page.go("https://www.youtube.com/results?search_query=veo+3+ai+generated+short+film")
    page.wait(5)
    page.start()
    page.wait(3)
    page.scroll(450, 420)
    page.wait(5)
    page.scroll(450, 420)
    page.wait(5)
    page.save("5-youtube-search")
    page.go("https://www.youtube.com/results?search_query=ai+generated+animals+veo+shorts")
    page.wait(6)
    for k, u in enumerate(links("/shorts/")[:3]):
        page.go(u)
        page.wait(2.5)
        page.start()
        page.wait(10)
        page.save(f"6-short-{k}")
        print("   ", u, page.js("document.title"), flush=True)
    page.go("https://www.youtube.com/results?search_query=NASA+earth+from+space+station+official")
    page.wait(6)
    for k, u in enumerate(links("/watch")[:2]):
        page.go(u)
        page.wait(4)
        page.start()
        page.wait(11)
        page.save(f"7-real-video-{k}")
        print("   ", u, page.js("document.title"), flush=True)


def real(page):
    """Real videos from before AI video existed. The tool often stays at "Unverified" for these; the output says what it showed."""
    page.go("https://www.youtube.com/watch?v=CQzUsTFqtW0")  # Skateboarding Dog, 2007
    page.wait(3)
    page.js("document.querySelector('.ytp-size-button')?.click(); document.querySelector('.ytp-subtitles-button[aria-pressed=true]')?.click()")
    page.wait(1.5)
    page.start()
    page.go("https://www.youtube.com/watch?v=CQzUsTFqtW0")
    page.wait(13)
    page.save("8-dog-2007")


try:
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json")
            break
        except OSError:
            time.sleep(0.25)
    menu = Tab(f"chrome-extension://{eid}/popup.html")
    menu.wait(1.5)
    menu.js("chrome.storage.local.set({all: true})")  # the "Tag everything" switch, so that real pictures get their tag too
    {"demo": demo, "youtube": youtube, "real": real}[part](Tab())
finally:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
