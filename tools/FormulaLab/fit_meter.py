"""Measure white headroom independently of the slider using unclipped RGB extrema."""

import numpy as np

from common import chord, ends, romm, save, unit
from meter import features
from supplement import pairs
from surrounds import sample_pairs
from tone import scene


def strength(t, target, amount=100):
    a, b = (np.stack(ends(x), axis=-1) for x in (t, target))
    use = (a > 0.008) & (b < 0.95) & (b - a > 0.0002)
    if use.sum() < 30:
        return None
    delta = np.median((b[use] - a[use]) * (1 + a[use]) / a[use] ** 2)
    return float(0.5 * np.log2(1 + delta) / (amount / 100.0) ** np.sqrt(2.0))


def samples():
    sources = [pairs(["Whites"], folder) for folder in (None, "data", "scenes", "ranges", "meter")]
    for rows in sources + [sample_pairs("calibration")]:
        for c, x, y in rows:
            amount = c["parameters"]["Whites2012"]
            if amount != 100:
                continue
            t = chord(unit(romm(x)), scene())
            _flat, blend, values = features(t)
            if blend <= 0.5:
                continue
            z = chord(unit(romm(y)), scene())
            m = strength(t, z)
            if m is not None:
                yield c["source"], values, m


def fit():
    data = list(samples())
    x = np.stack([v for s, v, m in data])
    y = np.array([m for s, v, m in data])
    prior = np.zeros(x.shape[1])
    # Most of the variation is in the bright tail of the reduced image.
    prior[[0, 8, 13, 16]] = [0.89, 0.38, 0.33, 0.12]
    a = np.linalg.solve(x.T @ x + 0.65 * np.eye(len(prior)), x.T)
    coeff = prior + a @ (y - x @ prior)
    prediction = x @ coeff
    residual = (y - prediction) / (1 - np.sum(x * a.T, axis=1))
    for (key, _, m), p, d in zip(data, prediction, residual):
        print(key, round(m, 4), round(p, 4), round(m - d, 4))
    print(
        "Mean absolute error (stops), in sample and leave-one-image-out",
        np.mean(abs(prediction - y)),
        np.mean(abs(residual)),
    )
    save("meter", {"weights": coeff.tolist()})


if __name__ == "__main__":
    fit()
