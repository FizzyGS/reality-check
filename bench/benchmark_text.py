"""Compare two open text detectors on TextSight's 2026 control set: writing from before ChatGPT against five 2026 language models."""
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("USE_HUB_KERNELS", "NO")
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from huggingface_hub import snapshot_download
from sklearn.metrics import roc_auc_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
from text import TextDetector

D = Path(snapshot_download("textsightai/ai-text-detection-benchmark-2026", repo_type="dataset")) / "data"
rows = []
for f, y in (("human_wikipedia_pre2022", 0), ("human_pmc_ccby_nonanglophone", 0), ("ai_generated_2026-09-29", 1)):
    for line in open(D / f"{f}.jsonl", encoding="utf8"):
        r = json.loads(line)
        rows.append((r["text"], y, r["source"]))
y = np.array([r[1] for r in rows])

tropa = TextDetector()
tok = AutoTokenizer.from_pretrained("Oxidane/tmr-ai-text-detector")
tmr = AutoModelForSequenceClassification.from_pretrained("Oxidane/tmr-ai-text-detector").cuda().eval()


@torch.no_grad()
def run(name, texts, batch=4):
    """Passages of similar length go together, so little time is spent on padding."""
    p = np.zeros(len(texts))
    order = np.argsort([len(t) for t in texts])
    for i in range(0, len(order), batch):
        ids = order[i : i + batch]
        part = [texts[k] for k in ids]
        with torch.autocast("cuda", torch.bfloat16):
            if name == "tmr":
                x = tok(part, truncation=True, max_length=512, padding=True, return_tensors="pt").to("cuda")
                q = torch.softmax(tmr(**x).logits.float(), -1)[:, 1]
            else:
                x = tropa.tok(part, truncation=True, max_length=768, padding=True, return_tensors="pt").to("cuda")
                q = 1 - torch.softmax(tropa.net(x["input_ids"], x["attention_mask"]).float(), -1)[:, 0]
        p[ids] = q.cpu().numpy()
    return p


out = {"human": int((y == 0).sum()), "ai": int(y.sum())}
save = {"y": y, "src": np.array([r[2] for r in rows])}
for name in ("tropa-mini", "tmr"):
    p = run(name, [r[0] for r in rows])
    save[name] = p
    cut = np.quantile(p[y == 0], 0.99)
    per = defaultdict(list)
    for (_, yy, s), q in zip(rows, p):
        if yy:
            per[s].append(q)
    out[name] = {
        "auc": round(roc_auc_score(y, p), 4),
        "caught_at_1pct_false_alarms": round((p[y == 1] > cut).mean(), 3),
        "that_threshold": round(float(cut), 4),
        "at_0.976": {"caught": round((p[y == 1] >= 0.976).mean(), 3), "human_flagged": round((p[y == 0] >= 0.976).mean(), 4)},
        "at_0.5": {"caught": round((p[y == 1] >= 0.5).mean(), 3), "human_flagged": round((p[y == 0] >= 0.5).mean(), 4)},
        "caught_per_model_at_0.976": {k: f"{sum(q >= 0.976 for q in v)}/{len(v)}" for k, v in per.items()},
    }
np.savez(ROOT / "scores_text.npz", **save)
(ROOT / "results_text.json").write_text(json.dumps(out, indent=2, default=float))
print(json.dumps(out, indent=1, default=float))
