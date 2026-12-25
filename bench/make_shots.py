"""Takes the pictures of the PC tool for the video: 3840x2160, the real extension with the real engine on our own demo page.

Usage: python bench/make_shots.py <output folder> <voice.wav for the call page>
       python bench/make_shots.py <output folder> call      (the call in a browser tab; a stand-in microphone would block it)
"""
import base64
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parent.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
CALL = sys.argv[2] == "call"
PORT = 9336 if CALL else 9337
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
ext = str(ROOT / "extension")
eid = "".join(chr(97 + int(c, 16)) for c in hashlib.sha256(ext.encode("utf-16le")).hexdigest()[:32])
SITE = "http://127.0.0.1:8800/show.html?"
p = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={tempfile.mkdtemp(prefix='rc-edge-')}",
                      f"--load-extension={ext}", f"--disable-extensions-except={ext}", f"--allowlisted-extension-id={eid}", "--no-first-run",
                      "--window-size=1300,860", "--autoplay-policy=no-user-gesture-required", "--disable-audio-output", "--hide-scrollbars",
                      *([] if CALL else ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={sys.argv[2]}"]), "about:blank"])


class Tab:
    def __init__(self, url, w=1280, h=720, scale=3):
        r = urllib.request.Request(f"http://127.0.0.1:{PORT}/json/new?about:blank", method="PUT")
        self.ws, self.n = connect(json.load(urllib.request.urlopen(r))["webSocketDebuggerUrl"], max_size=None), 0
        self.call("Page.enable")
        self.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=scale, mobile=False)
        self.call("Page.bringToFront")
        self.go(url)

    def go(self, url):
        self.call("Page.navigate", url=url)

    def call(self, m, **a):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": m, "params": a}))
        while (r := json.loads(self.ws.recv(timeout=40))).get("id") != self.n:
            pass
        return r.get("result", r)

    def js(self, code):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True, userGesture=True)
        return r["result"].get("value", r.get("exceptionDetails", {}).get("exception", {}).get("description"))

    def mouse(self, x, y, *kinds):
        for k in kinds or ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=k, x=x, y=y, button="none" if k == "mouseMoved" and not kinds[1:] else "left", clickCount=1)

    def shot(self, name):
        self.call("Page.bringToFront")
        (out / f"{name}.png").write_bytes(base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"]))
        print(name, flush=True)


def tag(page, i=0):
    r = json.loads(page.js(f"JSON.stringify(document.querySelectorAll('img,video')[{i}].getBoundingClientRect())"))
    page.mouse(r["x"] + 40, r["y"] + 22)  # the tag in the corner of the picture


def call_in_tab():
    menu = Tab(f"chrome-extension://{eid}/popup.html", 340, 640)
    time.sleep(1)
    page = Tab(SITE + "call=s_01")
    time.sleep(2)
    print(menu.js("""(async()=>{const t=(await chrome.tabs.query({})).find(t=>t.url.includes('call=s_01'));
      const stream=await chrome.tabCapture.getMediaStreamId({targetTabId:t.id});
      return JSON.stringify(await chrome.runtime.sendMessage({type:'call-start',stream,tab:t.id}))})()"""))
    page.call("Page.bringToFront")
    time.sleep(1.5)
    page.shot("pc-call-checking")
    time.sleep(22)
    page.shot("pc-call-ai-voice")
    menu.js("chrome.runtime.sendMessage({type:'call-stop'})")


try:
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json")
            break
        except OSError:
            time.sleep(0.25)
    if CALL:
        call_in_tab()
        sys.exit()
    menu = Tab(f"chrome-extension://{eid}/popup.html", 340, 640)
    time.sleep(1.5)
    menu.shot("pc-menu")
    choose = lambda **v: menu.js(f"chrome.storage.local.set({json.dumps(v)})")

    page = Tab(SITE + "one=p27")
    time.sleep(5)
    page.shot("pc-real-photo-no-tag-pill-resting")
    page.mouse(640, 24, "mouseMoved")
    time.sleep(1)
    page.shot("pc-pill-active")
    page.mouse(200, 600, "mouseMoved")

    for name, word in (("p14", "lightbulb"), ("p19", "cats"), ("p02", "carriage")):
        page.go(SITE + "one=" + name)
        time.sleep(3.5)
        page.shot(f"pc-ai-found-{word}")
        tag(page)
        time.sleep(1)
        page.shot(f"pc-ai-details-{word}")
    page.go(SITE + "one=v_00")
    time.sleep(9)
    page.shot("pc-ai-video")
    tag(page)
    time.sleep(1)
    page.shot("pc-ai-video-details")

    mixed = "p14,p00,p19,p18,p02,p21,p16,p04,p11,p24,p23,p05"
    page.go(SITE + "grid=" + mixed)
    time.sleep(16)
    page.mouse(200, 700, "mouseMoved")
    page.shot("pc-grid-tag-only-ai")
    choose(all=True)
    time.sleep(1.5)
    page.shot("pc-grid-tag-everything")
    page.js("scrollTo(0, 620)")
    time.sleep(6)
    page.shot("pc-grid-tag-everything-2")
    page.go(SITE + "one=p21")
    time.sleep(4)
    page.shot("pc-real-photo-tagged")
    tag(page)
    time.sleep(1)
    page.shot("pc-real-photo-details")
    choose(all=False)

    # cut-outs with a see-through background, to lay over a video
    page.go(SITE + "clear")
    page.call("Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0})
    page.mouse(640, 400, "mouseMoved")
    time.sleep(4.5)
    page.shot("cutout-pill-resting")
    page.mouse(640, 24, "mouseMoved")
    time.sleep(1.2)
    page.shot("cutout-pill-active")
    page.call("Emulation.setDefaultBackgroundColorOverride")

    page.go(SITE + "text=ai")
    time.sleep(2)
    r = json.loads(page.js("JSON.stringify(document.getElementById('t').getBoundingClientRect())"))
    x, y = r["x"] + r["width"] - 260, min(640, r["y"] + r["height"] - 14)
    page.mouse(r["x"] + 1, r["y"] + 14, "mousePressed", "mouseMoved")
    page.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="left")
    page.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
    time.sleep(0.8)
    page.shot("pc-text-button")
    page.mouse(x + 60, y + 30)
    time.sleep(2.5)
    page.shot("pc-text-result")

    mic = Tab(f"chrome-extension://{eid}/mic.html")
    time.sleep(1.5)
    mic.shot("pc-phone-call-start")
    mic.js("document.getElementById('agree').click()")
    mic.js("document.getElementById('go').click()")
    time.sleep(4)
    mic.shot("pc-phone-call-listening")
    time.sleep(15)
    mic.shot("pc-phone-call-ai-voice")
finally:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
