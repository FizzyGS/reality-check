"""Picks the edges for the three models together, and the rule for "Mixed", and compares with the version of 23 December.

Usage: python bench/fit_new.py [install]
The three models count the same. Edges come only from rows marked "fit". The real posts of 24 December (live_test.py) are never used for them.
"""
import json
import sys

import numpy as np

import hard_test as H
import live_test as L

ROOT = L.ROOT
T = ROOT / "data/tests"
MODELS = ("v4", "v4big")
FALSE_ALARMS, MISSED = 0.04, 0.04
lo = lambda p: np.log(np.clip(p, 1e-3, 1 - 1e-3) / (1 - np.clip(p, 1e-3, 1 - 1e-3)))
sig = lambda x: 1 / (1 + np.exp(-x))


def load(kind):
    s = lo(np.load(T / f"{kind}_smaug.npy")).mean(1)
    q = s + sum(np.clip(np.load(T / f"{kind}_{n}.npz")["p"], -6.9, 6.9).mean(1) for n in MODELS)
    t = sig(np.load(T / f"{kind}_v4big.npz")["t"].astype(np.float32)).reshape(-1, 3, 6, 4, 6, 4).mean((3, 5))
    was = sig(0.287 * s + 0.641 * np.clip(np.load(T / f"{kind}_phone_human.npz")["p"], -6.9, 6.9)[:, 1] + 1.514)
    return q, (t > 0.7).mean((1, 2, 3)), (t < 0.3).mean((1, 2, 3)), was


rows = H.both()
g, y, use = (np.array([r[i] for r in rows]) for i in (1, 2, 3))
fit = use == "fit"
joined = np.isin(g, ["real + AI joined", "two real joined", "ai edit", "edit source"])
q, ai, clean, was = load("hard")


def evenly(m):
    """Every kind of picture counts the same, however many there are of it."""
    w = np.zeros(len(g))
    for k in set(g[m]):
        w[m & (g == k)] = 1 / (m & (g == k)).sum()
    return w / w.sum()


def edge(v, w, level):
    i = np.argsort(v)
    return v[i][min(len(v) - 1, np.searchsorted(np.cumsum(w[i]) / w.sum(), level))]


real, fake, mix = fit & (y == 0) & ~joined, fit & (y == 1) & ~joined, fit & (y == 2)
wr, wf, tw = evenly(real), evenly(fake), evenly(fit & (g == "two real joined"))
hi = edge(q[real], wr[real], 1 - FALSE_ALARMS)
low = min(edge(q[fake], wf[fake], MISSED), hi - 0.3)
best = max(((mix & (ai >= a) & (clean >= c) & (q > f)).sum(), a, c, f) for a in np.arange(0.05, 0.4, 0.025) for c in np.arange(0.15, 0.5, 0.05) for f in np.arange(-10, 4, 1.0)
           if wr[(ai >= a) & (clean >= c) & (q > f) & (q < hi)].sum() < 0.01 and tw[(ai >= a) & (clean >= c) & (q > f)].sum() < 0.05 and wf[(ai >= a) & (clean >= c) & (q > f)].sum() < 0.04)
_, a, c, f = map(float, best)
k = 2 * np.log(4) / (hi - low)
W = {"scale": float(k), "shift": float(np.log(4) - k * hi), "mixed_ai": round(a, 3), "mixed_clean": round(c, 3), "mixed_from": float(sig(k * f + np.log(4) - k * hi))}


def bands(kind):
    q, ai, clean, was = load(kind)
    p = sig(W["scale"] * q + W["shift"])
    m = (ai >= a) & (clean >= c) & (p > W["mixed_from"])
    return np.where(m, "mixed", np.where(p >= 0.8, "ai", np.where(p <= 0.2, "real", "unsure"))), np.where(was >= 0.8, "ai", np.where(was <= 0.2, "real", "unsure"))


def table(kind, g, keep, title):
    new, old = (b[keep] for b in bands(kind))
    print(f"\n{title:42} AI  Mixed Unverified Real  | before: AI Unverified Real")
    for n in dict.fromkeys(g[keep]):
        i = g[keep] == n
        r = lambda b, *names: " ".join(f"{100 * (b[i] == x).mean():6.0f}" for x in names)
        print(f"  {n:30} n={i.sum():4} {r(new, 'ai', 'mixed', 'unsure', 'real')}  | {r(old, 'ai', 'unsure', 'real')}")


if __name__ == "__main__":
    name = np.array([f"{a} [{'real' if b == 0 else 'AI' if b == 1 else 'mix'}]" for a, b in zip(g, y)])
    order = np.array([r[1] for r in L.rows()])
    table("live", order, np.ones(len(order), bool), "REAL POSTS FROM THE INTERNET")
    table("hard", np.array(["all real" if b == 0 else "all AI" if b == 1 else "all joined" for b in y]), (use == "test"), "TEST PICTURES TOGETHER")
    table("hard", name, use == "test", "TEST PICTURES")
    print(json.dumps(W))
    if "install" in sys.argv:
        (ROOT.parent / "engine/combine.json").write_text(json.dumps(W))
        print("installed")
