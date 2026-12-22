"""Recover the incremental white point from the unclipped, uncompressed region."""

import numpy as np
from scipy.optimize import least_squares

from balance import INVERSE, B, uv
from common import chord, romm, save, unit
from supplement import pairs
from tone import scene


def observations():
    for c, x, y in pairs(["WhiteBalance"], "balance"):
        p = c["parameters"]
        t = p["IncrementalTemperature"] / 100
        v = p["IncrementalTint"] / 100
        # A neutral tint locates the locus. Negative tint fixes the direction
        # without using points where the blue cone is limited.
        if v not in (-1.0, 0.0):
            continue
        x, y = [unit(romm(z.reshape(-1, 3)[::4].astype(float))) for z in (x, y)]
        a, b = chord(x, scene()), chord(y, scene())
        use = (
            (y.max(-1) < 0.38)
            & (y.min(-1) > 0.001)
            & (x.min(-1) > 0.002)
            & (x.max(-1) < 0.8)
            & (b.max(-1) < 0.175)
        )
        m = np.linalg.lstsq(a[use], b[use], rcond=None)[0].T
        white = INVERSE @ (1 / np.diag(B @ m @ INVERSE))
        yield (t, v), uv(white)


def fit():
    seen = dict(observations())
    seen[0.0, 0.0] = uv(np.ones(3))
    data = []
    for t in np.linspace(-1, 1, 21).round(2):
        base = seen[t, 0.0]
        direction = base - seen[t, -1.0]
        data.append([*base, np.arctan2(-direction[0], direction[1])])
    data = np.array(data)
    basis = np.vander(np.linspace(-1, 1, 21), 8, increasing=True)[:, 1:]
    slopes = []
    for y in (data - data[10]).T:
        result = least_squares(lambda c, y=y: basis @ c - y, np.zeros(7), loss="soft_l1", f_scale=0.00008)
        if not result.success:
            raise RuntimeError(result.message)
        slopes.append(result.x)
    save("balance", np.vstack([data[10], np.array(slopes).T]).tolist())


if __name__ == "__main__":
    fit()
