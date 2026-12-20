"""Texture in offset log RGB with a shared local covariance over each band."""

from functools import lru_cache

import numpy as np

from common import chord, coefficients, transform, unit
from spatial import blur
from tone import scene

OFFSET = 0.01


def strength(s):
    if s >= 0:
        return np.expm1(-1.11 * s) / np.expm1(-1.11)
    return -0.865 * np.expm1(0.867 * s) / np.expm1(-0.867)


def log_rgb(x):
    return np.log2(chord(x, scene()) + OFFSET)


def bands(z, scale=1.0):
    var = z * z
    cross = z * np.roll(z, -1, axis=-1)
    prev = z
    for radius in (1.0, 3.0, 7.0, 14.0):
        r = radius * scale
        avg = blur(z, r)
        diagonal = np.maximum(0.0, blur(var, r) - avg * avg)
        off = blur(cross, r) - avg * np.roll(avg, -1, axis=-1)
        yield prev - avg, diagonal, off, z - avg
        prev = avg


def whitened(x, diag, off, factor):
    # Multiply by (I + factor * covariance)^-1 via cofactors.
    a, b, c = np.moveaxis(1 + factor * diag, -1, 0)
    u, v, w = np.moveaxis(factor * off, -1, 0)
    p, q, r = np.moveaxis(x, -1, 0)
    ax, by, cz = b * c - v * v, a * c - w * w, a * b - u * u
    ab, bc, ca = v * w - c * u, u * w - a * v, u * v - b * w
    det = np.maximum(1.0, a * ax + u * ab + w * ca)
    return (
        np.stack([ax * p + ab * q + ca * r, ab * p + by * q + bc * r, ca * p + bc * q + cz * r], axis=-1)
        / det[..., None]
    )


def basis(band, diag, off, d):
    v = diag.mean(axis=-1, keepdims=True)
    q = (d * d).mean(axis=-1, keepdims=True)
    yield band
    yield band / (1 + 4 * v)
    yield band / (1 + 16 * v)
    yield band / (1 + 4 * q)
    yield band / (1 + 4 * (v + q))
    inv = whitened(band, diag, off, 1.0)
    yield inv
    yield whitened(band, diag, off, 5.0)
    yield inv / (1 + q)
    local = whitened(d, diag, off, 2.0)
    yield local
    yield local / (1 + q)
    yield d / (1 + 12 * v)
    yield d / (1 + 4 * diag)
    yield d / (1 + q)
    yield d / (1 + 3 * d * d)
    yield band / (1 + 3 * diag)
    yield band / (1 + 3 * band * band)
    yield np.broadcast_to((band / (1 + v)).mean(-1, keepdims=True), d.shape)
    yield inv / (1 + 3 * diag)
    yield inv / (1 + 3 * band * band)
    yield band / (1 + 8 * (v + d * d))


@lru_cache
def weights():
    return np.asarray(coefficients("texture"))


def texture(rgb, amount, scale=1.0):
    if not amount:
        return rgb

    def apply(x):
        z = log_rgb(x)
        detail = np.zeros_like(z)
        for parts, params in zip(bands(z, scale), weights(), strict=True):
            for k, value in zip(params, basis(*parts), strict=True):
                detail += float(k) * value
        result = unit(np.exp2(z + strength(amount / 100) * detail) - OFFSET)
        return chord(result, scene().display)

    return transform(rgb, apply)
