"""Voice scan: does this speech sound cloned or synthetic?

Model: our_voice/, which is Tamarillo/voice-deepfake-guard-base (Apache 2.0) trained further by us in bench/train_voice.py, so that it
still works on call sound and on a voice coming out of a loudspeaker.
A small speech finder (Silero VAD, MIT) runs first, so music, noise and silence are never judged.
"""
import offline  # noqa: F401, I001  must come before the model libraries
import json
import threading
from pathlib import Path

import numpy as np
import torch
from silero_vad import get_speech_timestamps, load_silero_vad
from transformers import AutoModelForAudioClassification

RATE = 16000
MIN_SPEECH = 2.0  # seconds; shorter clips are not judged
MAX_SPEECH = 8.0
VOICE_ID = Path(__file__).resolve().parent / "our_voice"
BANDS = json.loads((Path(__file__).resolve().parent / "voice_bands.json").read_text())


def voice_band(p):
    return "likely_ai" if p >= BANDS["likely_ai"] else "likely_real" if p <= BANDS["likely_real"] else "unverified"


class VoiceDetector:
    name = "our voice model"

    def __init__(self, device="cuda" if torch.cuda.is_available() else "cpu"):
        self.device = device
        self.model = AutoModelForAudioClassification.from_pretrained(VOICE_ID, dtype=torch.float32).to(device).eval()
        self.fake = next(i for i, n in self.model.config.id2label.items() if n.lower() == "fake")
        self.vad = load_silero_vad()
        self._lock = threading.Lock()

    def speech(self, wav):
        """Only the parts with someone talking, joined together."""
        with self._lock:
            parts = get_speech_timestamps(torch.from_numpy(wav), self.vad, sampling_rate=RATE)
        return np.concatenate([wav[p["start"] : p["end"]] for p in parts]) if parts else wav[:0]

    @torch.no_grad()
    def score(self, wav, calibrated=True):
        """wav: mono float32 at 16 kHz -> probability that the voice is synthetic."""
        wav = wav[: int(MAX_SPEECH * RATE)]
        x = torch.from_numpy((wav - wav.mean()) / np.sqrt(wav.var() + 1e-7))[None].to(self.device)
        with self._lock:
            logits = self.model(x).logits[0].float()
        raw = torch.log_softmax(logits, 0)[self.fake] - torch.log_softmax(logits, 0)[1 - self.fake]
        if not calibrated:
            return torch.sigmoid(raw).item()
        # Turns the raw score into a probability; fitted by bench/finish_voice.py on recordings kept apart for it.
        return torch.sigmoid(raw * BANDS["scale"] + BANDS["shift"]).item()

    def judge(self, wav):
        s = self.speech(wav)
        secs = len(s) / RATE
        if secs < MIN_SPEECH:
            return {"p": None, "band": None, "speech_seconds": round(secs, 1), "reason": "Not enough speech to judge"}
        p = self.score(s)
        return {"p": round(p, 4), "band": voice_band(p), "speech_seconds": round(secs, 1), "reason": None}
