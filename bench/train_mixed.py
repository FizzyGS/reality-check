"""Third training of our picture model, on news, edited photos and AI-made designs, and with a second skill: where in the picture the AI part is.

Usage: python bench/train_mixed.py blob                      joins all training pictures into data/mixed.bin (once)
       python bench/train_mixed.py train --out v4 --minutes 50 [--start folder | --big]

The model gives one answer for the whole picture (does it contain anything made with AI) and one for each of 24 x 24 tiles.
The tile answers are learned from pictures we join ourselves out of a real and an AI picture, so the true place is known.
Real pictures are joined with real ones, and AI with AI, just as often, so a join on its own says nothing.
Groups marked test or fit by split() are never written into the training file.
"""
import os

os.environ.setdefault("USE_HUB_KERNELS", "NO")
import argparse
import collections
import hashlib
import io
import json
import pickle
import time
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import torch
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from sklearn.metrics import roc_auc_score
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler

import dress as D
from phone_model import RESIZE, SIZE, preprocess, to_tensor

ROOT = Path(__file__).resolve().parent
BLOB, INDEX = ROOT / "data/mixed.bin", ROOT / "data/mixed.npy"
GRID = 24
# name: (label, share of the training pictures)
KINDS = {
    "real photo": (0, 0.15), "real video": (0, 0.07), "human thumbnail": (0, 0.13), "human design": (0, 0.09), "edit source": (0, 0.06),
    "ai photo": (1, 0.16), "ai video": (1, 0.09), "ai design": (1, 0.10), "ai community": (1, 0.06), "ai shorts": (1, 0.03), "ai edit": (1, 0.06),
}
NAMES = list(KINDS)


def split(group):
    """A tenth of the new pictures is only for testing, another tenth only for setting the weights and the edges."""
    return {0: "test", 1: "fit"}.get(int(hashlib.md5(("v4" + str(group)).encode()).hexdigest(), 16) % 10, "train")


def new_rows(part):
    """(jpeg, label, kind, name, group) one after the other."""
    old = ROOT / f"data/new/{part}.pkl"
    if old.exists():
        yield from pickle.loads(old.read_bytes())
        return
    f = ROOT / f"data/new/{part}.rows"
    if f.exists():
        with open(f, "rb") as h:
            while True:
                try:
                    yield pickle.load(h)
                except (EOFError, pickle.UnpicklingError):
                    return


def kind_of(part, y, kind):
    if part in ("gpt2", "banana"):
        return "ai design"
    if part == "civitai":
        return "ai video" if "video" in kind else "ai community"
    if part in ("slop", "trend", "info"):
        return {"slop": "ai shorts", "trend": "human thumbnail", "info": "human design"}[part]
    if part == "edit":
        return "ai edit" if y else "edit source"
    return ("ai " if y else "real ") + ("video" if "video" in kind.split("|")[0] else "photo")


def make_blob():
    from get_human_made import use
    from train_phone import kept_for_fitting

    banned = set()
    for f in (ROOT / "data").glob("reddit_test*.parquet"):
        banned |= set(pq.read_table(f, columns=["image_sha256"])["image_sha256"].to_pylist())
    rows, count = [], collections.Counter()
    with open(BLOB, "wb") as out:
        def add(raw, kind):
            rows.append((out.tell(), len(raw), KINDS[kind][0], NAMES.index(kind)))
            out.write(raw)
            count[kind] += 1

        for n in ("core_val4", "kinetics", "reddit_train_*", "veo3_train"):
            for f in sorted((ROOT / "data").glob(n + ".pkl")):
                for jpg, y, kind, sha in pickle.loads(f.read_bytes()):
                    if sha not in banned:
                        add(jpg, ("ai " if y else "real ") + ("video" if "video" in kind else "photo"))
        for raw, _, title in pickle.loads((ROOT / "data/thumbs/train.pkl").read_bytes()):
            if not kept_for_fitting(title):
                add(raw, "human thumbnail")
        for part, kind in (("trend", "human thumbnail"), ("art", "human design"), ("poster", "human design")):
            for raw, _, name in pickle.loads((ROOT / f"data/human/{part}.pkl").read_bytes()):
                if use(name) == "train":
                    add(raw, kind)
        for part in ("core", "civitai", "edit", "trend", "slop", "gpt2", "banana", "reddit", "t2i", "info"):  # not "ood": only for testing
            while not list((ROOT / "data/new").glob(part + ".rows")) + list((ROOT / "data/new").glob(part + ".pkl")):
                time.sleep(3)  # still being downloaded
            for raw, y, kind, name, group in new_rows(part):
                if split(group) == "train" and name not in banned:
                    add(raw, kind_of(part, y, kind))
    np.save(INDEX, np.array(rows, np.int64))
    print(len(rows), "pictures", dict(count), flush=True)


NEWS = "breaking news|live|exclusive|just in|developing story|watch: footage shows|officials confirm|protest in the capital|caught on camera|leaked photo|share before deleted|you won't believe this".split("|")


def news(img, rng):
    """The strip that news channels put at the bottom."""
    d = ImageDraw.Draw(img)
    w, h = img.size
    tall = int(h * rng.uniform(0.09, 0.2))
    y = int(h * rng.uniform(0.72, 0.9))
    font = ImageFont.truetype(D._pick(rng, D.FONTS), max(12, int(tall * 0.45)))
    d.rectangle([0, y, w, y + tall], fill=D._pick(rng, [(190, 20, 20), (15, 40, 110), (245, 245, 245), (20, 20, 24)]))
    d.rectangle([0, y, int(w * 0.22), y + tall], fill=D._pick(rng, [(230, 30, 30), (250, 200, 0), (0, 0, 0)]))
    d.text((8, y + tall * 0.2), D._pick(rng, NEWS)[:12].upper(), font=font, fill=(255, 255, 255))
    d.text((int(w * 0.24), y + tall * 0.2), " ".join(D._pick(rng, NEWS + D.WORDS) for _ in range(4)).capitalize(), font=font, fill=D._pick(rng, [(255, 255, 255), (20, 20, 20)]))
    return img


def shape(size, rng):
    """White where the second picture goes: half of the frame, a box, a circle, a person's outline or a loose blob."""
    w, h = size
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    what = rng.random()
    if what < 0.22:
        cut = rng.uniform(0.3, 0.7)
        d.rectangle([0, 0, w * cut, h] if rng.random() < 0.6 else [0, 0, w, h * cut], fill=255)
    elif what < 0.45:
        a, b = rng.uniform(0.25, 0.65, 2)
        x, y = rng.uniform(0, 1 - a) * w, rng.uniform(0, 1 - b) * h
        (d.rectangle if rng.random() < 0.6 else d.ellipse)([x, y, x + a * w, y + b * h], fill=255)
    elif what < 0.75:  # head and shoulders, as cut out for a thumbnail
        s = h * rng.uniform(0.5, 1.0)
        x, y = rng.uniform(0.2, 0.8) * w, h - s * rng.uniform(0.85, 1)
        d.ellipse([x - 0.17 * s, y, x + 0.17 * s, y + 0.44 * s], fill=255)
        d.rectangle([x - 0.08 * s, y + 0.35 * s, x + 0.08 * s, y + 0.6 * s], fill=255)
        d.ellipse([x - 0.38 * s, y + 0.48 * s, x + 0.38 * s, y + 1.5 * s], fill=255)
    else:
        n = int(rng.integers(7, 13))
        r = np.minimum(w, h) * rng.uniform(0.2, 0.45) * rng.uniform(0.6, 1.3, n)
        x, y = rng.uniform(0.25, 0.75) * w, rng.uniform(0.25, 0.75) * h
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        d.polygon([(x + p * np.cos(t), y + p * np.sin(t)) for p, t in zip(r, a)], fill=255)
    if rng.random() < 0.3:
        m = Image.eval(m, lambda v: 255 - v)
    if rng.random() < 0.7:
        m = m.filter(ImageFilter.GaussianBlur(rng.uniform(0.5, 5)))
    return m


def fill(img, size):
    s = max(size[0] / img.width, size[1] / img.height)
    img = img.resize((max(size[0], round(img.width * s)), max(size[1], round(img.height * s))), Image.BICUBIC)
    x, y = (img.width - size[0]) // 2, (img.height - size[1]) // 2
    return img.crop((x, y, x + size[0], y + size[1]))


class Feed(Dataset):
    def __init__(self, rows, train, size=SIZE, resize=RESIZE):
        self.rows, self.train, self.file, self.size, self.resize = rows, train, None, size, resize
        self.by_label = [np.flatnonzero(rows[:, 2] == y) for y in (0, 1)]

    def __len__(self):
        return len(self.rows)

    def picture(self, i):
        at, size = self.rows[i][:2]
        if self.file is None:
            self.file = open(BLOB, "rb")
        self.file.seek(at)
        img = Image.open(io.BytesIO(self.file.read(size)))
        img.draft("RGB", (700, 700))
        return img.convert("RGB")

    def __getitem__(self, i):
        y, kind = self.rows[i][2:]
        img = self.picture(i)
        if not self.train:
            return preprocess(img), float(y), torch.full((GRID, GRID), float(y))
        rng = np.random.default_rng()
        img.thumbnail((960, 960), Image.BILINEAR)
        mask = None
        u = rng.random()
        if u < 0.34:  # joined pictures: half of them real with AI
            y2 = 1 - y if u < 0.17 else y
            same = self.by_label[y2]
            other = fill(self.picture(int(same[rng.integers(len(same))])), img.size)
            m = shape(img.size, rng)
            img = Image.composite(other, img, m)
            if y2 != y:
                mask = m if y2 == 1 else Image.eval(m, lambda v: 255 - v)
        ready = NAMES[kind] in ("human thumbnail", "ai shorts", "ai design", "human design")
        if rng.random() < (0.15 if ready else 0.45):
            if rng.random() < 0.35:
                img = D.pop(img, rng)
            if rng.random() < 0.25:
                img = D.smooth(img, rng)
            if rng.random() < 0.2:
                img = D.marks(img, rng)
            img = news(img, rng) if rng.random() < 0.3 else D.text(img, rng) if rng.random() < 0.7 else img
            if mask is None and rng.random() < 0.25:
                img = D.bars(img, rng)
        if rng.random() < 0.04:
            img = img.convert("L").convert("RGB")
        box = (0, 0, img.width, img.height)
        if rng.random() < 0.5:
            fw, fh = rng.uniform(0.6, 1, 2)
            w, h = int(img.width * fw), int(img.height * fh)
            x, y0 = int(rng.integers(0, img.width - w + 1)), int(rng.integers(0, img.height - h + 1))
            box = (x, y0, x + w, y0 + h)
        img = img.crop(box)
        mask = mask and mask.crop(box)
        if rng.random() < 0.7:
            s = rng.uniform(0.4, 1)
            img = img.resize((max(200, int(img.width * s)), max(200, int(img.height * s))), int(rng.choice([1, 2, 3])))
        for _ in range(2 if rng.random() < 0.25 else 1):
            if rng.random() < 0.85:
                buf = io.BytesIO()
                img.save(buf, "WEBP" if rng.random() < 0.15 else "JPEG", quality=int(rng.integers(45, 96)))
                img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
        S = self.size
        s = self.resize * rng.uniform(0.9, 1.2) / min(img.size)
        size = (max(S, round(img.width * s)), max(S, round(img.height * s)))
        img = img.resize(size, Image.BILINEAR)
        x, y0 = int(rng.integers(0, size[0] - S + 1)), int(rng.integers(0, size[1] - S + 1))
        flip = rng.random() < 0.5
        img = img.crop((x, y0, x + S, y0 + S))
        if flip:
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
        if mask is None:
            return to_tensor(img), float(y), torch.full((GRID, GRID), float(y))
        mask = mask.resize(size, Image.BILINEAR).crop((x, y0, x + S, y0 + S))
        if flip:
            mask = mask.transpose(Image.FLIP_LEFT_RIGHT)
        t = np.asarray(mask.resize((GRID, GRID), Image.BOX), np.float32) / 255
        ai = float((t > 0.5).mean())
        t = np.where(t > 0.75, 1.0, np.where(t < 0.25, 0.0, -1.0))  # -1: a tile on the border, not counted
        whole = 0.0 if ai < 0.005 else 1.0 if ai > 0.08 else -1.0
        return to_tensor(img), whole, torch.from_numpy(t.astype(np.float32))


class Net(torch.nn.Module):
    """The vision transformer with one answer for the picture and one for each tile."""

    def __init__(self, start=None, big=False):
        super().__init__()
        self.big = big
        if big:
            import timm

            self.vit = timm.create_model("vit_base_patch16_dinov3.lvd1689m", pretrained=start is None, num_classes=0, img_size=SIZE)
            self.wide = self.vit.num_features
            self.head = torch.nn.Linear(2 * self.wide, 1)
        else:
            from transformers import AutoModelForImageClassification

            m = AutoModelForImageClassification.from_pretrained(start)
            self.vit, self.head, self.wide = m.vit, m.classifier, m.config.hidden_size
            self.whole = [m]  # kept in a list so it is not a second copy in the weights; used for saving
        self.tile = torch.nn.Linear(self.wide, 1)

    def forward(self, x):
        if self.big:
            z = self.vit.forward_features(x)
            z, skip = z, self.vit.num_prefix_tokens
            tiles = z[:, skip:]
            a = self.head(torch.cat([z[:, 0], tiles.mean(1)], 1))
        else:
            z = self.vit(pixel_values=x).last_hidden_state
            tiles = z[:, 1:]
            a = self.head(z[:, 0])
        return a[:, 0].float(), self.tile(tiles)[..., 0].float().view(-1, GRID, GRID)


def masked(logit, target):
    ok = target >= 0
    if not ok.any():
        return logit.sum() * 0
    return torch.nn.functional.binary_cross_entropy_with_logits(logit[ok], target[ok] * 0.96 + 0.02)


@torch.no_grad()
def evaluate(model, loader):
    model.eval()
    ps, ys = [], []
    for x, y, _ in loader:
        with torch.autocast("cuda", torch.bfloat16):
            ps.append(torch.sigmoid(model(x.cuda(non_blocking=True))[0]).cpu())
        ys.append(y)
    model.train()
    return torch.cat(ys).numpy(), torch.cat(ps).numpy()


def save(model, folder):
    folder.mkdir(exist_ok=True)
    if model.big:
        torch.save(model.state_dict(), folder / "big.pt")
    else:
        model.whole[0].save_pretrained(folder)
        torch.save(model.tile.state_dict(), folder / "tile.pt")


def main(a):
    rows = np.load(INDEX)
    np.random.default_rng(4).shuffle(rows)
    val, train = rows[:1500], rows[1500:]
    count = np.bincount(train[:, 3], minlength=len(NAMES))
    share = np.array([KINDS[n][1] for n in NAMES])
    print("train", dict(zip(NAMES, count.tolist())), flush=True)
    sampler = WeightedRandomSampler((share / np.maximum(1, count))[train[:, 3]], 10**7)
    loader = DataLoader(Feed(train, True), a.batch, sampler=sampler, num_workers=a.workers, pin_memory=True, persistent_workers=True, drop_last=True, prefetch_factor=3)
    val_loader = DataLoader(Feed(val, False), 48, num_workers=2, persistent_workers=True)
    torch.backends.cuda.matmul.allow_tf32 = True
    model = Net(a.start, a.big).cuda().train()
    if a.big:
        model.vit.set_grad_checkpointing(a.checkpoint)
    slow = []
    if a.big:  # early layers learn more slowly, they already know what pictures look like
        depth = len(model.vit.blocks)
        for i, b in enumerate(model.vit.blocks):
            slow.append({"params": list(b.parameters()), "lr": a.lr * 0.8 ** (depth - i)})
        known = {id(p) for g in slow for p in g["params"]}
        slow.append({"params": [p for p in model.vit.parameters() if id(p) not in known], "lr": a.lr * 0.8 ** (depth + 1)})
    else:
        slow.append({"params": list(model.vit.parameters()), "lr": a.lr})
    heads = [{"params": list(model.head.parameters()), "lr": a.lr * 4}, {"params": list(model.tile.parameters()), "lr": a.lr * 15}]
    opt = torch.optim.AdamW(slow + heads, weight_decay=0.05, fused=True)
    base = [g["lr"] for g in opt.param_groups]
    ema = {k: v.detach().clone() for k, v in model.state_dict().items()}
    t0, last, step, run, tot = time.time(), time.time(), 0, 0.0, 0.0
    for x, y, t in loader:
        done = (time.time() - t0) / (a.minutes * 60)
        if done >= 1:
            break
        k = min(1, (step + 1) / 200) * 0.5 * (1 + np.cos(np.pi * done))
        for g, b in zip(opt.param_groups, base):
            g["lr"] = b * k
        with torch.autocast("cuda", torch.bfloat16):
            p, q = model(x.cuda(non_blocking=True))
        loss = masked(p, y.cuda().float())
        tile = masked(q, t.cuda())
        opt.zero_grad(set_to_none=True)
        (loss + 0.4 * tile).backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        step += 1
        with torch.no_grad():
            d = min(0.998, step / (step + 10))
            for n, v in model.state_dict().items():
                ema[n].lerp_(v, 1 - d) if v.is_floating_point() else ema[n].copy_(v)
        run, tot = run + loss.item(), tot + tile.item()
        if step == 60 or time.time() - last > max(120, a.minutes * 60 / 10):
            yv, pv = evaluate(model, val_loader)
            by = {n: round(float(((pv > .5) == (val[:, 2] == 1))[val[:, 3] == i].mean()), 2) for i, n in enumerate(NAMES) if (val[:, 3] == i).any()}
            print(f"{done * 100:3.0f}% step {step} ({step * a.batch / (time.time() - t0):.0f} pictures/s) loss {run / step:.3f} tiles {tot / step:.3f} val AUC {roc_auc_score(yv, pv):.4f} right: {by}", flush=True)
            now = {k: v.detach().clone() for k, v in model.state_dict().items()}
            model.load_state_dict(ema)
            save(model, ROOT / a.out)
            model.load_state_dict(now)
            last = time.time()
    model.load_state_dict(ema)
    yv, pv = evaluate(model, val_loader)
    save(model, ROOT / a.out)
    print(f"finished {step} steps, averaged weights val AUC {roc_auc_score(yv, pv):.4f}", flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["blob", "train"])
    a.add_argument("--minutes", type=float, default=50)
    a.add_argument("--batch", type=int, default=48)
    a.add_argument("--workers", type=int, default=6)
    a.add_argument("--lr", type=float, default=1e-4)
    a.add_argument("--start", default=None)
    a.add_argument("--big", action="store_true")
    a.add_argument("--checkpoint", action="store_true")
    a.add_argument("--out", default="v4")
    a = a.parse_args()
    make_blob() if a.what == "blob" else main(a)
