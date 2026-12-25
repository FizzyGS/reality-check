"""Edges for the model that runs on the phone alone: it sees only the middle of the picture. Fitted on "fit" rows only.

Usage: python bench/pick_phone.py
"""
import numpy as np
import fit_new as F
import live_test as L

sig = lambda x: 1 / (1 + np.exp(-x))
new, old = (np.load(F.T / f"hard_{n}.npz")["p"][:, 1] for n in ("v4", "phone_human"))
hi, low = F.edge(new[F.real], F.wr[F.real], 1 - F.FALSE_ALARMS), F.edge(new[F.fake], F.wf[F.fake], 0.07)
low = min(low, hi - 0.2)
print("edges", round(float(sig(low)), 3), round(float(sig(hi)), 3))
ln, lb = (np.load(F.T / f"live_{n}.npz")["p"][:, 1] for n in ("v4", "phone_human"))
order = np.array([r[1] for r in L.rows()])
kinds = np.array(["all real" if b == 0 else "all AI" if b == 1 else "all joined" for b in F.y])
for g, a, b in ((order, ln, lb), (kinds[F.use == "test"], new[F.use == "test"], old[F.use == "test"])):
    for n in dict.fromkeys(g):
        i = g == n
        s = lambda q, l, h: f"{100 * (q[i] >= h).mean():4.0f} {100 * ((q[i] < h) & (q[i] > l)).mean():4.0f} {100 * (q[i] <= l).mean():4.0f}"
        print(f"  {n:26} AI/unverified/real {s(new if a is new else a, low, hi)}  | before {s(b, np.log(.1 / .9), np.log(.87 / .13))}")
