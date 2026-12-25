"""Layer 2: AI forensic scan for images.

LaptopDetector: Smaug-AI-Image-Detector (Abacus.AI, Apache 2.0), a fine-tuned vision transformer, on the GPU.
Each image is scored as up to three 528x528 crops; the crop scores are averaged into one probability.
PairDetector: that model together with the two we trained ourselves (our_scan.py, bench/train_mixed.py).
"""
import offline  # noqa: F401, I001  must come before the model libraries
import json
import math
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
from huggingface_hub import snapshot_download

from known import KnownFakes
from our_scan import OurScan, ai_part

SMAUG_ID = "abacusai/Smaug-AI-Image-Detector"
CROP, PATCH = 528, 16


class LaptopDetector:
    name = "Smaug-AI-Image-Detector"

    def __init__(self, device=None):
        path = snapshot_download(SMAUG_ID)
        sys.path.insert(0, path)
        from smaug_image_detect import SmaugImageDetect, views

        self._views = views
        self.model = SmaugImageDetect.from_pretrained(path, device=device)
        self.device = "cuda" if torch.cuda.is_available() and device in (None, "cuda") else "cpu"
        self._lock = threading.Lock()  # one GPU, one scan at a time
        self._frame = None

    def _features(self, crops):
        """Same tensors as the model's own processor, but cut into patches on the GPU.

        The stock processor works one crop at a time on the CPU and takes far longer than the model itself.
        Every crop has the same size, so all other inputs (token ids, positions) are identical and are made once.
        """
        if self._frame is None:
            f = self.model.st.preprocess([{"image": crops[0]}])
            self._frame = {k: (v.to(self.device) if torch.is_tensor(v) else v) for k, v in f.items()}
        n = len(crops)
        x = torch.from_numpy(np.stack([np.asarray(c, np.uint8) for c in crops])).to(self.device)
        g = CROP // PATCH
        x = x.view(n, g, PATCH, g, PATCH, 3).permute(0, 1, 3, 2, 4, 5).reshape(n, g * g, -1).float() / 255
        out = {}
        for k, v in self._frame.items():
            if k == "pixel_values":
                full = torch.zeros((n, *v.shape[1:]), dtype=v.dtype, device=self.device)
                full[:, : g * g] = x.to(v.dtype)
                out[k] = full
            elif torch.is_tensor(v) and v.shape[:1] == (1,):
                out[k] = v.expand(n, *v.shape[1:]).clone()
            else:
                out[k] = v
        return out

    @torch.no_grad()
    def score(self, images, crops=3, batch=12, stock=False):
        """List of PIL images -> list of dicts with the probability and the per-crop probabilities."""
        flat = [v for img in images for v in self._views(img, crops)]
        with self._lock:
            if stock:  # the slow original path, kept so a test can prove both give the same answer
                logits = self.model.st.encode([{"image": v} for v in flat], batch_size=batch, convert_to_tensor=True)
            else:
                logits = torch.cat(
                    [
                        self.model.st(self._features(flat[i : i + batch]))["sentence_embedding"]
                        for i in range(0, len(flat), batch)
                    ]
                )
            logits = logits.float().view(len(images), crops).cpu()
        probs = torch.sigmoid(logits.mean(1)).tolist()
        parts = torch.sigmoid(logits).tolist()
        return [{"p": p, "crops": c} for p, c in zip(probs, parts)]


class PairDetector:
    """Asks three models with equal votes and joins their answers. This is what the laptop engine runs.

    The ready-made big model is strong on clean files and almost never blames a real picture, but loses sight of
    compressed pictures and of AI pictures with text or real parts in them. Our two (our_scan.py) are trained on exactly
    those. known.py looks for copies of famous fakes next to that. The edges come from bench/fit_new.py.
    """

    name = "Smaug + our two models"

    def __init__(self):
        here = Path(__file__).resolve().parent
        self.big = LaptopDetector()
        self.device = self.big.device
        self.ours = OurScan(here / "our_model", self.device)
        self.known = KnownFakes(device=self.device)
        self.pool = ThreadPoolExecutor(4)
        self.w = json.loads((here / "combine.json").read_text())

    def score(self, images, known=True):
        """List of PIL images -> list of dicts with the joint probability, the separate ones, and what the tiles show."""
        big = self.big.score(images)
        with self.big._lock:
            small, large, tiles = self.ours(images)
            names = list(self.pool.map(self.known.find, images)) if known else [None] * len(images)
        out = []
        for b, s, m, t, n in zip(big, small, large, tiles, names):
            s, m = np.clip(s, -6.9, 6.9).mean(), np.clip(m, -6.9, 6.9).mean()
            q = np.mean([_logit(c) for c in b["crops"]]) + s + m
            p = _sigmoid(self.w["scale"] * q + self.w["shift"])
            ai, clean = ai_part(t)
            mixed = ai >= self.w["mixed_ai"] and clean >= self.w["mixed_clean"] and p > self.w["mixed_from"]
            out.append({"p": p, "big": b["p"], "ours": _sigmoid(s), "ours_big": _sigmoid(m), "crops": b["crops"], "ai_part": ai, "mixed": bool(mixed), "known": n})
        return out

    def score_video(self, images):
        """One video frame per picture, copied off a screen. Only our larger model answers here.

        On real TikTok videos the three-way vote called many real ones AI: old, squeezed, with captions and filters on top.
        The larger model alone kept nearly all AI and almost none of those (bench/tiktok_real.py). It is also much faster.
        """
        with self.big._lock:
            large = self.ours(images)[1]
            names = list(self.pool.map(self.known.find, images))
        return [{"p": _sigmoid(np.clip(m, -6.9, 6.9).mean()), "known": n} for m, n in zip(large, names)]


def _sigmoid(x):
    return float(1 / (1 + math.exp(-x)))


def _logit(p):
    p = min(0.999, max(0.001, p))
    return math.log(p / (1 - p))
