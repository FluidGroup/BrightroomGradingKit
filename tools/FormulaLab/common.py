"""All public formula inputs are unassociated, extended-linear Display P3."""

import json
from pathlib import Path

import numpy as np

P3_TO_ROMM = np.array(
    [
        [0.63169122, 0.21392818, 0.15438059],
        [0.08320432, 0.88585751, 0.03093817],
        [-0.00127273, 0.05075510, 0.95051763],
    ]
)
ROMM_TO_P3 = np.linalg.inv(P3_TO_ROMM)
Y = np.array([0.2880402, 0.7118741, 0.0000857])
COEFFICIENTS = Path(__file__).with_name("coefficients")


def coefficients(name):
    return json.loads((COEFFICIENTS / (name + ".json")).read_text())


def save(name, data):
    (COEFFICIENTS / (name + ".json")).write_text(
        json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )


def romm(x):
    return x @ P3_TO_ROMM.T.astype(x.dtype)


def p3(x):
    return x @ ROMM_TO_P3.T.astype(x.dtype)


def unit(x):
    return np.clip(x, 0.0, 1.0)


def encode(x):
    """sRGB transfer function over a bounded scalar or array, independent of primaries."""
    x = np.asarray(x)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.maximum(x, 0) ** (1 / 2.4) - 0.055)


def decode(x):
    x = np.asarray(x)
    return np.where(x <= 0.04045, x / 12.92, np.maximum((x + 0.055) / 1.055, 0) ** 2.4)


def ratio(x, y):
    return np.divide(x, y, out=np.zeros_like(x + y), where=y != 0)


def smooth(lo, hi, x):
    z = unit((x - lo) / (hi - lo))
    return z * z * (3 - 2 * z)


def ends(x):
    lo = np.minimum(np.minimum(x[..., 0], x[..., 1]), x[..., 2])
    hi = np.maximum(np.maximum(x[..., 0], x[..., 1]), x[..., 2])
    return lo, hi


def chord(x, fn, inset=True, clip=True):
    """Map two channel values, extend the secant, retain the middle fraction."""
    lo, hi = ends(x)
    span = hi - lo
    t = (x - lo[..., None]) / np.where(span > 0, span, 1)[..., None]
    if inset:
        m = np.clip(t[..., 2], np.minimum(t[..., 0], t[..., 1]), np.maximum(t[..., 0], t[..., 1]))
        w = 0.5 * m * (1 - m)
        a, b = w * (1 - m), w * m
        low, high = fn(lo + span * a), fn(hi - span * b)
        slope = (high - low) / (1 - w)
        low, high = low - slope * a, high + slope * b
    else:
        low, high = fn(lo), fn(hi)
    if clip:
        low, high = unit(low), unit(high)
    return low[..., None] + t * (high - low)[..., None]


def transform(rgb, fn):
    """Preserve the out-of-range residual rather than clamping the original."""
    x = unit(romm(rgb))
    return rgb + p3(fn(x) - x)


def substep(before, after, strength):
    """Close a clipping gap below one slider unit (one hundredth for EV).

    The inset secant can extend past gamut. A bounded trip through the
    fitted scene coordinate can lose this residual even as strength tends
    to zero. Fade only below the first authored increment.
    """
    if strength >= 1:
        return after
    if strength == 0:
        return before
    return before + float(strength) * (after - before)
