"""Clarity on developed input. Softening and enhancement use different domains."""

from functools import lru_cache

import numpy as np

from common import chord, coefficients, smooth, transform
from spatial import adjust, blur, guide, luminance, moments, scaled
from tone import scene


def soft_maps(t):
    y = (t[..., 0] + 2 * t[..., 1] + t[..., 2]) * 0.25
    # Three power means of the local luminance separate flat regions from edges.
    z = np.sqrt(y)
    scale = 0.0144 * max(y.shape)
    return [z, blur(z, scale), np.sqrt(blur(y, scale)), blur(y * y, scale) ** 0.25]


def soft_basis(maps):
    z, m, u, v = maps
    a, b, c = m - z, u - m, v - u
    r = 2 * z - 1
    gate = smooth(0.035, 0.395, z)
    terms = [d * gate * r**j for d in (a, b, c) for j in range(6)]
    terms.extend(d * gate * r**j for d in (a * abs(a), a * a, b * b, a * b, a * (v - m)) for j in range(3))
    return np.stack(terms, -1)


def hard_maps(t):
    from light import anchors

    z = np.log2(luminance(t) + 1 / 4096)
    q = guide(z, 384)
    size = max(q.shape)
    lo, mid, hi, flat, concentration = anchors(q)
    # Resolve narrow edges before shrinking a very large input.
    p = guide(z, 1024)
    maps = [z]
    for v, s in [(p, 1.35), (q, 0.009 * size), (q, 0.022 * size), (q, 0.059 * size), (q, 0.165 * size)]:
        mean, dev = moments(v, s)
        maps.extend([scaled(mean, z.shape), scaled(dev, z.shape)])
    stats = (
        mid,
        mid - lo,
        hi - mid,
        flat,
        np.std(q),
        np.mean(abs(q - mid)),
        np.mean(abs(blur(q, 0.012 * size) - q)),
        concentration,
    )
    return [*maps, *[np.broadcast_to(np.float32(k), z.shape) for k in stats]]


def hard_basis(maps):
    z, a, u, b, v, c, w, d, x, e, y, mid, low, high, flat, dev, _power, energy, mass = maps
    r = np.clip((z + 3.5) / 3, -2.0, 1.2)
    key = z - mid
    frac = np.clip(key / np.where(key > 0, high, low), -1, 1)
    edge = frac * abs(frac)
    terms = [np.ones_like(z), r, r**2, r**3, r**4, r**5, key, frac, edge, edge * frac, abs(edge), frac**5]
    for mean, sd in [(a, u), (b, v), (c, w), (d, x), (e, y)]:
        t = z - mean
        atten = t / (1 + sd * sd)
        terms.extend(
            [
                t,
                t * r,
                t * r * r,
                abs(t),
                abs(t) * r,
                t * abs(t),
                t * t,
                sd,
                sd * r,
                sd * r * r,
                sd * sd,
                sd * t,
                sd * abs(t),
                atten,
                atten * r,
                atten * abs(t),
                atten * t,
                t * frac,
                t * edge,
                abs(t) * frac,
                sd * frac,
                sd * abs(frac),
            ]
        )
    local = (z - a) / (1 + u * u) + (a - b) / (1 + v * v) + (b - c) / (1 + w * w)
    larger = (c - d) / (1 + x * x) + (d - e) / (1 + y * y)
    for scale in (dev - 1.5, energy, flat, (mid + 3) / 2, (high - 3) / 2, (low - 4) / 3, mass):
        terms.extend([scale, scale * local, scale * larger, scale * key, scale * edge, scale * abs(frac)])
    for t in (key, frac, frac**3):
        terms.extend([t * mass * mass, t * flat * dev, t * flat * flat, t * flat * energy])
    return np.stack(terms, -1)


@lru_cache
def params():
    return {k: np.array(v, np.float32) for k, v in coefficients("clarity").items()}


def clarity(rgb, amount):
    if not amount:
        return rgb

    def apply(x):
        t = chord(x, scene())
        soft = amount < 0
        maps = soft_maps(t) if soft else hard_maps(t)
        basis = soft_basis if soft else hard_basis
        weight = params()["soft" if soft else "hard"]
        field = np.empty(t.shape[:2], t.dtype)
        step = max(1, 16384 // t.shape[1])
        for i in range(0, len(t), step):
            field[i : i + step] = basis([a[i : i + step] for a in maps]) @ weight
        s = abs(amount) / 100.0
        if soft:
            opacity = s * (1.39259 - s * (0.43703 - 0.04444 * s))
            gain = 1 + opacity * np.clip(field / np.maximum(maps[0], 0.01), -0.8, 1.5)
            return adjust(t, 2 * np.log2(gain))
        return adjust(t, s * np.clip(field, -6.0, 4.0))

    return transform(rgb, apply)
