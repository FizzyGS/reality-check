"""How the text check behaves on short passages: the same texts cut to the first N words."""
import json
import sys
from pathlib import Path

import numpy as np
from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
from text import TextDetector

D = Path(snapshot_download("textsightai/ai-text-detection-benchmark-2026", repo_type="dataset")) / "data"
read = lambda f: [json.loads(l)["text"] for l in open(D / f"{f}.jsonl", encoding="utf8")]
rng = np.random.default_rng(4)
human = [t for f in ("human_wikipedia_pre2022", "human_pmc_ccby_nonanglophone") for t in rng.permutation(read(f))[:75]]
ai = read("ai_generated_2026-09-29")
det = TextDetector()
out = {}
for n in (50, 80, 120, 160, 200, 250):
    s = {}
    for k, texts in (("human", human), ("ai", ai)):
        cut = [" ".join(t.split()[:n]) for t in texts if len(t.split()) >= n]
        s[k] = np.array([det.score(c) for c in cut])
    out[n] = {"human texts": len(s["human"]), "ai texts": len(s["ai"])}
    for hi in (0.998, 0.9995, 0.9998, 0.9999):
        out[n][f"at {hi}"] = f"human flagged {(s['human'] >= hi).mean():.1%}, AI caught {(s['ai'] >= hi).mean():.0%}"
    out[n]["AI called no signs"] = f"{(s['ai'] <= 0.2).mean():.0%}"
    print(n, out[n], flush=True)
(ROOT / "results_text_length.json").write_text(json.dumps(out, indent=2))
