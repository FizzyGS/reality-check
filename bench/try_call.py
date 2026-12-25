"""Test the PC call check and the text button: a clip plays in one tab as if it were a call, the extension listens to that tab.

Usage: try_call.py <output folder> s_01.mp4
Uses a throwaway headless Edge profile. The flag below replaces the click on the toolbar button that Chrome asks for in real use.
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
PORT = 9335
out, clip = Path(sys.argv[1]), sys.argv[2]
ext = str(ROOT / "extension")
eid = "".join(chr(97 + int(c, 16)) for c in hashlib.sha256(ext.encode("utf-16le")).hexdigest()[:32])
prof = tempfile.mkdtemp(prefix="rc-edge-")
p = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={prof}", f"--load-extension={ext}",
                      f"--disable-extensions-except={ext}", f"--allowlisted-extension-id={eid}", "--no-first-run", "--window-size=700,900",
                      "--autoplay-policy=no-user-gesture-required", "--disable-audio-output", "about:blank"])


class Tab:
    def __init__(self, url):
        r = urllib.request.Request(f"http://127.0.0.1:{PORT}/json/new?{url}", method="PUT")
        self.ws = connect(json.load(urllib.request.urlopen(r))["webSocketDebuggerUrl"], max_size=None)
        self.n = 0
        self.call("Page.enable")

    def call(self, m, **a):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": m, "params": a}))
        while (r := json.loads(self.ws.recv(timeout=25))).get("id") != self.n:
            pass
        return r.get("result", r)

    def js(self, code):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        return r["result"].get("value", r.get("exceptionDetails", {}).get("exception", {}).get("description"))

    def shot(self, name):
        self.call("Page.bringToFront")
        (out / name).write_bytes(base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"]))


try:
    for _ in range(40):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json")
            break
        except OSError:
            time.sleep(0.25)
    page = Tab(f"http://127.0.0.1:8800/clips.html?{clip}")
    time.sleep(3)
    pop = Tab(f"chrome-extension://{eid}/popup.html")
    time.sleep(1)
    pop.call("Emulation.setDeviceMetricsOverride", width=320, height=520, deviceScaleFactor=2, mobile=False)
    pop.shot("popup.png")
    print("start:", pop.js("""(async()=>{const t=(await chrome.tabs.query({})).find(t=>t.url.includes('clips.html'));
      const stream=await chrome.tabCapture.getMediaStreamId({targetTabId:t.id});
      return JSON.stringify(await chrome.runtime.sendMessage({type:'call-start',stream,tab:t.id}))})()"""))
    page.call("Page.bringToFront")
    time.sleep(1)
    page.shot("call1.png")
    time.sleep(24)
    page.shot("call2.png")
    off = [t for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json")) if "listen.html" in t["url"]]
    if off:
        page2 = Tab.__new__(Tab)
        page2.ws, page2.n = connect(off[0]["webSocketDebuggerUrl"], max_size=None), 0
        print("sound:", page2.js("""(async()=>{const a=keep.ctx.createAnalyser();keep.source.connect(a);const b=new Float32Array(2048);let m=0;
          for(let i=0;i<10;i++){await new Promise(r=>setTimeout(r,100));a.getFloatTimeDomainData(b);m=Math.max(m,...b)}return keep.ctx.state+' '+keep.out.state+' peak '+m.toFixed(4)})()"""))
    print("listening:", pop.js("chrome.runtime.sendMessage({type:'call-state'}).then(JSON.stringify)"))
    pop.js("chrome.runtime.sendMessage({type:'call-stop'})")
    print("after stop:", pop.js("(async()=>JSON.stringify([await chrome.runtime.sendMessage({type:'call-state'}), await chrome.offscreen.hasDocument()]))()"))
    # text: select a long passage with the mouse, then press the button
    words = "The committee reviewed the proposal carefully and found that several assumptions about cost and timing needed more evidence before work could begin. " * 9
    page.js(f"document.body.innerHTML='<p id=t style=\"margin:120px 40px;font:18px/1.6 Georgia\">{words}</p>'")
    page.call("Input.dispatchMouseEvent", type="mousePressed", x=45, y=130, button="left", clickCount=1)
    page.call("Input.dispatchMouseEvent", type="mouseMoved", x=600, y=700, button="left")
    page.call("Input.dispatchMouseEvent", type="mouseReleased", x=600, y=700, button="left", clickCount=1)
    time.sleep(1)
    page.shot("text1.png")
    page.call("Input.dispatchMouseEvent", type="mousePressed", x=590, y=743, button="left", clickCount=1)
    page.call("Input.dispatchMouseEvent", type="mouseReleased", x=590, y=743, button="left", clickCount=1)
    time.sleep(2)
    page.shot("text2.png")
finally:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    time.sleep(1)
    shutil.rmtree(prof, ignore_errors=True)
