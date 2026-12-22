"""Estimate change in square-root brightness and stops from opposite slider ends."""

import numpy as np

from clarity import hard_basis, hard_maps, soft_basis, soft_maps
from common import chord, romm, save, unit
from supplement import pairs
from tone import scene


def samples(soft):
    rng = np.random.default_rng(416)
    for group in (
        (None, "data", "scenes", "ranges", "meter")
        if soft
        else (None, "data", "fields", "scenes", "ranges", "meter")
    ):
        for c, x, y in pairs(["Clarity"], group):
            if c["parameters"]["Clarity2012"] != (-100 if soft else 100):
                continue
            t, out = [chord(unit(romm(a)), scene()) for a in (x, y)]
            u, v = t.max(-1), out.max(-1)
            ok = (u > 0.001) & (v > 0.0004) & (v < 0.97) & (u < 0.999)
            ids = np.flatnonzero(ok)
            n = 2100 if group == "fields" else 6400
            pick = rng.choice(ids, min(len(ids), n), replace=False)
            if not pick.size:
                continue

            def take(a, pick=pick):
                return a.ravel()[pick]

            mag = take(v) / take(u)
            if soft:
                maps = [take(a) for a in soft_maps(t)]
                X = soft_basis(maps)
                goal = maps[0] * (np.sqrt(mag) - 1.0)
                w = 0.4 + unit(take(u) * 6)
            else:
                maps = [take(a) for a in hard_maps(t)]
                X = hard_basis(maps)
                goal = np.log2(mag)
                w = 0.03 + np.minimum(1.0, np.sqrt(take(v) * 4))
                w *= 0.5 + np.maximum(0.1, 1 - np.abs(take(v) - 0.28))
            yield c["source"], np.column_stack([X, -goal]).astype(float), w.astype(float)


def fit():
    out = {}
    for soft in [True, False]:
        data = list(samples(soft))
        ridge = 0.00006 if soft else 8.0
        tol = 0.004 if soft else 0.07
        p = None
        for _ in range(6):
            gram = 0.0
            for name, m, w in data:
                r = w if p is None else w / np.sqrt(1 + ((m @ p) / tol) ** 2)
                gram += m.T @ (m * r[:, None])
            p = np.r_[np.linalg.solve(gram[:-1, :-1] + ridge * np.eye(len(gram) - 1), -gram[:-1, -1]), 1.0]
        for src, m, w in data:
            print(src, np.round([np.mean(abs(m @ p)), np.mean(abs(m[:, -1]))], 5))
        out["soft" if soft else "hard"] = p[:-1].tolist()
    save("clarity", out)


if __name__ == "__main__":
    fit()
