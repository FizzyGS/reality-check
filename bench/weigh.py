"""Tries simple ways to join the models and shows the bands people would see. Nothing here is fitted on the real posts of 24 December."""
import sys
import numpy as np
import hard_test as H, live_test as L
from sklearn.linear_model import LogisticRegression
T = L.ROOT / "data/tests"
lo = lambda p: np.log(np.clip(p, 1e-3, 1 - 1e-3) / (1 - np.clip(p, 1e-3, 1 - 1e-3)))
def X(k):
    s = lo(np.load(T / f"{k}_smaug.npy")).mean(1)
    o = [np.clip(np.load(T / f"{k}_{n}.npz")["p"], -6.9, 6.9).mean(1) for n in ("v4", "v4big")]
    return np.stack([s, *o], 1)
rows = H.both()
g, y, use = (np.array([r[i] for r in rows]) for i in (1, 2, 3))
Y, fit = (y > 0).astype(int), use == "fit"
A, B = X("hard"), X("live")
hard = np.isin(g, ["ai edit", "edit source", "real + AI joined", "two real joined"])
w = np.zeros(len(g))
for k in set(zip(g[fit], Y[fit])):
    m = fit & (g == k[0]) & (Y == k[1]); w[m] = (0.4 if k[0] in ("ai edit", "edit source", "real + AI joined", "two real joined") else 1) / m.sum()
for c in (0, 1): w[fit & (Y == c)] /= w[fit & (Y == c)].sum()
lg = np.array([r[1] for r in L.rows()])
def edge(v, ww, q):
    i = np.argsort(v); return v[i][np.searchsorted(np.cumsum(ww[i]) / ww.sum(), q)]
def report(name, a, b):
    r, f = fit & (Y == 0), fit & (Y == 1) & ~hard
    hi, low = edge(a[r], w[r], .97), edge(a[f], w[f], .05)
    low = min(low, hi - .3)
    print(f"\n{name}: AI/unsure/real")
    for n in dict.fromkeys(lg):
        q = b[lg == n]; print(f"  live {n:26} {100*(q>=hi).mean():5.0f} {100*((q<hi)&(q>low)).mean():5.0f} {100*(q<=low).mean():5.0f}")
    for lab, m in (("test real", (use == "test") & (Y == 0) & ~hard), ("test AI", (use == "test") & (Y == 1) & ~hard)):
        q = a[m]; print(f"  {lab:31} {100*(q>=hi).mean():5.0f} {100*((q<hi)&(q>low)).mean():5.0f} {100*(q<=low).mean():5.0f}")
m = LogisticRegression(max_iter=3000).fit(A[fit], Y[fit], sample_weight=w[fit] * fit.sum())
print("fitted", m.coef_)
report("fitted, three models", m.decision_function(A), m.decision_function(B))
for name, c in (("equal votes", (1, 1, 1)), ("big ready-made x2", (2, 1, 1)), ("smaug + v4big", (1, 0, 1)), ("smaug + v4", (1, 1, 0))):
    c = np.array(c); report(name, A @ c, B @ c)
