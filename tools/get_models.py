"""Downloads every model the engine needs: ours from the GitHub release, the ready-made ones from Hugging Face."""
import hashlib
import os
import shutil
import urllib.request
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "0"
from huggingface_hub import snapshot_download  # noqa: E402

ENGINE = Path(__file__).resolve().parent.parent / "engine"
RELEASE = "https://github.com/FizzyGS/reality-check/releases/download/v0.4/"
OURS = {
    "picture-large.pt": ("our_model/big.pt", "1b5d6c9e60a1b9204d65d68b9b94faccf922c8f23f6c1c9f437a1b167f2fd627"),
    "picture-small.safetensors": ("our_model/model.safetensors", "c7122e584290e6efc546cd4517c5852f2ad1cdbbe116e02c1282c65b2a27c4a6"),
    "voice.safetensors": ("our_voice/model.safetensors", "189cf12fc57457df9a745c8f14acf56e40e45945a29b516555fee1aa3f7165cf"),
}
READY_MADE = ["abacusai/Smaug-AI-Image-Detector", "wasitaigeneratedcom/tropa-mini-ai-text-detector"]


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


for name, (place, want) in OURS.items():
    to = ENGINE / place
    if to.exists() and digest(to) == want:
        print("already here:", place)
        continue
    print("downloading", name, flush=True)
    part = to.with_name(to.name + ".part")
    with urllib.request.urlopen(RELEASE + name) as r, open(part, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    if digest(part) != want:
        part.unlink()
        raise SystemExit(f"{name} did not arrive correctly. Run this again.")
    part.replace(to)
for model in READY_MADE:
    print("downloading", model, flush=True)
    snapshot_download(model)
