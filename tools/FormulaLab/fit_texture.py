"""Fit local contrast attenuation to offset log-RGB changes on calibration charts."""

import numpy as np

from common import romm, save, unit
from supplement import pairs
from texture import bands, basis, log_rgb


def samples():
    rng = np.random.default_rng(417)
    for group in (None, "data", "scenes", "ranges", "meter"):
        for c, src, dst in pairs(["Texture"], group):
            if c["parameters"]["Texture"] != 100:
                continue
            x, y = [unit(romm(v)) for v in (src, dst)]
            z, t = log_rgb(x), log_rgb(y)
            use = (y.min(-1) > 0.001) & (y.max(-1) < 0.998)
            ids = np.flatnonzero(use)
            pick = rng.choice(ids, min(len(ids), 11000), replace=False)

            def take(v, pick=pick):
                return v.reshape(-1, 3)[pick]

            blocks = []
            for parts in bands(z):
                blocks.extend(basis(*(take(v) for v in parts)))
            gram = np.stack([*blocks, take(z - t)], axis=-1)
            w = 0.15 + 4 * take(y) * (1 - take(y))
            yield c["source"], gram.reshape(-1, len(blocks) + 1).astype(float), w.ravel().astype(float)


def fit():
    data = list(samples())
    p = None
    for i in range(6):
        gram = 0.0
        for name, m, w in data:
            weights = w if p is None else w / np.sqrt(1 + ((m @ p) / 0.025) ** 2)
            gram += m.T @ (m * weights[:, None])
        p = np.r_[np.linalg.solve(gram[:-1, :-1] + 0.4 * np.eye(len(gram) - 1), -gram[:-1, -1]), 1.0]
    for name, m, w in data:
        print(name, np.mean(abs(m @ p)), np.mean(abs(m[:, -1])))
    save("texture", p[:-1].reshape(4, -1).tolist())


if __name__ == "__main__":
    fit()
