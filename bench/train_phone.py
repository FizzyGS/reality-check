"""Train our phone model: fine-tune a 22M-parameter vision transformer on pictures as they look in a phone feed.

Starting point: Community Forensics ViT-Small (MIT licence). Data: OpenFake (CC BY-NC 4.0),
plus Kinetics-400 (real people filmed by real cameras) and Veo 3 clips, see get_more_video.py, and real YouTube
thumbnails, see get_thumbs.py, and drawings, posters and older thumbnails made by people, see get_human_made.py. Half of all pictures are edited the way people edit posts, see dress.py.
The Reddit test file is never used here, and any picture that also appears in it is removed.
"""
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("USE_HUB_KERNELS", "NO")
import argparse
import hashlib
import io
import pickle
import time
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import torch
from PIL import Image
from sklearn.metrics import roc_auc_score
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from transformers import AutoModelForImageClassification

from dress import dress
from get_human_made import use
from phone_model import RESIZE, SIZE, preprocess, to_tensor

ROOT = Path(__file__).resolve().parent
START = "buildborderless/CommunityForensics-DeepfakeDet-ViT"


BLOB = ROOT / "data" / "train.bin"


def build_blob(banned):
    """Joins the prepared files into one big file. Workers read single pictures from it, so memory use stays small."""
    rows = []
    with open(BLOB, "wb") as out:
        # Named one by one, so that a test file can never slip into training.
        names = [f for n in ("core_val4", "kinetics", "reddit_train_*", "veo3_train") for f in (ROOT / "data").glob(n + ".pkl")]
        for f in sorted(names):
            for jpg, y, kind, sha in pickle.loads(f.read_bytes()):
                if sha not in banned:
                    rows.append((out.tell(), len(jpg), y, "video" in kind))
                    out.write(jpg)
        for raw, _, title in pickle.loads((ROOT / "data/thumbs/train.pkl").read_bytes()):
            if not kept_for_fitting(title):
                rows.append((out.tell(), len(raw), 0, THUMB))
                out.write(raw)
        for part, kind in (("trend", THUMB), ("art", ART), ("poster", ART)):
            for raw, _, name in pickle.loads((ROOT / f"data/human/{part}.pkl").read_bytes()):
                if use(name) == "train":
                    rows.append((out.tell(), len(raw), 0, kind))
                    out.write(raw)
    return np.array(rows, np.int64)


PHOTO, VIDEO, THUMB, ART = 0, 1, 2, 3


def kept_for_fitting(title):
    """A fifth of the thumbnails is left out of training, to set the weights of the two models fairly (combine.py)."""
    return int(hashlib.md5(title.encode()).hexdigest(), 16) % 5 == 1


class Feed(Dataset):
    """Rows are (offset, length, label, kind)."""

    def __init__(self, rows, train):
        self.rows, self.train, self.file = rows, train, None
        self.by_label = [np.flatnonzero(rows[:, 2] == y) for y in (0, 1)]

    def __len__(self):
        return len(self.rows)

    def picture(self, i):
        at, size = self.rows[i][:2]
        if self.file is None:
            self.file = open(BLOB, "rb")
        self.file.seek(at)
        return Image.open(io.BytesIO(self.file.read(size))).convert("RGB")

    def __getitem__(self, i):
        y, kind = self.rows[i][2:]
        img = self.picture(i)
        if not self.train:
            return preprocess(img), float(y)
        rng = np.random.default_rng()
        if kind != THUMB and rng.random() < 0.5:  # thumbnails already have such edits
            img.thumbnail((900, 900))
            other = None
            if rng.random() < 0.4:
                same = self.by_label[y]
                other = self.picture(int(same[rng.integers(len(same))]))
            img = dress(img, rng, other)
        # What a feed does: crop to a card, resize, compress, show.
        if rng.random() < 0.5:
            fw, fh = rng.uniform(0.7, 1, 2)
            w, h = int(img.width * fw), int(img.height * fh)
            x, y0 = int(rng.integers(0, img.width - w + 1)), int(rng.integers(0, img.height - h + 1))
            img = img.crop((x, y0, x + w, y0 + h))
        if rng.random() < 0.7:
            s = rng.uniform(0.45, 1)
            img = img.resize((max(200, int(img.width * s)), max(200, int(img.height * s))), int(rng.choice([1, 2, 3])))
        if rng.random() < 0.8:
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=int(rng.integers(50, 96)))
            img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
        s = RESIZE * rng.uniform(0.9, 1.15) / min(img.size)
        img = img.resize((max(SIZE, round(img.width * s)), max(SIZE, round(img.height * s))), Image.BILINEAR)
        x, y0 = int(rng.integers(0, img.width - SIZE + 1)), int(rng.integers(0, img.height - SIZE + 1))
        img = img.crop((x, y0, x + SIZE, y0 + SIZE))
        if rng.random() < 0.5:
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
        return to_tensor(img), float(y)


@torch.no_grad()
def evaluate(model, loader):
    model.eval()
    ps, ys = [], []
    for x, y in loader:
        with torch.autocast("cuda", torch.bfloat16):
            ps.append(model(pixel_values=x.cuda(non_blocking=True)).logits[:, 0].float().cpu())
        ys.append(y)
    return torch.cat(ys).numpy(), torch.sigmoid(torch.cat(ps)).numpy()


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--minutes", type=float, default=45)
    a.add_argument("--batch", type=int, default=48)
    a.add_argument("--workers", type=int, default=6)
    a.add_argument("--lr", type=float, default=8e-5)
    a.add_argument("--start", default=START, help="Hugging Face id or a folder from an earlier run")
    a.add_argument("--out", default="phone_vit")
    a = a.parse_args()

    test = set()
    for f in (ROOT / "data").glob("reddit_test*.parquet"):
        test |= set(pq.read_table(f, columns=["image_sha256"])["image_sha256"].to_pylist())
    rows = build_blob(test)
    made, rows = rows[rows[:, 3] >= THUMB], rows[rows[:, 3] < THUMB]  # thumbnails and drawings made by people
    np.random.default_rng(1).shuffle(rows)
    np.random.default_rng(2).shuffle(made)
    # 400 of them are in the validation set, so the version that is kept is one that does well on them too.
    val, train = np.concatenate([rows[:1200], made[:400]]), np.concatenate([rows[1200:], made[400:]])
    ys = train[:, 2]
    print("train", len(train), "fake", int(ys.sum()), "real", int((ys == 0).sum()), "| val", len(val), flush=True)

    # In the raw data most fakes are video frames and most reals are photos. Left alone, the model would learn
    # "looks like video" instead of "looks like AI", so each group is drawn at a fixed rate.
    group = 4 * train[:, 2] + train[:, 3]
    count = np.maximum(1, np.bincount(group, minlength=8))
    print("groups: real photo, real video, real thumbnail, human-made art, fake photo, fake video =", count[:6].tolist(), flush=True)
    share = np.array([0.15, 0.10, 0.14, 0.11, 0.30, 0.20, 0, 0])
    weight = share[group] / count[group]
    loader = DataLoader(Feed(train, True), a.batch, sampler=WeightedRandomSampler(weight, 10**7), num_workers=a.workers,
                        pin_memory=True, persistent_workers=True, drop_last=True)
    val_loader = DataLoader(Feed(val, False), 96, num_workers=2, persistent_workers=True)

    model = AutoModelForImageClassification.from_pretrained(a.start).cuda()
    head = [p for n, p in model.named_parameters() if "classifier" in n]
    body = [p for n, p in model.named_parameters() if "classifier" not in n]
    opt = torch.optim.AdamW([{"params": body, "lr": a.lr}, {"params": head, "lr": a.lr * 5}], weight_decay=0.05)
    base = [g["lr"] for g in opt.param_groups]
    loss_fn = torch.nn.BCEWithLogitsLoss()
    y, p = evaluate(model, val_loader)
    print(f"start: val AUC {roc_auc_score(y, p):.4f}", flush=True)

    best, t0, step, run, last = 0, time.time(), 0, 0.0, time.time()
    for x, y in loader:
        done = (time.time() - t0) / (a.minutes * 60)
        if done >= 1:
            break
        k = min(1, step / 200) * 0.5 * (1 + np.cos(np.pi * done))
        for g, b in zip(opt.param_groups, base):
            g["lr"] = b * k
        model.train()
        with torch.autocast("cuda", torch.bfloat16):
            out = model(pixel_values=x.cuda(non_blocking=True)).logits[:, 0]
            loss = loss_fn(out.float(), y.cuda().float() * 0.96 + 0.02)
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        step += 1
        run += loss.item()
        if step == 50 or time.time() - last > a.minutes * 60 / 12:
            yv, pv = evaluate(model, val_loader)
            auc = roc_auc_score(yv, pv)
            print(f"{done * 100:3.0f}% step {step} loss {run / step:.4f} val AUC {auc:.4f} "
                  f"caught {(pv[yv == 1] > .5).mean():.3f} false alarms {(pv[yv == 0] > .5).mean():.3f}", flush=True)
            if auc > best:
                best = auc
                model.save_pretrained(ROOT / a.out)
            last = time.time()
    yv, pv = evaluate(model, val_loader)
    auc = roc_auc_score(yv, pv)
    for name, k in (("photos", PHOTO), ("video frames", VIDEO)):
        m = val[:, 3] == k
        print(f"final {name}: val AUC {roc_auc_score(yv[m], pv[m]):.4f}", flush=True)
    print(f"final thumbnails and drawings called AI: {(pv[val[:, 3] >= THUMB] > .5).mean():.3f}", flush=True)
    if auc > best:
        best = auc
        model.save_pretrained(ROOT / a.out)
    model.save_pretrained(ROOT / f"{a.out}_last")  # the full run, to compare on real thumbnails
    print(f"finished: {step} steps, best val AUC {best:.4f}", flush=True)


if __name__ == "__main__":
    main()
