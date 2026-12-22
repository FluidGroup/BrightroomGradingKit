"""Estimate atmospheric mixing from both ends of the Dehaze control."""

import numpy as np

from common import chord, ratio, romm, save, unit
from dehaze import airlight, basis, maps
from supplement import pairs
from tone import scene


def samples():
    rng = np.random.default_rng(419)
    for group in (None, "data", "fields", "scenes", "ranges", "meter"):
        sources = {}
        for c, x, y in pairs(["Dehaze"], group):
            k = c["parameters"]["Dehaze"]
            if abs(k) == 100:
                sources.setdefault(c["source"], {0: x})[k] = y
        for src, raw in sources.items():
            x = chord(unit(romm(raw[0])), scene())
            air = airlight(x)
            n = 4800 if group == "fields" else 11200
            ids = rng.choice(np.prod(x.shape[:2]), min(n, np.prod(x.shape[:2])), replace=False)

            def take(v, ids=ids):
                return v.reshape(-1, 3)[ids]

            X = basis([v.ravel()[ids] for v in maps(x, air)])
            t = take(x)
            d = t - air
            mag = np.linalg.norm(d, axis=-1)
            for positive in (True, False):
                y = chord(unit(romm(take(raw[100 if positive else -100]))), scene())
                p = ratio(np.sum((y - t) * d, axis=1), mag**2)
                z = 1 - 1 / np.maximum(1 + p, 1) if positive else 1 - (1 - unit(-p)) ** 0.2
                u = mag / np.sqrt(0.01 + y.max(-1))
                w = u / (1 - z) ** 2 if positive else u * (1 - z) ** 4
                j = (mag > 0.01 * air.mean()) & (z < 0.85) & (p >= -0.005 if positive else p <= 0.005)
                if positive:
                    j &= y.max(-1) < 0.998
                else:
                    j &= p > -0.999
                yield src, positive, np.column_stack([X[j], -z[j]]).astype(float), w[j].astype(float)


def fit():
    data = list(samples())
    result = {}
    for positive in (True, False):
        p = None
        for _ in range(7):
            gram = 0.0
            for name, key, m, w in data:
                if key != positive:
                    continue
                r = w if p is None else w / np.sqrt(1 + ((m @ p) / 0.009) ** 2)
                gram += m.T @ (m * r[:, None])
            p = np.r_[np.linalg.solve(gram[:-1, :-1] + 0.17 * np.eye(len(gram) - 1), -gram[:-1, -1]), 1.0]
        result["remove" if positive else "add"] = p[:-1].tolist()
    save("dehaze", result)


if __name__ == "__main__":
    fit()
