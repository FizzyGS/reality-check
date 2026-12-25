"""Voices from outside the training collection: real selfie videos and Sora 2 / Veo 3 clips. Old model against new model."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForAudioClassification

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
sys.path.insert(0, str(ROOT))
from train_voice import BASE, RATE, opus, speaker
from voice import VoiceDetector

b = json.loads((ROOT.parent / "engine/voice_bands.json").read_text())
det = VoiceDetector()
old = AutoModelForAudioClassification.from_pretrained(BASE).cuda().eval()
new = AutoModelForAudioClassification.from_pretrained(ROOT / "voice_call", dtype=torch.float32).cuda().eval()


@torch.no_grad()
def p(model, w, scale, shift):
    x = torch.from_numpy((w - w.mean()) / np.sqrt(w.var() + 1e-7)).float()[None].cuda()
    l = model(x).logits[0].float()
    return torch.sigmoid((l[det.fake] - l[1 - det.fake]) * scale + shift).item()


out = {}
for f in sorted((ROOT / "data/video").glob("*.m*")) + sorted((ROOT.parent / "demo/media").glob("s_*.mp4")):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-ac", "1", "-ar", str(RATE), "-t", "40", "-f", "f32le", "-"], capture_output=True).stdout
    w = np.frombuffer(raw, np.float32).copy()
    s = det.speech(w) if len(w) > RATE else w[:0]
    if len(s) < 2 * RATE:
        continue
    r = []
    for i in range(0, min(len(s), 30 * RATE), 6 * RATE):
        c = s[i : i + 6 * RATE]
        if len(c) < 2 * RATE:
            continue
        sp = speaker(opus(c), np.random.default_rng(i), 14, 0.35, 30)
        r.append([p(old, c, 2.5575, 12.2472), p(new, c, b["scale"], b["shift"]), p(old, sp, 2.5575, 12.2472), p(new, sp, b["scale"], b["shift"])])
    r = np.array(r)
    out[f.name] = r.round(3).tolist()
    print(f"{f.name:22} {len(s) / RATE:5.1f}s  direct: old {r[:, 0].round(2)} new {r[:, 1].round(2)} | speaker: old {r[:, 2].round(2)} new {r[:, 3].round(2)}", flush=True)
(ROOT / "results_voice_outside.json").write_text(json.dumps({"columns": ["old direct", "new direct", "old speaker", "new speaker"], "clips": out}))
