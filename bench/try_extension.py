"""Open the demo feed in a throwaway Edge profile with the extension loaded, scroll, and save screenshots."""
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
url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8800/"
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
    def click(x, y):
        for k in ("mousePressed", "mouseReleased"):
            call("Input.dispatchMouseEvent", type=k, x=x, y=y, button="left", clickCount=1)

    for i in range(14):  # the short alert
        time.sleep(1)
        shot("e1.png")
        if i > 2 and call("Runtime.evaluate", expression="1") and i == 5:
            break
    time.sleep(8)
    shot("e2.png")  # at rest: only the heartbeat
    call("Runtime.evaluate", expression="scrollTo(0,0)")
    r = call("Runtime.evaluate", expression="JSON.stringify(document.querySelector('img').getBoundingClientRect())")["result"]["value"]
    r = json.loads(r)
    time.sleep(1)
    click(r["x"] + 40, r["y"] + 22)  # a click on a tag opens the card
    time.sleep(1)
    shot("e3.png")
finally:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    time.sleep(1)
    shutil.rmtree(prof, ignore_errors=True)
