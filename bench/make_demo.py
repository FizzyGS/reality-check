"""Pick held-out pictures for the demo feed. Writes demo/media/*.jpg and demo/answers.json (the true labels).

The page itself never shows the true labels, so the demo is a fair test.
"""
import json
import re
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from benchmark import sample

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "demo"
SRC = ROOT / "data/reddit_test0.parquet"
GOOD = re.compile(r"\b(city|street|building|mountain|landscape|car|food|cat|dog|bird|beach|kitchen|garden|bridge|train|plane|market|sunset|portrait)", re.I)
BAD = re.compile(r"nude|naked|bikini|lingerie|underwear|topless|bra\b|breast|cleavage|blood|gun|weapon|corpse|swimsuit|sensual|shirtless|anime|cartoon|illustration|screenshot|meme|text", re.I)

caps = pq.read_table(SRC, columns=["prompt"])["prompt"].to_pylist()
want, got, answers = {0: 14, 1: 14}, {0: 0, 1: 0}, {}
for i, img, lab, _, typ in sample(SRC, 800):
    cap = caps[i] or ""
    if got[lab] >= want[lab] or not GOOD.search(cap) or BAD.search(cap) or min(img.size) < 500:
        continue
    if not 0.6 < img.width / img.height < 1.9:
        continue
    img.thumbnail((1400, 1400))
    name = f"p{len(answers):02d}.jpg"
    img.save(OUT / "media" / name, "JPEG", quality=92)
    answers[name] = {"truth": "ai" if lab else "real", "row": i, "type": typ, "caption": cap[:160]}
    got[lab] += 1
    if got == want:
        break
(OUT / "answers.json").write_text(json.dumps(answers, indent=1))
print(got)
