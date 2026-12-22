"""An incremental developed-RGB white balance hypothesis, with a shared exposure knee."""

from functools import lru_cache

import numpy as np

from common import ROMM_TO_P3, chord, coefficients, smooth, transform, unit
from exposure import gain
from tone import primary_matrix, scene

# Bradford cone axes in D50 ROMM, normalised so white is (1,1,1).
XYZ = np.array(
    [[0.515102, 0.291965, 0.157153], [0.241182, 0.692236, 0.066582], [-0.001049, 0.041882, 0.784377]]
)
BRADFORD = np.array([[0.8951, 0.2664, -0.1614], [-0.7502, 1.7135, 0.0367], [0.0389, -0.0685, 1.0296]])
B = BRADFORD @ XYZ @ ROMM_TO_P3
B /= B.sum(axis=1, keepdims=True)
INVERSE = np.linalg.inv(B)


RGB_TO_XYZ = XYZ @ ROMM_TO_P3
XYZ_TO_RGB = np.linalg.inv(RGB_TO_XYZ)


def uv(white):
    x, y, z = RGB_TO_XYZ @ white
    return np.array([4 * x, 6 * y]) / (x + 15 * y + 3 * z)


@lru_cache(maxsize=1)
def locus():
    return np.asarray(coefficients("balance"))


def adaptation(t, v):
    # A curved temperature locus and a tint displacement in CIE 1960 u,v.
    u0, v0, angle = np.polynomial.polynomial.polyval(t, locus())
    q = 0.025 * v * (1 + abs(v))
    delta = q - 1.28 * q * q
    u = u0 - delta * np.sin(angle)
    v = v0 + delta * np.cos(angle)
    xyz = np.array([1.5 * u / v, 1.0, max(0.0, (4 - u - 10 * v) / (2 * v))])
    white = XYZ_TO_RGB @ xyz
    white = np.maximum(0.001, white / white.max())
    # At the blue end the Bradford gain and the signal are limited independently.
    cones = np.maximum(0.1, B @ XYZ_TO_RGB @ xyz)
    matrix = INVERSE @ (B * ((INVERSE @ cones).max() / cones)[:, None])
    matrix *= np.minimum(1.0, 16 * white)
    strength = max(1 / 16, white.min())
    return matrix, -np.log2(strength), unit(strength / white)


def adapt(t, v):
    matrix, ev, _ = adaptation(t, v)
    return matrix, ev


def recover(x, gains):
    # Reconstruct the weaker channels in descending gain order. Only an
    # unclipped brighter neighbour contributes. Use the recovered middle
    # channel when finishing the least amplified one.
    i, j, k = np.argsort(gains)
    z = x * gains.astype(x.dtype)

    # As gains tie, continuously remove the contribution from a peer
    # with the same gain. Otherwise sorting alone jumps at neutral.
    def weight(c, other):
        return float(smooth(0.0, 0.003, gains[other] - gains[c]))

    def lift(c, upper, strength):
        shoulder = unit((x[..., c] - 0.25) / 0.75) ** 2
        z[..., c] += strength * shoulder * np.maximum(0.0, upper - z[..., c])

    lift(j, z[..., k], weight(j, k))
    a, b = weight(i, k), weight(i, j)
    if a + b > 0:
        lift(i, z[..., k] + (b / (a + b)) * (z[..., j] - z[..., k]), a)
    return z


def adapt_scene(x, p):
    t, v = p.get("IncrementalTemperature", 0) / 100, p.get("IncrementalTint", 0) / 100
    if t == 0 and v == 0:
        return unit(x @ primary_matrix(p).T.astype(x.dtype))
    m, ev, gains = adaptation(t, v)
    matrix = primary_matrix(p) @ m * 2**-ev / gains
    z = unit(recover(x, gains) @ matrix.T.astype(x.dtype))
    return chord(z, lambda y: gain(y, ev), inset=False)


def balance(rgb, p):
    if not (p.get("IncrementalTemperature", 0) or p.get("IncrementalTint", 0)):
        from tone import calibration

        return calibration(rgb, p)
    return transform(rgb, lambda x: chord(adapt_scene(chord(x, scene()), p), scene().display))
