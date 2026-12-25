"""Play named demo clips in a throwaway Edge profile with the extension loaded, and save screenshots over time.

Usage: try_clips.py <output folder> s_01.mp4 [more clips]
"""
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
out = Path(sys.argv[1])
prof = tempfile.mkdtemp(prefix="rc-edge-")
ext = str(ROOT / "extension")
p = subprocess.Popen([EDGE, "--headless=new", "--remote-debugging-port=9334", f"--user-data-dir={prof}", f"--load-extension={ext}",
                      f"--disable-extensions-except={ext}", "--no-first-run", "--window-size=700,900", "--mute-audio",
                      "--autoplay-policy=no-user-gesture-required", "about:blank"])
try:
    for _ in range(40):
        try:
            tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9334/json"))
            break
        except OSError:
            time.sleep(0.25)
    ws = connect(next(t for t in tabs if t["type"] == "page")["webSocketDebuggerUrl"], max_size=None)
    n = 0

    def call(m, **a):
        global n
        n += 1
        ws.send(json.dumps({"id": n, "method": m, "params": a}))
        while True:
            r = json.loads(ws.recv(timeout=20))
            if r.get("method") in ("Runtime.exceptionThrown", "Log.entryAdded"):
                print(json.dumps(r["params"])[:400])
            if r.get("id") == n:
                return r.get("result", r)

    for d in ("Page", "Runtime", "Log", "Network"):
        call(d + ".enable")
    call("Network.setCacheDisabled", cacheDisabled=True)
    for clip in sys.argv[2:]:
        call("Page.navigate", url=f"http://127.0.0.1:8800/clips.html?{clip}")
        for s in (6, 7):
            time.sleep(s)
            (out / f"{clip[:4]}_{s}.png").write_bytes(base64.b64decode(call("Page.captureScreenshot", format="png")["data"]))
        print(clip, call("Runtime.evaluate", expression="(v=>v.currentTime+' '+v.paused+' '+v.videoWidth)(document.querySelector('video'))")["result"].get("value"))
finally:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    time.sleep(1)
    shutil.rmtree(prof, ignore_errors=True)
