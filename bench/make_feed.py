"""Shuffle the demo media into demo/feed.js and draw demo/sheet.png, an overview with nothing marked."""
import json
import random
from pathlib import Path

from PIL import Image

DEMO = Path(__file__).resolve().parent.parent / "demo"
names = sorted(json.loads((DEMO / "answers.json").read_text()))
sheet = Image.new("RGB", (1400, 205 * (len(names) // 7 + 1)), "white")
for i, f in enumerate(n for n in names if n.endswith(".jpg")):
    im = Image.open(DEMO / "media" / f)
    im.thumbnail((195, 195))
    sheet.paste(im, (i % 7 * 200, i // 7 * 205))
sheet.save(DEMO / "sheet.png")
random.Random(3).shuffle(names)
(DEMO / "feed.js").write_text("const FEED = " + json.dumps(names) + ";\n")
print(len(names), "posts")
