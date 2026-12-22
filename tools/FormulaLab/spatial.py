"""Small and large neighborhoods for the spatial operators."""

import numpy as np
from scipy.ndimage import gaussian_filter, uniform_filter, zoom

from common import chord
from tone import scene


def luminance(t):
    return t @ np.array([0.30, 0.59, 0.11], dtype=t.dtype)


def scaled(x, shape):
    if x.shape[:2] == shape:
        return x
    factors = [a / b for a, b in zip(shape, x.shape)]
    return zoom(x, (*factors, *([1.0] * (x.ndim - 2))), order=1, grid_mode=True, mode="reflect")


def guide(x, limit=512):
    f = max(1, int(np.ceil(max(x.shape[:2]) / limit)))
    if f == 1:
        return x
    return uniform_filter(x, (f, f) + ((1,) if x.ndim > 2 else ()), mode="reflect")[
        min(x.shape[0] - 1, f // 2) :: f, min(x.shape[1] - 1, f // 2) :: f
    ]


def blur(x, sigma):
    return gaussian_filter(x, sigma, axes=(0, 1), mode="reflect")


def moments(x, sigma):
    mean = blur(x, sigma)
    return mean, np.sqrt(np.maximum(0.0, blur(x * x, sigma) - mean * mean))


def adjust(t, ev):
    factor = np.exp2(np.clip(ev, -12, 12))
    return chord(chord(t, lambda x: factor * x, inset=False), scene().display)


def light(rgb, h, s):
    from light import response

    return response(rgb, h / 100.0, s / 100.0)
