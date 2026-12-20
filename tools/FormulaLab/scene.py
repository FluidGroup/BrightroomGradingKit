"""Monotone rational-quadratic curve, with a closed-form inverse."""

import numpy as np

from common import coefficients, unit


class Scene:
    """Linear ROMM display to a fitted scene coordinate. No per-pixel search iteration."""

    def __init__(self, data=None):
        data = coefficients("scene") if data is None else data
        x, y, d = (np.asarray(data[k]) for k in ("x", "y", "slope"))
        if (
            x.ndim != 1
            or len(x) < 2
            or x.shape != y.shape
            or d.shape != x.shape
            or not np.isfinite([x, y, d]).all()
            or not np.all((np.diff(x) > 0) & (np.diff(y) > 0))
            or not np.all(d > 0)
            or x[0] != 0
            or y[0] != 0
            or x[-1] != 1
            or y[-1] != 1
        ):
            raise ValueError("Curve must increase from 0 to 1")
        self.x, self.y, self.d = x, y, d

    def __call__(self, v, inverse=False):
        v = unit(np.asarray(v, dtype=np.float32 if getattr(v, "dtype", None) == np.float32 else np.float64))
        x, y, d = (a.astype(v.dtype, copy=False) for a in (self.x, self.y, self.d))
        i = np.searchsorted((y if inverse else x)[1:-1], v)
        x0, y0 = x[i], y[i]
        dx, dy = x[i + 1] - x0, y[i + 1] - y0
        m, left, right = dy / dx, d[i], d[i + 1]
        b = left + right - 2 * m
        if inverse:
            h = (v - y0) / dy
            a, q, c = m - left + h * b, left - h * b, -m * h
            t = -2 * c / (q + np.sqrt(np.maximum(q * q - 4 * a * c, 0)))
            return x0 + dx * unit(t)
        t = (v - x0) / dx
        r = t * (1 - t)
        return y0 + dy * (m * t * t + left * r) / (m + b * r)

    def display(self, value):
        return self(value, inverse=True)
