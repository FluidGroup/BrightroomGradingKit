"""Saturation and Vibrance in one scene coordinate, with no RGB atlas."""

import numpy as np

from common import Y, ratio, unit


def hue6(x, lo, hi):
    r, g, b = (x[..., i] for i in range(3))
    span = hi - lo
    return (
        np.where(
            hi == r, ratio(g - b, span), np.where(hi == g, 2 + ratio(b - r, span), 4 + ratio(r - g, span))
        )
        % 6
    )


def vibrance(m, v, hue, t):
    """Update the two inset samples, retaining hue until the mixer rotates it."""
    s = unit(ratio(v - m, v))
    dark = 1 - unit(1 - 16 * v) ** 2
    z = s * (1 - s)
    level = v + t * (0.25 if t > 0 else 1) * v * (1 - v) * z * (2 - z) * dark
    if t <= 0:
        sat = s * (1 + 0.25 * t) * (1 + t - 0.5 * t * s * (1 + s) * dark)
    else:
        h = (hue + 1) % 6 - 1
        skin = unit(np.minimum(h + 1, 4 * (0.75 - h)))
        protect = skin * (1 - s * s)
        boost = 1 - (1 - t) * protect
        level = v + (level - v) * boost
        influence = (1 - (17 / 35) * protect) * boost
        sat = s / (1 - (5 / 6) * t * (1 - s) * (1 - v * (1 - s)) * dark * influence)
    return level * (1 - sat), level


def saturation(x, t):
    return unit(x + t * (x - (x @ Y.astype(x.dtype))[..., None]))
