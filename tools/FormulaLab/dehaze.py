"""An airlight and transmission model for the developed SDR probes."""

from functools import lru_cache

import numpy as np
from scipy.ndimage import minimum_filter, uniform_filter

from common import chord, coefficients, ends, transform, unit
from spatial import guide, luminance, scaled
from tone import scene


def airlight(x):
    # Select the brightest 0.1% of five-by-five dark-channel minima,
    # then take the lower quartile of each original channel in that set.
    # In a tie prefer scan order. Never form a per-frame 3-D lookup table.
    q = guide(x, 1024)
    level = minimum_filter(ends(q)[0], size=5, mode="nearest").ravel()
    n = max(1, int(np.ceil(level.size * 0.001)))
    threshold = np.partition(level, -n)[-n]
    above = np.flatnonzero(level > threshold)
    # If the entire field ties at the floor while a few supported maxima
    # survive, keep those maxima. Otherwise checkerboards can select a
    # shadow pixel for the airlight.
    if len(above) and threshold == level.min():
        n = len(above)
    equal = np.flatnonzero(level == threshold)[: n - len(above)]
    samples = q.reshape(-1, 3)[np.r_[above, equal]]
    i = max(0, n // 4 - 1)
    return np.clip(np.partition(samples, i, axis=0)[i], 0.001, 1.0)


def guides(z, radius, width):
    m = minimum_filter(z, size=2 * width + 1, mode="reflect")

    def mean(f):
        return uniform_filter(f, size=2 * radius + 1, mode="reflect")

    u = mean(z)
    var = np.maximum(mean(z * z) - u * u, 0.0)
    v = mean(m)
    slope = (mean(z * m) - u * v) / (var + 0.0016)
    return (mean(slope) * z + mean(v - u * slope), mean(v), mean(u), np.sqrt(mean(var)))


def maps(x, air):
    normalized = unit(x / air)
    z, light = ends(normalized)
    y = luminance(normalized)
    q = guide(z)
    size = max(q.shape)
    shape = z.shape
    result = [z, light - z, y - z, np.full_like(z, y.mean())]
    for r, m in ((0.019, 0.005), (0.068, 0.017), (0.104, 0.052)):
        for v in guides(q, max(1, round(size * r)), max(1, round(size * m))):
            result.append(scaled(v, shape))
    # At a saturated boundary the minimum of the smoothed channels can be
    # very different from the smoothed channel minimum.
    rgb = guide(normalized)
    for radius in (0.006, 0.026, 0.07):
        k = 2 * max(1, round(size * radius)) + 1
        m = uniform_filter(rgb, (k, k, 1))
        a, b = ends(m)
        result.extend(scaled(v, shape) for v in (a, b, luminance(m)))
    return result


def basis(inputs):
    z, c, y, g, *guidance = inputs
    t = z / (1.02 - z + 0.1)
    terms = [np.ones_like(z), g, g * z, z, z * z, t, y, c, c * z, y * z, c * c]
    for a, b, u, d in zip(*[iter(guidance[:12])] * 4):
        l = z - a
        m = z - u
        h = u - b
        attenuation = l / (0.08 + d)
        terms.extend(
            [
                l,
                m,
                h,
                d,
                l * z,
                m * z,
                h * z,
                d * z,
                l * c,
                h * c,
                m * c,
                d * c,
                l * d,
                l * l,
                l * m,
                d * d,
                m * abs(m),
                m * m,
                attenuation,
                attenuation * z,
            ]
        )
    for a, b, u in zip(*[iter(guidance[12:])] * 3):
        f, h, j = a - z, b - a, u - a
        terms.extend([f * c, h * c, j * c, f * y, h * y, j * y, h - j, h * z])
    return np.stack(terms, -1)


@lru_cache
def parameters():
    return {k: np.array(v, np.float32) for k, v in coefficients("dehaze").items()}


def transmission(inputs, positive):
    z = inputs[0]
    field = np.empty_like(z)
    weights = parameters()["remove" if positive else "add"]
    step = max(1, 16384 // z.shape[1])
    for i in range(0, len(z), step):
        field[i : i + step] = basis([a[i : i + step] for a in inputs]) @ weights
    if not positive:
        # A dense veil obscures its colour. The removal measurement still
        # constrains transmission where the additive fit has no signal.
        removed = transmission(inputs, True)
        field = np.clip(field, 0.89 * removed, removed + 0.046)
    return np.clip(field, 0, 0.81)


def dehaze(rgb, amount):
    if not amount:
        return rgb

    def apply(x):
        t = chord(x, scene())
        air = airlight(t)
        a = transmission(maps(t, air), amount > 0)
        s = abs(amount) / 100.0
        if amount > 0:
            out = t + s * (a / (1 - a))[..., None] * (t - air)
        else:
            hazy = t + (1 - (1 - a) ** 5)[..., None] * (air - t)
            out = hazy if s == 1 else (t + 2**-20) ** (1 - s) * (hazy + 2**-20) ** s - 2**-20
        return chord(unit(out), scene().display)

    return transform(rgb, apply)
