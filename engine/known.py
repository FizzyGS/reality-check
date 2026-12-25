"""Known fakes: is this picture, or a part of it, a copy of an AI fake that fact-checkers already exposed?

The scan judges how a picture was made and loses its traces when a fake is copied, cropped and stamped again and again. This
check compares shapes instead (SIFT points whose positions must also fit together), so a copy is found inside a news graphic
or a screenshot too. known.npz holds only the points, not the pictures. It can never find a fake that is not on the list.
"""
from pathlib import Path

import cv2
import numpy as np
import torch

SIDE, NEEDED = 640, 10  # 3,908 real pictures never had more than 6 points in common with a known fake


def points(img, most=900):
    """PIL image -> positions and descriptors."""
    a = np.asarray(img.convert("L"))
    s = SIDE / max(a.shape)
    a = cv2.resize(a, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    k, d = cv2.SIFT_create(most, contrastThreshold=0.02).detectAndCompute(a, None)
    if d is None:
        return np.zeros((0, 2), np.float32), np.zeros((0, 128), np.float32)
    d = np.sqrt(d / (d.sum(1, keepdims=True) + 1e-7))  # RootSIFT, compares more reliably
    return np.float32([p.pt for p in k])[:most], d[:most]


def fits(xa, xb):
    """How many matched points keep the same arrangement in both pictures."""
    if len(xa) < 8:
        return 0
    m, inside = cv2.estimateAffinePartial2D(xb, xa, method=cv2.RANSAC, ransacReprojThreshold=6, maxIters=1000)
    if m is None or not 0.12 < np.hypot(m[0, 0], m[1, 0]) < 8 or m[0, 0] < 0:
        return 0
    p = xb[inside[:, 0] == 1]
    return int(inside.sum()) if len(p) and np.ptp(p, 0).min() / SIDE > 0.12 else 0


def pairs(a, b):
    """Points of a and b that clearly belong together (torch tensors of descriptors)."""
    if len(a) < 10 or len(b) < 10:
        return np.zeros(0, int), np.zeros(0, int)
    sim = a @ b.T
    two, to = sim.topk(2, 1)
    d = (2 - 2 * two).clamp(min=0).sqrt()
    # one point of b may be used once only, otherwise lettering and grids match everything
    ok = (d[:, 0] < 0.75 * d[:, 1]) & (sim.argmax(0)[to[:, 0]] == torch.arange(len(a), device=a.device))
    i = ok.nonzero()[:, 0]
    return i.cpu().numpy(), to[i, 0].cpu().numpy()


def agree(a, b):
    i, j = pairs(torch.from_numpy(a[1]), torch.from_numpy(b[1]))
    return fits(a[0][i], b[0][j])


class KnownFakes:
    def __init__(self, file=Path(__file__).with_name("known.npz"), device="cpu"):
        z = np.load(file, allow_pickle=False)
        self.names, self.device = [str(n) for n in z["names"]], device
        at = np.cumsum(z["count"])[:-1]
        self.xy = np.split(z["xy"], at)
        most = int(z["count"].max())
        self.d = torch.full((len(self.names), most, z["d"].shape[1]), 0.0)
        for r, d in zip(self.d, np.split(z["d"], at)):
            r[: len(d)] = torch.from_numpy(d.astype(np.float32) / 255)
        self.d = self.d.to(device)

    def count(self, img):
        """For every known fake: how many points of it are in this picture. All fakes are compared in one go."""
        xy, d = points(img)
        if len(d) < 10:
            return [0] * len(self.names)
        sim = torch.from_numpy(d).to(self.device) @ self.d.transpose(1, 2)  # fakes, points here, points there
        two, to = sim.topk(2, 2)
        far = (2 - 2 * two).clamp(min=0).sqrt()
        back = sim.argmax(1).gather(1, to[..., 0])
        ok = ((far[..., 0] < 0.75 * far[..., 1]) & (back == torch.arange(len(d), device=self.device))).cpu().numpy()
        to = to[..., 0].cpu().numpy()
        return [fits(xy[k], self.xy[r][to[r][k]]) for r, k in enumerate(ok)]

    def find(self, img):
        """Name of the known fake in this picture, or None."""
        n = self.count(img)
        i = int(np.argmax(n))
        return self.names[i] if n[i] >= NEEDED else None
