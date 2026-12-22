"""A statistical reproduction. No Lightroom noise samples or seeds are used."""

from functools import lru_cache

import numpy as np
from scipy.ndimage import convolve1d

from common import coefficients, decode, encode, transform, unit


def geometry(diagonal, size):
    # The reference camera-raw grain is screen-space. Two resolutions with
    # equal area but different aspect ratios produce different spectra.
    return max(-0.36, (diagonal / 600.0 - 1) * size / 100.0)


def widths(x, p):
    # Finite slope at the lower bound and asymptotically proportional radii.
    a, b, c = np.asarray(p).reshape(3, -1)
    return a + b * x + c * x / (x + 1.5)


def amplitudes(x, p):
    # Hold noise power at the edge of the observed range for larger images.
    x = min(x, 5.01)
    t = x / (x + 1.5)
    return np.exp(np.polynomial.polynomial.polyval(t, p))


def softness(d, size, p):
    if size <= 25:
        return 0.0
    a, b, c, k = p
    return max(0.01, a + b * (max(0.0, d / 600 - 1) ** c) * ((size - 25) / 75) ** k)


def taps(sigma, radius):
    x = np.arange(-radius, radius + 1)
    kernel = np.exp(-0.5 * (x / max(0.01, sigma)) ** 2)
    return kernel / kernel.sum()


def separable(values, kernel):
    return convolve1d(convolve1d(values, kernel, axis=0), kernel, axis=1)


def noise(shape, x, roughness, seed, params):
    radius = max(4, int(np.ceil(4 * max(widths(x, params["widths"])))))
    a, b, c = [taps(s, radius) for s in widths(x, params["widths"])]
    # The energy of a separable kernel (or difference of two such kernels)
    # is known before rendering. There is no image-wide normalization.
    hi_norm = np.linalg.norm(np.outer(a, a) - np.outer(b, b))
    lo_norm = c @ c
    high, low = amplitudes(x, params["amplitudes"])
    rng = np.random.default_rng(seed)
    field = rng.standard_normal(shape, dtype=np.float32)
    band = separable(field, a) - separable(field, b)
    diffuse = separable(rng.standard_normal(shape, dtype=np.float32), c)
    return ((1 - roughness) * high / max(hi_norm, 1e-6) * band + roughness * low / lo_norm * diffuse).astype(
        np.float32
    )


@lru_cache
def settings():
    return coefficients("grain")


def grain(rgb, p, seed):
    amount = p.get("GrainAmount", 0) / 100
    if not amount:
        return rgb
    size = p.get("GrainSize", 42)
    roughness = p.get("GrainFrequency", 70) / 100
    d = np.hypot(*rgb.shape[:2])
    cfg = settings()
    sigma = softness(d, size, cfg["softness"])
    field = noise(rgb.shape[:2], geometry(d, size), roughness, seed, cfg)

    def change(x):
        z = encode(x)
        if sigma > 0.15:
            z = separable(z, taps(sigma, int(np.ceil(4 * sigma))))
        fade = unit(20 * np.minimum(z, 1 - z))
        return decode(unit(z + amount * field[..., None] * fade))

    return transform(rgb, change)
