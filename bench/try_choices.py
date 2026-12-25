"""Checks the choices in the extension: tag only AI, tag everything, click the pill away, alerts that go quiet, a switched-off site, the menu
and the phone-call page. Usage: python bench/try_choices.py <folder for screenshots>"""
import base64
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
out = Path(sys.argv[1])
ext = str(ROOT / "extension")
p = subprocess.Popen([EDGE, "--headless=new", "--remote-debugging-port=9335", f"--user-data-dir={tempfile.mkdtemp(prefix='rc-edge-')}",
                      f"--load-extension={ext}", f"--disable-extensions-except={ext}", "--no-first-run", "--window-size=1100,800",
                      "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                      f"--use-file-for-fake-audio-capture={out / 'voice.wav'}", "--disable-audio-output", "about:blank"])


def targets():
    return json.load(urllib.request.urlopen("http://127.0.0.1:9335/json"))


class Page:
    def __init__(self, t):
        self.ws, self.n = connect(t["webSocketDebuggerUrl"], max_size=None), 0

    def call(self, m, **a):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": m, "params": a}))
        while True:
            r = json.loads(self.ws.recv(timeout=30))
            if r.get("id") == self.n:
                return r.get("result", r)

    def js(self, code):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        return r["result"].get("value", r.get("exceptionDetails", {}).get("text"))

    def shot(self, name):
        (out / f"{name}.png").write_bytes(base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"]))

    def click(self, x, y):
        for k in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=k, x=x, y=y, button="left", clickCount=1)


try:
    for _ in range(60):
        try:
            tabs = targets()
            break
        except OSError:
            time.sleep(0.25)
    page = Page(next(t for t in tabs if t["type"] == "page"))
    page.call("Page.navigate", url="http://127.0.0.1:8800/hostile.html")
    time.sleep(9)
    page.shot("k1")  # only AI is tagged
    # Edge has background pages of its own, so ask each one for its name.
    ours = next(t for t in targets() if t["type"] == "service_worker" and Page(t).js("chrome.runtime.getManifest().name") == "Reality Check")
    home = ours["url"].rsplit("/", 1)[0]

    def tab(name):
        return Page(json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:9335/json/new?{home}/{name}", method="PUT"))))

    menu = tab("popup.html")
    time.sleep(1.5)
    menu.shot("k2")
    get = "chrome.storage.local.get().then(JSON.stringify)"
    page.call("Page.bringToFront")
    time.sleep(11)  # until the alerts are over
    page.click(page.js("innerWidth/2"), 24)
    time.sleep(1)
    print("after a click on the resting pill:", menu.js(get))
    page.shot("k3")
    menu.js("document.querySelector('[data-all=true]').click()")
    time.sleep(1.5)
    page.shot("k4")  # everything is tagged, pill still away
    menu.js("chrome.storage.local.set({off: ['127.0.0.1']})")
    time.sleep(1)
    page.shot("k5")  # nothing at all
    print("at the end:", menu.js(get))
    mic = tab("mic.html")
    time.sleep(1)
    print("start is locked until agreed:", mic.js("document.getElementById('go').disabled"))
    mic.js("document.getElementById('agree').click()")
    mic.call("Runtime.evaluate", expression="document.getElementById('go').click()", userGesture=True)
    for _ in range(6):
        time.sleep(3.5)
        print("call page:", mic.js("document.getElementById('title').textContent + ' | ' + document.getElementById('sub').textContent"), flush=True)
    mic.shot("k6")
finally:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
