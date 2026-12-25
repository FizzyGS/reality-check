"""Hands out the app, and nothing else, to a phone on the same Wi-Fi or on the laptop's own hotspot. Says who fetched it.

    engine\\.venv\\Scripts\\python.exe tools\\serve_app.py

Open the address it prints in the phone's browser. Every build gets its own file name, so the phone never offers an old download.
"""
import http.server
import shutil
import socket
import time
from pathlib import Path

APK = Path(__file__).resolve().parent.parent / "Reality Check.apk"


def name():
    return time.strftime("RealityCheck-%d-%H%M.apk", time.localtime(APK.stat().st_mtime))


def page():
    return f"""<!doctype html><meta name=viewport content="width=device-width"><title>Reality Check</title>
<body style="background:#07101F;color:#fff;font:20px sans-serif;text-align:center;padding-top:25vh"><h2>Reality Check</h2>
<a href="/{name()}" style="background:#3EA6FF;color:#07101F;padding:18px 34px;border-radius:40px;text-decoration:none;font-weight:bold">Download the app</a>
<p style="color:#9DB0CC;font-size:15px">{name()}</p></body>""".encode()


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/" + name()):
            return self.send_error(404)
        app = self.path != "/"
        body = None if app else page()
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.android.package-archive" if app else "text/html")
        self.send_header("Content-Length", str(APK.stat().st_size if app else len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if app:
            with open(APK, "rb") as f:
                shutil.copyfileobj(f, self.wfile, 1 << 20)
        else:
            self.wfile.write(body)
        print(time.strftime("%H:%M:%S"), "app downloaded by" if app else "page opened by", self.client_address[0], flush=True)

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
        print(f"  http://{ip}:8000", flush=True)
    http.server.ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
