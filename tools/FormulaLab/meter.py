"""Estimate the positive White threshold in stops from the distribution of scene light."""

from functools import lru_cache

import numpy as np

from common import coefficients, smooth
from spatial import guide, luminance


def features(t):
    y = np.clip(luminance(t), 0.0, 1.0)
    stride = max(1, int(2 ** np.ceil(np.log2(max(y.shape) / 192))))

    def reduced(v):
        return guide(v, int(np.ceil(max(y.shape) / stride)))

    v = reduced(y)
    eps = 1 / 4096

    def down(x):
        return -np.log2(x + eps)

    z = down(guide(y, 768))
    # Find populations concentrated in one or two sharp histogram peaks.
    bins = 4096
    step = np.rint(np.clip(z / 12, 0, 1) * bins).astype(int)
    freq = np.bincount(step.ravel(), minlength=bins + 1)
    first = np.argmax(freq)
    a = np.abs(step - first) <= 2
    freq[max(0, first - 2) : first + 3] = 0
    second = np.argmax(freq)
    b = (np.abs(step - second) <= 2) & (~a)
    if b.mean() < 0.0008 or np.abs(first - second) < 12:
        b = b & False
    hi = float(np.mean(z[a]))
    lo = float(np.mean(z[b])) if b.any() else hi
    p, q = a.mean(), b.mean()
    if hi < lo:
        hi, lo = lo, hi
        p, q = q, p
    fraction = 1.0 - (p + q)
    f = smooth(0.001, 0.008, fraction)
    smooth_scene = smooth(0.036, 0.096, fraction)
    if not smooth_scene:
        continuous = np.zeros(27)
    else:
        w = reduced(t.max(-1))
        u = down(v)
        zc = down(w)
        zq = np.quantile(z, [0, 0.002, 0.009, 0.02, 0.04, 0.1, 0.5, 0.95])
        vq = np.quantile(u, [0, 0.002, 0.009, 0.02, 0.04, 0.1, 0.5, 0.95])
        cq = np.quantile(zc, [0, 0.002, 0.009, 0.025, 0.1, 0.5])
        h = np.histogram(u, bins=96, range=(-0.0005, 12))[0] / u.size
        support = np.minimum(0.005, h)
        occ = np.cumsum(support)
        continuous = np.array(
            [
                1,
                zq[2],
                zq[5],
                zq[7] * 0.3,
                *vq[:6],
                vq[6] * 0.5,
                vq[7] * 0.3,
                *cq[1:5],
                np.mean(u),
                np.mean(zc),
                np.std(u),
                v.mean() * 2.0,
                np.mean(w - v) * 6,
                h.max(),
                np.sum(h**0.5) * 0.2,
                *(occ[[5, 12, 22, 34]] * 12),
            ]
        )
    # On uniform or exactly two-level charts the darker value determines the clip.
    if f == 0 or smooth_scene == 1:
        return max(0.0, hi), smooth_scene, continuous
    # A very sparse field can contain either a thin tonal gradient or a
    # transition where a thumbnail sample mixes two flat regions. Measure
    # those separately. A sharp edge can shift the inferred clip by a stop.
    num = np.sqrt(v.size)
    support = np.sqrt(fraction)
    coverage = np.clip((support - 0.125) * 20, -0.48, 0.9)
    height = (num - 125) / 60
    ramp = np.clip((num - 90) / 65, 0, 1)
    plateau = 1.20 + 0.04 * height
    split = smooth(2.55 + 0.1 * (1 - ramp), 2.605 + 0.18 * (1 - ramp), hi)
    plateau += split * (min(2.74 + 0.38 * ramp, 0.78 * hi + 0.85) - plateau)
    dark = min(hi, 3.15 + 0.20 * hi + 1.1 * ramp)
    plateau += smooth(3.64 + 0.34 * ramp, 3.76 + 0.34 * ramp, hi) * (dark - plateau)
    plateau -= 0.14 * (1 - smooth(0.02, 0.1, hi))
    u = smooth(0.076, 0.122, support)
    plateau += (1 - u) * (hi - plateau)
    plateau += smooth(0.125, 0.23, support) * (min(hi, 3.38) - plateau) * smooth(3.3, 4.1, hi)
    # The rank at the bright edge drops as the bright area grows.
    broad = 4.40 + 0.12 * height - 2.05 * coverage - 3.11 * q + 1.86 * q * q - 1.85 * q**3
    pair = min(hi, broad)
    if q > 0:
        # Distinct end levels must survive area reduction.
        mix = (v + eps - 2**-hi) / max(1e-7, 2**-lo - 2**-hi)
        resolved = smooth(0.00005, 0.003, np.mean(abs(mix - 1) < 0.01))
        candidate = 0.5 * (hi + lo) + 0.20 - 0.019 * (hi - lo)
        for k in (0.75, 0.5, 0.25):
            mass = np.mean(abs(mix - k) < 0.012)
            weight = resolved * smooth(0.0003, 0.004, mass)
            bound = candidate + 2.56 * (0.5 - k)
            pair -= weight * max(0, pair - bound)
        pair -= 0.66 * resolved * smooth(0.006, 0.014, np.mean((mix > 0.1) & (mix < 0.9)) - fraction)
    weight = smooth(0.0005, 0.008, min(p, q))
    plate = plateau + weight * (pair - plateau)
    return np.clip(hi + f * (plate - hi), 0, 12), smooth_scene, continuous


@lru_cache
def constants():
    return np.array(coefficients("meter")["weights"])


def stops(t):
    flat, blend, x = features(t)
    return float(np.clip(flat + blend * (x @ constants() - flat), 0.0, 12.0))
