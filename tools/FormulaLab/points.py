"""Signed black and white endpoints in the shared scene coordinate."""

from functools import lru_cache

import numpy as np

from common import chord, coefficients, transform, unit
from tone import scene


@lru_cache
def parameters():
    return coefficients("points")


def lift(t, s, p):
    # A common RGB multiplier, as a function of green-weighted brightness.
    k = np.polynomial.polynomial.polyval(s, p)
    return s * (1 - t) ** 2 / (k * (1 + 8 * t) + 9 * s * t)


def roll(t, s, p):
    # Suppress Whites, with zero change at both endpoints.
    a = np.polynomial.polynomial.polyval(2 * s - 1, p)
    shape = np.polynomial.polynomial.polyval(2 * np.sqrt(t) - 1, a)
    return -t * (1 - t * t) * s / (s + (1 - s) * np.maximum(shape, 0.002))


def black_depth(s, p):
    z = max(0.0, (s - 0.25) / 0.75)
    return 0.02 * s + z * z * np.polynomial.polynomial.polyval(z, p)


def drop(t, s, p):
    # Straight black displacement with a logarithmic toe.
    depth = black_depth(s, p["black"])
    z = unit(np.log2(0.45 / np.maximum(max(0.001, 0.49 * depth), t)) / 8)
    a = np.polynomial.polynomial.polyval(2 * s - 1, p["toe"])
    shape = z * np.polynomial.polynomial.polyval(2 * z - 1, a)
    return unit(t - (1 - t) * depth * unit(1 - shape))


def raise_white(t, strength):
    return unit(t + strength * t * t / (1 + t))


def change(t, white, black, p, headroom=None):
    def luma(x):
        return (x[..., 0] + 2 * x[..., 1] + x[..., 2]) * 0.25

    if white > 0:
        if headroom is None:
            from meter import stops

            headroom = stops(t)
        amount = np.exp2(2 * float(headroom) * white ** np.sqrt(2.0)) - 1
        t = chord(t, lambda x: raise_white(x, amount), inset=False)
    elif white < 0:
        t = t * (1 + roll(luma(t), -white, p["roll"]))[..., None]
    if black > 0:
        d = 1 + lift(luma(t), black, p["lift"])
        t = chord(t, lambda x: x * d, inset=False)
    elif black < 0:
        t = drop(t, -black, p)
    return t


def points(rgb, p):
    white, black = p.get("Whites2012", 0) / 100.0, p.get("Blacks2012", 0) / 100.0
    if not white and not black:
        return rgb

    def render(x):
        t = change(chord(x, scene()), white, black, parameters())
        return chord(t, scene().display)

    return transform(rgb, render)
