"""Send every demo picture to the running engine, as a file and as a phone-sized copy, and compare with the truth."""
import io
import json
import urllib.request
from pathlib import Path

from PIL import Image

DEMO = Path(__file__).resolve().parent.parent / "demo"


def scan(raw, source):
    mark = "x7f3"
    body = (f'--{mark}\r\nContent-Disposition: form-data; name="source"\r\n\r\n{source}\r\n--{mark}\r\nContent-Disposition: '
            f'form-data; name="files"; filename="a.jpg"\r\nContent-Type: image/jpeg\r\n\r\n').encode() + raw + f"\r\n--{mark}--\r\n".encode()
    q = urllib.request.Request("http://127.0.0.1:8756/scan", body, {"Content-Type": f"multipart/form-data; boundary={mark}"})
    d = json.load(urllib.request.urlopen(q))
    return d["results"][0], d["ms"]


feed = json.loads((DEMO / "feed.js").read_text().split("=", 1)[1].rstrip(";\n"))
truth = json.loads((DEMO / "answers.json").read_text())
times = []
for i, f in enumerate(feed, 1):
    if not f.endswith(".jpg"):
        continue
    raw = (DEMO / "media" / f).read_bytes()
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    im = im.resize((846, round(im.height * 846 / im.width)), Image.BILINEAR)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=92)
    (r, ms), (s, ms2) = scan(raw, "file"), scan(b.getvalue(), "screen")
    times += [ms, ms2]
    t = truth[f]["truth"]
    bad = "" if (s["band"] == "likely_ai") == (t == "ai") else "  <-- wrong"
    print(f"post {i:2} {f} {t:4} file {r['p']:.3f} phone {s['p']:.3f} {s['band']}{bad}")
print("average ms per picture:", sum(times) // len(times))
