"""Open demo/hostile.html in a throwaway Edge profile while the engine is off, then on, and swap a picture under its tag."""
import base64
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
url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8800/hostile.html"
out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(tempfile.gettempdir())
prof = tempfile.mkdtemp(prefix="rc-edge-")
ext = str(ROOT / "extension")
p = subprocess.Popen([EDGE, "--headless=new", "--remote-debugging-port=9333", f"--user-data-dir={prof}", f"--load-extension={ext}",
                      f"--disable-extensions-except={ext}", "--no-first-run", "--window-size=1200,900", "about:blank"])
try:
    for _ in range(40):
        try:
            tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9333/json"))
            break
        except OSError:
            time.sleep(0.25)
    print([(t["type"], t["url"][:60]) for t in tabs])
    ws = connect(next(t for t in tabs if t["type"] == "page")["webSocketDebuggerUrl"], max_size=None)
    n = 0

    def call(m, **a):
        global n
        n += 1
        ws.send(json.dumps({"id": n, "method": m, "params": a}))
        while True:
            r = json.loads(ws.recv(timeout=20))
            if r.get("id") == n:
                return r.get("result", r)

    def shot(name):
        (out / name).write_bytes(base64.b64decode(call("Page.captureScreenshot", format="png")["data"]))

    call("Page.enable")
    call("Page.navigate", url=url)
    time.sleep(5)
    shot("e1.png")  # engine off
    for _ in range(60):
        try:
            urllib.request.urlopen("http://127.0.0.1:8756/health", timeout=1)
            break
        except OSError:
            time.sleep(1)
    time.sleep(14)
    shot("e2.png")  # engine back: tags must appear without a reload
    call("Runtime.evaluate", expression="swap.src='media/p15.jpg'")
    time.sleep(5)
    shot("e3.png")  # the first picture is now an AI one
    for i in range(12):
        call("Input.dispatchMouseEvent", type="mouseWheel", x=600, y=500, deltaX=0, deltaY=2500 if i % 2 else -2200)
        time.sleep(0.1)
    time.sleep(3)
    t = time.time()
    r = call("Runtime.evaluate", expression="new Promise(d=>{let n=0,s=performance.now(),l=s,m=0;const f=()=>{const t=performance.now();m=Math.max(m,t-l);l=t;n++;t-s<2000?requestAnimationFrame(f):d(JSON.stringify({fps:Math.round(n/2),worst_ms:Math.round(m)}))};f()})", awaitPromise=True)
    print("page smoothness", r["result"].get("value"))
finally:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    time.sleep(1)
    shutil.rmtree(prof, ignore_errors=True)
