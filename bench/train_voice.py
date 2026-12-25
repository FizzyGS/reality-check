"""Teach the voice model about calls: echo from a loudspeaker, call codecs, small speakers, noise.

Starts from Tamarillo/voice-deepfake-guard-base (Apache 2.0). Data: garystafford/deepfake-audio-detection (CC BY 4.0).
Split by recording, not by clip: every recording is only in training, only in tuning, or only in the final test.
Echo and small speakers are simulated. Usage: train_voice.py <minutes>
"""
import collections
import io
import json
import pickle
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf
import soxr
import torch
from scipy.signal import butter, fftconvolve, sosfilt
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "engine"))
import offline  # noqa: E402, F401
from transformers import AutoModelForAudioClassification  # noqa: E402

RATE = 16000
BASE = "Tamarillo/voice-deepfake-guard-base"


# --- sound changes, all working on mono float32 at 16 kHz ---
def opus(w):
    f = io.BytesIO()
    sf.write(f, np.clip(w, -1, 1), RATE, format="OGG", subtype="OPUS")
    f.seek(0)
    x, r = sf.read(f, dtype="float32")
    return x if r == RATE else soxr.resample(x, r, RATE)


def phone(w):
    x = np.clip(soxr.resample(w, RATE, 8000), -1, 1)
    mu = np.round(np.sign(x) * np.log1p(255 * np.abs(x)) / np.log(256) * 127) / 127
    return soxr.resample((np.sign(mu) * (256 ** np.abs(mu) - 1) / 255).astype(np.float32), 8000, RATE)


def echo(w, rng, db, rt):
    """Room echo whose total energy is db below the direct sound, fading over rt seconds."""
    t = np.arange(int(min(rt * 1.2, 0.8) * RATE)) / RATE
    r = rng.normal(size=len(t)) * np.exp(-6.9 * t / rt)
    r *= 10 ** (-db / 20) / np.sqrt((r**2).sum())
    r[0] = 1
    return fftconvolve(w, r)[: len(w)]


def speaker(w, rng, db, rt, noise, lo=350, hi=7000):
    x = echo(sosfilt(butter(2, [lo, hi], "bandpass", fs=RATE, output="sos"), w), rng, db, rt)
    n = rng.normal(size=len(x))
    if rng.random() < 0.5:  # rumble instead of hiss
        n = sosfilt(butter(1, 800, "lowpass", fs=RATE, output="sos"), n)
        n /= n.std() + 1e-9
    return (x + n * np.sqrt((x**2).mean()) * 10 ** (-noise / 20)).astype(np.float32)


def augment(clip, rng):
    w = clip[("raw", "opus", "phone")[rng.integers(3)]].astype(np.float32) / 32768
    n = int(rng.uniform(2.5, 5) * RATE)
    if len(w) > n:
        a = rng.integers(len(w) - n)
        w = w[a : a + n]
    if rng.random() < 0.65:
        w = speaker(w, rng, rng.uniform(0, 22), rng.uniform(0.12, 0.7), rng.uniform(15, 45), rng.uniform(120, 500), rng.uniform(3400, 7600))
    return w


def prepare():
    out = ROOT / "data/voice/clips.pkl"
    if out.exists():
        return pickle.loads(out.read_bytes())
    rows = [r for f in ("v0", "v1") for r in pq.read_table(ROOT / f"data/voice/{f}.parquet").to_pylist()]

    def one(r):
        w, sr = sf.read(io.BytesIO(r["audio"]["bytes"]), dtype="float32")
        w = soxr.resample(w.mean(1) if w.ndim == 2 else w, sr, RATE)[: RATE * 12]
        q = lambda x: (np.clip(x, -1, 1) * 32767).astype(np.int16)
        name = Path(r["audio"]["path"]).name
        return {"y": r["label"], "name": name, "rec": "_".join(name.split("_")[:2]), "raw": q(w), "opus": q(opus(w)), "phone": q(phone(w))}

    with ThreadPoolExecutor(8) as pool:
        clips = list(pool.map(one, rows))
    out.write_bytes(pickle.dumps(clips))
    return clips


def split(clips):
    """Whole recordings go to one side. Shared out per generator so each side hears every generator, where it has enough recordings."""
    rng = np.random.default_rng(21)
    side = {}
    for src in sorted({c["name"][:2] for c in clips}):
        recs = sorted({c["rec"] for c in clips if c["name"][:2] == src})
        rng.shuffle(recs)
        k = max(1, round(len(recs) * 0.2)) if len(recs) >= 3 else 0
        for i, r in enumerate(recs):
            side[r] = "test" if i < k else "tune" if i < 2 * k else "train"
    return [side[c["rec"]] for c in clips]


def batch(ws):
    ws = [(w - w.mean()) / np.sqrt(w.var() + 1e-7) for w in ws]
    n = -(-max(map(len, ws)) // RATE) * RATE  # whole seconds, so the graphics card can reuse its memory blocks
    x = np.zeros((len(ws), n), np.float32)
    m = np.zeros((len(ws), n), np.int64)
    for i, w in enumerate(ws):
        x[i, : len(w)] = w
        m[i, : len(w)] = 1
    return torch.from_numpy(x).cuda(), torch.from_numpy(m).cuda()


CONDITIONS = {
    "clean": lambda c, r: c["raw"] / 32768,
    "internet call": lambda c, r: c["opus"] / 32768,
    "phone line": lambda c, r: c["phone"] / 32768,
    "internet call, phone's own speaker": lambda c, r: speaker(c["opus"] / 32768, r, 14, 0.35, 30),
    "phone line, phone's own speaker": lambda c, r: speaker(c["phone"] / 32768, r, 14, 0.35, 30),
    "internet call, across a table": lambda c, r: speaker(c["opus"] / 32768, r, 5, 0.5, 25),
}


@torch.no_grad()
def scores(model, fake, clips):
    """Raw log-odds for every condition, 6 seconds per clip like the live tool."""
    model.eval()
    out = {}
    for name, f in CONDITIONS.items():
        with ThreadPoolExecutor(8) as pool:
            ws = list(pool.map(lambda ic: np.asarray(f(ic[1], np.random.default_rng(ic[0])), np.float32)[: 6 * RATE], enumerate(clips)))
        z = []
        order = np.argsort([len(w) for w in ws])  # similar lengths together
        z = np.zeros(len(ws))
        for i in range(0, len(ws), 8):
            ids = order[i : i + 8]
            x, m = batch([ws[k] for k in ids])
            with torch.autocast("cuda", torch.float16):
                l = model(x, attention_mask=m).logits.float()
            z[ids] = (l[:, fake] - l[:, 1 - fake]).cpu().numpy()
        out[name] = z
    torch.cuda.empty_cache()
    return out


def main(minutes):
    torch.cuda.set_per_process_memory_fraction(0.85)  # clean up leftovers before the card is really full
    clips = prepare()
    where = np.array(split(clips))
    print(collections.Counter((w, c["name"][:2]) for w, c in zip(where, clips)), flush=True)
    part = {k: [c for c, w in zip(clips, where) if w == k] for k in ("train", "tune", "test")}
    model = AutoModelForAudioClassification.from_pretrained(BASE, layerdrop=0.0).cuda()
    fake = next(i for i, n in model.config.id2label.items() if n.lower() == "fake")
    before = scores(model, fake, part["test"]) if minutes > 1 else None  # one minute or less is a speed test
    # The lower half already knows speech; only the upper layers and the decision layers learn.
    layers = model.wav2vec2.encoder.layers
    for p in model.parameters():
        p.requires_grad = False
    for m in [*layers[-8:], *[c for n, c in model.named_children() if n != "wav2vec2"]]:
        for p in m.parameters():
            p.requires_grad = True
    train = [p for p in model.parameters() if p.requires_grad]
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})  # fits 8 GB cards
    print(f"learning {sum(p.numel() for p in train) / 1e6:.0f}M of {sum(p.numel() for p in model.parameters()) / 1e6:.0f}M numbers", flush=True)
    opt = torch.optim.AdamW(train, lr=2e-5, weight_decay=0.01, foreach=False)
    scale = torch.amp.GradScaler()
    rng = np.random.default_rng(0)
    groups = [[c for c in part["train"] if c["name"][:2] == s] for s in sorted({c["name"][:2] for c in part["train"]})]
    real = [g for g in groups if not g[0]["y"]][0]
    fakes = [g for g in groups if g[0]["y"]]
    t0 = time.time()
    step, losses, best = 0, [], (0, None)
    B = 8

    def make(seed):
        r = np.random.default_rng(seed)
        cs = [(real if i % 2 else fakes[r.integers(len(fakes))]) for i in range(B)]
        cs = [g[r.integers(len(g))] for g in cs]
        return [augment(c, r) for c in cs], [c["y"] for c in cs]

    pool = ThreadPoolExecutor(6)
    queue = collections.deque(pool.submit(make, int(rng.integers(1 << 40))) for _ in range(12))
    next_check = 0.34
    while True:
        done = (time.time() - t0) / 60 / minutes
        for g in opt.param_groups:
            g["lr"] = 2e-5 * min(1, (step + 1) / 100) * max(0.03, 1 - done)
        if done >= next_check:
            z = scores(model, fake, part["tune"])
            yt = np.array([c["y"] for c in part["tune"]])
            auc = float(np.mean([roc_auc_score(yt, v) for v in z.values()]))
            print(f"{done:.0%} step {step} loss {np.mean(losses[-200:]):.3f} tuning auc {auc:.4f}", {k: round(roc_auc_score(yt, v), 3) for k, v in z.items()}, flush=True)
            if auc > best[0]:
                best = (auc, z)
                model.save_pretrained(ROOT / "voice_call")  # full precision; converting the live model back and forth broke it
            next_check += 0.22
            if done >= 1:
                break
        model.train()
        ws, ys = queue.popleft().result()
        queue.append(pool.submit(make, int(rng.integers(1 << 40))))
        x, m = batch(ws)
        want = torch.tensor([fake if v else 1 - fake for v in ys]).cuda()
        with torch.autocast("cuda", torch.float16):
            loss = torch.nn.functional.cross_entropy(model(x, attention_mask=m).logits.float(), want, label_smoothing=0.03)
        scale.scale(loss).backward()
        scale.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(train, 1.0, foreach=False)
        scale.step(opt)
        scale.update()
        opt.zero_grad(set_to_none=True)
        losses.append(loss.item())
        if len(losses) > 50 and np.isnan(losses[-20:]).all():
            sys.exit("Training broke down: the loss is not a number")
        step += 1
        if step in (20, 60, 200) or step % 400 == 0:
            print(f"step {step} {time.time() - t0:.0f}s loss {np.mean(losses[-50:]):.3f} memory {torch.cuda.max_memory_allocated() / 2**30:.1f} GB", flush=True)
        if minutes <= 1 and step == 60:
            return print(f"{60 / (time.time() - t0):.1f} steps a second, {torch.cuda.max_memory_allocated() / 2**30:.1f} GB, loss {np.mean(losses[-20:]):.2f}")
    pool.shutdown(cancel_futures=True)
    model = AutoModelForAudioClassification.from_pretrained(ROOT / "voice_call", dtype=torch.float32).cuda()
    after = scores(model, fake, part["test"])
    yy = np.array([c["y"] for c in part["test"]])
    np.savez(ROOT / "scores_voice_call.npz", y=yy, src=np.array([c["name"][:2] for c in part["test"]]),
             tune_y=np.array([c["y"] for c in part["tune"]]), **{f"tune|{k}": v for k, v in best[1].items()},
             **{f"before|{k}": v for k, v in before.items()}, **{f"after|{k}": v for k, v in after.items()})
    for k in CONDITIONS:
        print(f"TEST {k:38} auc before {roc_auc_score(yy, before[k]):.3f} after {roc_auc_score(yy, after[k]):.3f}", flush=True)


if __name__ == "__main__":
    main(float(sys.argv[1]))
