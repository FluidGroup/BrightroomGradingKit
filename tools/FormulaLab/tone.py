"""Developed-image models. Each operator receives extended linear Display P3."""

from functools import lru_cache

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.ndimage import uniform_filter

from common import (
    chord,
    decode,
    encode,
    ends,
    ratio,
    romm,
    smooth,
    transform,
    unit,
)
from exposure import gain
from scene import Scene


@lru_cache(maxsize=1)
def scene():
    return Scene()


def primary_matrix(p):
    """Rotate each primary into its neighbours, then adjust its purity."""
    h = np.eye(3)
    s = np.eye(3)
    for i, name in enumerate(("Red", "Green", "Blue")):
        for sign in (1, -1):
            j = (i + sign) % 3
            a = sign * 0.0033 * p.get(name + "Hue", 0)
            b = 0.004 * p.get(name + "Saturation", 0)
            h[j, i] += a
            h[j, j] -= a
            s[j, i] -= b
            s[j, j] += b
    return s @ h


def calibration(rgb, p):
    mat = primary_matrix(p)
    if np.array_equal(mat, np.eye(3)):
        return rgb
    curve = scene()
    # Shadow Tint is deliberately inert for developed RGB.
    return transform(rgb, lambda x: chord(unit(chord(x, curve) @ mat.T.astype(x.dtype)), curve.display))


def pivot(rgb):
    x = unit(romm(rgb))
    if x.ndim == 3 and max(x.shape[:2]) > 512:
        # The registered large inputs have integer power-of-two reduction ratios.
        factor = int(np.ceil(max(x.shape[:2]) / 512))
        x = uniform_filter(x, size=(factor, factor, 1), mode="nearest")[
            min(x.shape[0] - 1, factor // 2) :: factor, min(x.shape[1] - 1, factor // 2) :: factor
        ]

    def value(t):
        return 1.25 * t + (scene()(t) - 1.25 * t) * smooth(0.0006, 0.0016, t)

    lo, hi = ends(x)
    gray = x @ np.array([0.30, 0.59, 0.11], x.dtype)
    w = unit(ratio(gray - lo, hi - lo))
    meter = (1 - w) * value(lo) + w * value(hi)
    z = -np.log2(meter + 1 / 4096)
    # Clipped blacks contribute to the mean, but are poor range anchors.
    # One stray pixel should not change the slope of a large photograph.
    bright = np.quantile(z, 0.00008, method="lower")
    visible = z[z <= 11.0]
    dark = np.quantile(visible, 0.99991, method="higher") if visible.size else 11.0
    span = dark - bright
    mean = np.mean(z)
    wide = smooth(0.125, 0.5, span)
    offset = 0.37557 * mean
    normalized = 4 * (mean - bright) / max(0.125, span)
    return float(np.clip(0.4741 + offset + wide * (normalized - offset), 0.45, 5.0))


def contrast(rgb, amount, exponent=None):
    if not amount:
        return rgb
    if exponent is None:
        exponent = pivot(rgb)
    strength = 0.0076 * amount if amount > 0 else 2 ** (amount / 100) - 1

    def move(x):
        t = decode(x) ** (1 / exponent)
        edge = np.minimum(t, 1 - t)
        if amount > 0:
            z = t + strength * edge * (2 * t - 1)
        else:
            z = edge / (1 + strength * (1 - 2 * edge))
            z = np.where(t > 0.5, 1 - z, z)
        return encode(unit(z) ** exponent)

    return transform(rgb, lambda x: decode(chord(encode(x), move)))


def region(t, split, left, right):
    def shift(x, k):
        return x * (1 - k) / (x * (1 - k) + (1 - x) * k)

    t = shift(t, split)
    for a, b in zip(left, right):
        t += t * (1 - t) * (a + (b - a) * t)
    return shift(unit(t), 1 - split)


def slopes(amount):
    x = amount / 100
    if x >= 0:
        return np.array([x * (1.5 + 0.5 * x), 0.0])
    if x >= -0.5:
        return np.array([x * (2.7 + 1.62 * x), 0.0])
    u = -x - 0.5
    return np.array([-0.945 - u * (0.12 - 0.02 * u), -u * (3 - 2 * u)])


def parametric(rgb, p):
    a, b, c, d = [p.get("Parametric" + k, 0) for k in ("Shadows", "Darks", "Lights", "Highlights")]
    if not (a or b or c or d):
        return rgb
    left, mid, right = (
        float(decode(p.get("Parametric" + k + "Split", v) / 100))
        for k, v in [("Shadow", 25), ("Midtone", 50), ("Highlight", 75)]
    )
    if not 0 < left < mid < right < 1:
        raise ValueError("Parametric curve splits must increase inside (0,100)")

    def fn(x):
        x = decode(x)
        y = np.where(
            x < mid,
            mid * region(unit(x / mid), left / mid, slopes(a), (0.0, 0.0)),
            mid
            + (1 - mid)
            * region(unit((x - mid) / (1 - mid)), (right - mid) / (1 - mid), (0.0, 0.0), -slopes(-d)),
        )
        return encode(region(y, mid, slopes(b), -slopes(-c)))

    return transform(rgb, lambda x: decode(chord(encode(x), fn)))


def point_curve(rgb, p):
    def spline(pairs):
        xy = np.array([[float(z) for z in item.split(",")] for item in pairs])
        if (
            xy.ndim != 2
            or xy.shape[1] != 2
            or len(xy) < 2
            or not np.all(np.isfinite(xy))
            or xy.min() < 0
            or xy.max() > 255
            or not np.all(np.diff(xy[:, 0]) > 0)
        ):
            raise ValueError("Invalid curve. Expected increasing x coordinates, all values in [0,255]")
        x, y = xy.T / 255.0
        curve = CubicSpline(x, y, bc_type="natural")
        return lambda t: unit(curve(np.clip(t, x[0], x[-1])))

    def apply(x):
        z = encode(x)
        if "ToneCurvePV2012" in p:
            master = spline(p["ToneCurvePV2012"])
            mapped = chord(z, master)
            refine = p.get("CurveRefineSaturation", 100) / 100
            if refine < 1.0:
                weights = np.array([0.30, 0.59, 0.11], z.dtype)
                center = master(z) @ weights
                residual = z - (z @ weights)[..., None]
                lo, hi = ends(residual)
                scale = np.minimum(
                    1.0, np.minimum(center / np.maximum(-lo, 1e-10), (1 - center) / np.maximum(hi, 1e-10))
                )
                plain = center[..., None] + residual * scale[..., None]
                mapped = plain + refine * (mapped - plain)
            z = mapped
        for i, name in enumerate(("Red", "Green", "Blue")):
            k = "ToneCurvePV2012" + name
            if k in p:
                z[..., i] = spline(p[k])(z[..., i])
        return decode(z)

    return transform(rgb, apply)


def exposure_scene(x, ev):
    curve = scene()

    def enter(v):
        # At high gains the toe is visible. Approach its measured input
        # slope gradually to maintain continuity as the control passes 0.
        low = 1.215 * v
        y = curve(v)
        u = low + smooth(0.00185, 0.0037, v) * (y - low)
        u += 0.000042 * smooth(0.0018, 0.0025, v) * (1 - smooth(0.0025, 0.0037, v))
        return y + min(1.0, max(0.0, ev)) * (u - y)

    return chord(x, enter)


def exposure_lift(linear, ev):
    # Use straight gain while at least one stop remains above the peak.
    peak = float(linear.max())
    return min(max(ev, 0.0), max(0.0, -1 - np.log2(max(1e-12, peak))))


def exposure(rgb, ev):
    if not ev:
        return rgb
    curve = scene()

    def adjust(x):
        linear = exposure_scene(x, ev)
        lift = exposure_lift(linear, ev)

        # Gain acts on the actual extrema between the two inset secants.
        def transfer(v):
            return gain(v * float(2**lift), ev - lift)

        return chord(chord(linear, transfer, inset=False), curve.display)

    return transform(rgb, adjust)
