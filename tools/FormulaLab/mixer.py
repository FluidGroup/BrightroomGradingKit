"""Eight-band HSL adjustments on the inset hue line."""

import numpy as np

from common import ends, ratio, smooth, unit
from intensity import hue6, vibrance

BANDS = ("Red", "Orange", "Yellow", "Green", "Aqua", "Blue", "Purple", "Magenta")
CENTERS = np.array([0, 30, 55, 95, 160, 230, 275, 330, 360]) / 60


def hue_rgb(h):
    """Hexcone unit colour, minimum zero and maximum one."""
    r = unit(abs(h - 3) - 1)
    g = unit(2 - abs(h - 2))
    b = unit(2 - abs(h - 4))
    return np.stack((r, g, b), axis=-1)


def amounts(h, p):
    # A circular Hermite spline. Zero slope at extrema and plateaus.
    gaps = np.diff(CENTERS)
    values = np.array(
        [
            [p.get(k + "Adjustment" + name, 0) / 100 for name in BANDS]
            for k in ("Hue", "Saturation", "Luminance")
        ]
    )
    values[0] *= np.maximum(0.5, 0.9 * np.where(values[0] > 0, gaps, np.roll(gaps, 1)))
    left = values - np.roll(values, 1, axis=1)
    right = np.roll(values, -1, axis=1) - values
    tangent = np.where(left * right > 0, 1.5 * (left + right) / (np.roll(gaps, 1) + gaps), 0)
    limit = 3 * np.minimum(abs(left / np.roll(gaps, 1)), abs(right / gaps))
    tangent = np.clip(tangent, -limit, limit)
    out = [np.zeros_like(h) for _ in range(3)]
    for i in range(len(BANDS)):
        if not (values[:, i].any() or tangent[:, i].any()):
            continue
        d = (h - float(CENTERS[i]) + 3) % 6 - 3
        t = np.where(d < 0, -d / float(gaps[i - 1]), d / float(gaps[i]))
        w = 1 - smooth(0, 1, t)
        slope = d * unit(1 - t) ** 2
        for j in range(3):
            out[j] += w * float(values[j, i]) + slope * float(tangent[j, i])
    return out


def inset(h):
    m = 1 - abs(h % 2 - 1)
    width = 0.5 * m * (1 - m)
    return width * (1 - m), width * m


def mix(t, p):
    """Rotate the hue and restore the two extrema before display clipping."""
    lo, hi = ends(t)
    h = hue6(t, lo, hi)
    dh, sat, lum = amounts(h, p)
    a, b = inset(h)
    m, v = lo + a * (hi - lo), hi - b * (hi - lo)
    # Two monotone quadratic adjustments, driven by scene chroma.
    k = lum * (1 - (1 - (v - m)) ** 8)
    for _ in range(2):
        v = v + k * v * (1 - v)
        m = m + k * m * (1 - m)
    if p.get("Vibrance", 0):
        m, v = vibrance(m, v, h, p["Vibrance"] / 100.0)
    s = ratio(v - m, v)
    down = 0.5 * np.minimum(sat, 0) * (v - m)
    up = np.maximum(sat, 0) * (5 / 6) * (1 - s) * (1 - m) * (1 - unit(1 - 16 * v) ** 2)
    m = v * (1 - s / (1 - up)) - down
    v = v + down
    h = (h + dh) % 6
    a, b = inset(h)
    extent = (v - m) / (1 - a - b)
    low, high = unit(m - a * extent), unit(v + b * extent)
    return low[..., None] + hue_rgb(h) * (high - low)[..., None]
