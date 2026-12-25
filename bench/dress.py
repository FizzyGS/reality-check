"""Edits that people make to pictures before posting: captions, blurred bars, collages, strong colour, smoothing, arrows.

Real and AI pictures get the same edits in training, so the model cannot take the edit itself as a sign of either.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

FONTS = [f"C:/Windows/Fonts/{f}.ttf" for f in ("impact", "ariblk", "arialbd", "segoeuib", "seguibl", "bahnschrift", "verdanab", "trebucbd", "comicbd")]
WORDS = ("the wait what this is crazy POV my first day ranking top 5 moments nobody saw he said yes no way impossible 24 hours vs how to "
         "build world biggest funny part 2 lock in day one secret real story why i quit ep 12 $10,000 ??? !!! new best ever gone wrong").split()
BRIGHT = [(255, 255, 255), (255, 214, 0), (255, 40, 40), (0, 220, 120), (40, 160, 255), (255, 120, 0), (0, 0, 0), (255, 80, 200)]


def _pick(rng, seq):
    return seq[int(rng.integers(len(seq)))]


def text(img, rng):
    d = ImageDraw.Draw(img)
    for _ in range(int(rng.integers(1, 4))):
        size = int(min(img.size) * rng.uniform(0.045, 0.2))
        font = ImageFont.truetype(_pick(rng, FONTS), max(12, size))
        s = " ".join(_pick(rng, WORDS) for _ in range(int(rng.integers(1, 6))))
        s = s.upper() if rng.random() < 0.6 else s
        at = (int(rng.uniform(-0.02, 0.6) * img.width), int(rng.uniform(0, 0.9) * img.height))
        if rng.random() < 0.3:
            box = d.textbbox(at, s, font=font)
            d.rectangle([box[0] - 8, box[1] - 6, box[2] + 8, box[3] + 6], fill=_pick(rng, BRIGHT))
        d.text(at, s, font=font, fill=_pick(rng, BRIGHT), stroke_width=int(size * rng.uniform(0, 0.12)), stroke_fill=_pick(rng, [(0, 0, 0), (255, 255, 255)]))
    return img


def bars(img, rng):
    """A wide clip in a tall frame, the usual look of Shorts and Reels: blurred copy, black or white above and below."""
    w = img.width
    h = int(max(img.height * 1.2, w * rng.uniform(1.0, 1.78)))
    if rng.random() < 0.6:
        part = int(img.height * w / h)  # the middle slice, blown up to the whole frame
        x = (img.width - part) // 2
        back = img.crop((x, 0, x + part, img.height)).resize((w // 8, h // 8), Image.BILINEAR)
        back = back.filter(ImageFilter.GaussianBlur(w / 8 * rng.uniform(0.01, 0.04))).resize((w, h), Image.BICUBIC)
    else:
        back = Image.new("RGB", (w, h), _pick(rng, [(0, 0, 0), (255, 255, 255), (15, 15, 20)]))
    back.paste(img, (0, (h - img.height) // 2))
    return back


def collage(img, rng, other):
    """Another picture of the same kind next to it or in a framed circle or box on top."""
    if rng.random() < 0.5:
        half = other.resize((img.width, img.height)).crop((0, 0, img.width // 2, img.height))
        img.paste(half, (img.width // 2, 0))
        if rng.random() < 0.5:
            ImageDraw.Draw(img).line([(img.width // 2, 0), (img.width // 2, img.height)], fill=_pick(rng, BRIGHT), width=int(rng.integers(3, 14)))
        return img
    side = int(min(img.size) * rng.uniform(0.25, 0.5))
    small = other.resize((side, side))
    mask = Image.new("L", (side, side), 0)
    (ImageDraw.Draw(mask).ellipse if rng.random() < 0.5 else ImageDraw.Draw(mask).rectangle)([0, 0, side - 1, side - 1], fill=255)
    at = (int(rng.integers(0, img.width - side + 1)), int(rng.integers(0, img.height - side + 1)))
    edge = int(rng.integers(2, 12))
    frame = Image.new("RGB", (side + 2 * edge,) * 2, _pick(rng, BRIGHT))
    img.paste(frame, (at[0] - edge, at[1] - edge), mask.resize(frame.size))
    img.paste(small, at, mask)
    return img


def marks(img, rng):
    d = ImageDraw.Draw(img)
    for _ in range(int(rng.integers(1, 3))):
        x, y = rng.uniform(0.05, 0.9) * img.width, rng.uniform(0.05, 0.9) * img.height
        r = min(img.size) * rng.uniform(0.05, 0.2)
        wide = int(rng.integers(4, 16))
        c = _pick(rng, BRIGHT)
        if rng.random() < 0.5:
            d.ellipse([x - r, y - r, x + r, y + r], outline=c, width=wide)
        else:
            d.line([(x, y), (x + r, y + r)], fill=c, width=wide)
            d.polygon([(x - wide, y - wide), (x + 3 * wide, y), (x, y + 3 * wide)], fill=c)
    return img


def pop(img, rng):
    img = ImageEnhance.Color(img).enhance(rng.uniform(1.1, 2.0))
    img = ImageEnhance.Contrast(img).enhance(rng.uniform(1.0, 1.4))
    if rng.random() < 0.6:
        img = img.filter(ImageFilter.UnsharpMask(rng.uniform(1, 4), int(rng.uniform(60, 220)), 2))
    return img


def smooth(img, rng):
    if rng.random() < 0.5:
        return img.filter(ImageFilter.MedianFilter(3))
    s = rng.uniform(0.3, 0.6)  # a small clip blown up again
    return img.resize((max(64, int(img.width * s)), max(64, int(img.height * s))), Image.BILINEAR).resize(img.size, Image.BICUBIC)


def dress(img, rng, other=None):
    """Applies one to four of the edits above."""
    img = img.copy()
    if rng.random() < 0.35:
        img = pop(img, rng)
    if rng.random() < 0.25:
        img = smooth(img, rng)
    if other is not None and rng.random() < 0.25:
        img = collage(img, rng, other)
    if rng.random() < 0.3:
        img = bars(img, rng)
    if rng.random() < 0.2:
        img = marks(img, rng)
    if rng.random() < 0.7:
        img = text(img, rng)
    return img
