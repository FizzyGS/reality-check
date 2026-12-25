"""Compares ways to join the models: how well each one ranks AI above real, and what it catches at 3% false alarms.

Usage: python bench/blend_new.py v4 [v4big ...]
"""
import itertools
import sys

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

import hard_test as H
import live_test as L

T = L.ROOT / "data/tests"
names = ["phone_human", *sys.argv[1:]]
lo = lambda p: np.log(np.clip(p, 1e-3, 1 - 1e-3) / (1 - np.clip(p, 1e-3, 1 - 1e-3)))
sig = lambda x: 1 / (1 + np.exp(-x))


def feats(kind):
    F = {"smaug": lo(np.load(T / f"{kind}_smaug.npy")).mean(1)[:, None]}
    for n in names:
        o = np.load(T / f"{kind}_{n}.npz")
        p, t = np.clip(o["p"], -6.9, 6.9), o["t"].astype(np.float32)
        F[n] = np.stack([p.mean(1)] + ([t.mean((1, 2, 3)), np.sort(t.reshape(len(t), -1), 1)[:, -170:].mean(1)] if n != "phone_human" else []), 1)
    return F


rows = H.both()
g, y, use = (np.array([r[i] for r in rows]) for i in (1, 2, 3))
Y, fit = (y > 0).astype(int), use == "fit"
w = np.zeros(len(g))
for k in set(zip(g[fit], Y[fit])):
    m = fit & (g == k[0]) & (Y == k[1])
    w[m] = (0.4 if k[0] in ("ai edit", "edit source", "real + AI joined", "two real joined") else 1) / m.sum()
for c in (0, 1):
    w[fit & (Y == c)] /= w[fit & (Y == c)].sum()
F, G = feats("hard"), feats("live")
lr = L.rows()
lg, ly = np.array([r[1] for r in lr]), np.array([r[2] for r in lr])
te = use == "test"
plain = te & ~np.isin(g, ["ai edit", "edit source", "real + AI joined", "two real joined"])
for r in range(1, len(F) + 1):
    for c in itertools.combinations(F, r):
        A, B = np.concatenate([F[n] for n in c], 1), np.concatenate([G[n] for n in c], 1)
        m = LogisticRegression(alpha=1 / 0.3, max_iter=3000).fit(A[fit], Y[fit], sample_weight=w[fit] * fit.sum())
        p, q = m.decision_function(A), m.decision_function(B)
        ok = ly < 2
        cut = np.quantile(q[ly == 0], 0.97)
        print(f"{'+'.join(c):38} test AUC {roc_auc_score(Y[plain], p[plain]):.3f} | live AUC {roc_auc_score(ly[ok], q[ok]):.3f}, at 3% false alarms: fakes {(q[lg == 'famous AI fakes'] > cut).mean():.2f}, AI YouTube {(q[lg == 'AI on YouTube'] > cut).mean():.2f}, creators {(q[lg == 'creator thumbnails'] > cut).mean():.2f}")
