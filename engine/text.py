"""Text check: was this English passage written by a language model?

Model: wasitaigeneratedcom/tropa-mini-ai-text-detector (Apache 2.0), DeBERTa-v3-large.
Only runs when a person selects a passage and asks. Text detectors miss the newest language models and can wrongly
accuse people who write in simple or second-language English, so there is never an automatic label for text.
"""
import offline  # noqa: F401, I001  must come before the model libraries
import json
import re
import threading
from pathlib import Path

import torch
from huggingface_hub import hf_hub_download
from safetensors.torch import load_file
from torch import nn
from transformers import AutoConfig, AutoModel, AutoTokenizer

TEXT_ID = "wasitaigeneratedcom/tropa-mini-ai-text-detector"
BANDS = json.loads((Path(__file__).resolve().parent / "text_bands.json").read_text())
MIN_WORDS = BANDS["min_words"]  # measured in bench/text_length.py: at 50 words it caught 5% and accused 7% of people


def text_band(p, words):
    """Passages under short_words need a higher score, because people are wrongly flagged more often there."""
    edge = BANDS["short_likely_ai"] if words < BANDS["short_words"] else BANDS["likely_ai"]
    return "likely_ai" if p >= edge else "likely_real" if p <= BANDS["likely_real"] else "unverified"


class _Net(nn.Module):
    def __init__(self, config):
        super().__init__()
        self.model = AutoModel.from_config(config)
        self.classifier = nn.Linear(config.hidden_size, config.detector_num_labels)

    def forward(self, input_ids, attention_mask):
        h = self.model(input_ids, attention_mask=attention_mask)[0]
        mask = attention_mask.unsqueeze(-1).to(h.dtype)
        return self.classifier((h * mask).sum(1) / mask.sum(1))


class TextDetector:
    name = "tropa-mini"

    def __init__(self, device="cuda" if torch.cuda.is_available() else "cpu"):
        self.device = device
        self.tok = AutoTokenizer.from_pretrained(TEXT_ID)
        self.net = _Net(AutoConfig.from_pretrained(TEXT_ID))
        self.net.load_state_dict(load_file(hf_hub_download(TEXT_ID, "model.safetensors")))
        self.net.to(device).float().eval()
        self._lock = threading.Lock()

    @torch.no_grad()
    def score(self, text):
        """Probability that the passage is not purely human-written (AI, AI-edited or 'humanized' AI)."""
        x = self.tok(text, truncation=True, max_length=768, return_tensors="pt").to(self.device)
        with self._lock:
            logits = self.net(x["input_ids"], x["attention_mask"])[0].float()
        return 1 - torch.softmax(logits, 0)[0].item()

    def judge(self, text):
        text = re.sub(r"\s+", " ", text).strip()
        words = len(text.split())
        if words < MIN_WORDS:
            return {"p": None, "band": None, "words": words, "reason": f"Too short to judge, needs at least {MIN_WORDS} words"}
        letters = [c for c in text if c.isalpha()]
        if sum(c.isascii() for c in letters) < 0.9 * len(letters):
            return {"p": None, "band": None, "words": words, "reason": "Only English text can be checked"}
        p = self.score(text)
        return {"p": round(p, 4), "band": text_band(p, words), "words": words, "reason": None}
