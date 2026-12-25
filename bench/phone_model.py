"""Shared preprocessing for the phone model. The Android app repeats exactly these steps in Kotlin.

Shorter side -> 440 px (bilinear), centre crop 384x384, scale to 0-1, normalise.
"""
import numpy as np
import torch
from PIL import Image

RESIZE, SIZE = 440, 384
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)


def crop(img):
    w, h = img.size
    s = RESIZE / min(w, h)
    img = img.resize((max(SIZE, round(w * s)), max(SIZE, round(h * s))), Image.BILINEAR)
    x, y = (img.width - SIZE) // 2, (img.height - SIZE) // 2
    return img.crop((x, y, x + SIZE, y + SIZE))


def to_tensor(img):
    a = (np.asarray(img, np.float32) / 255.0 - MEAN) / STD
    return torch.from_numpy(a.transpose(2, 0, 1).copy())


def preprocess(img):
    return to_tensor(crop(img))
