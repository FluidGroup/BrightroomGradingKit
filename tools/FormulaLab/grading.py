"""Rational and polynomial colour wheels, evaluated independently per ROMM channel."""

from common import Y, decode, encode, transform, unit
from mixer import hue_rgb


def tint(p, zone):
    split = zone in ("Highlight", "Shadow")
    prefix = ("SplitToning" if split else "ColorGrade") + zone
    amount = p.get(prefix + ("Saturation" if split else "Sat"), 0) / 100
    rgb = hue_rgb((p.get(prefix + "Hue", 0) / 60) % 6)
    if not split:
        return 0.28 * amount * (2 * rgb - 1)
    shadow = zone == "Shadow"
    low, high = (-0.95, 1.5) if shadow else (-0.8, 1.5)
    strength = 0.9 + 0.2 * max(0.0, p.get("ColorGradeBlending", 50) / 100 - 0.5)
    v = amount * strength * (high - low) * (rgb - rgb @ Y) * (1 if shadow else -1)
    # Shift all channels together to keep the hue and chroma.
    return v + max(0.0, low - v.min()) + min(0.0, high - v.max())


def warp(x, pivot):
    return (1 - pivot) * x / ((1 - pivot) * x + pivot * (1 - x))


def shift(x, a):
    return 2 * a * x * (1 - x) / (1 + a * (2 * x - 1))


def shape(x):
    z = unit(x / 0.48)
    return (1 - z) ** 2 * (1 + 0.5 * z)


def wheels(x, p):
    # Balance sets the input that maps to 1/2. Freeze masks before the luminance pass.
    pivot = float(decode(0.5 - 0.004 * p.get("SplitToningBalance", 0)))
    b = p.get("ColorGradeBlending", 50) / 100
    wide = 3 * b / (7 - 4 * b)
    z = warp(x, pivot)
    w = 4 * z * (1 - z)
    middle = w * (wide + (1 - wide) * w)
    narrow = (1 - wide) * (1 - w * w)
    shadows = wide + narrow * (z < 0.5)
    lights = wide + narrow * (z > 0.5)

    def delta(q, s, h):
        return s * shadows * q * (1 - q) ** 2 - h * lights * (1 - q) * q**2

    s, m, h, g = (
        p.get("ColorGrade" + zone + "Lum", 0) / 100 for zone in ("Shadow", "Midtone", "Highlight", "Global")
    )
    balance = p.get("SplitToningBalance", 0) / 100
    # When the two ends lift black or lower white, balance attenuates
    # the receding end. Pure hue masks are unaffected.
    if s > 0:
        s *= 1 - 0.85 * max(0, balance)
    if h < 0:
        h *= 1 + 0.85 * min(0, balance)
    if s or h:
        z = unit(z + delta(z, min(s, 0.7 * s), min(-h, -0.7 * h)))
        if s > 0 or h < 0:
            e = encode(warp(z, 1 - pivot))
            e += 0.112 * (max(s, 0) * shape(e) + min(h, 0) * shape(1 - e))
            z = warp(decode(e), pivot)

    def color(zone):
        return tint(p, zone).astype(x.dtype)

    z = unit(z + delta(z, color("Shadow"), color("Highlight")))
    z += middle * shift(z, color("Midtone"))
    z += middle * shift(z, 0.24 * m)
    result = warp(z, 1 - pivot)
    result += shift(result, 0.24 * g)
    return unit(result + shift(result, color("Global")))


def grading(rgb, p):
    return transform(rgb, lambda x: wheels(x, p))
