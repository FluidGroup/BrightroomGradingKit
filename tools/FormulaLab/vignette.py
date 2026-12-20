"""Post-crop radial falloff in normalized, pixel-centered output coordinates."""

import numpy as np

from common import chord, decode, transform, unit
from tone import scene


def radius(shape, roundness):
    h, w = shape
    y, x = np.ogrid[:h, :w]
    u = abs((x + 0.5) * (2 / w) - 1)
    v = abs((y + 0.5) * (2 / h) - 1)
    if roundness >= 0:
        ratio = (w / h) ** (2 * roundness)
        return (ratio * u * u + v * v) / (1 + ratio)
    corner = max(w, h) * 0.5 * (1 + 0.9 * roundness)
    a = unit(1 - np.minimum(x, w - x) / min(w * 0.5, corner))
    b = unit(1 - np.minimum(y, h - y) / min(h * 0.5, corner))
    return (a * a + b * b) * 0.5


def mask(t, p):
    midpoint = p.get("PostCropVignetteMidpoint", 50) / 100 - 0.5
    feather = p.get("PostCropVignetteFeather", 50) / 100
    pivot = (np.sqrt(0.5) + 0.45478 * midpoint + 0.12994 * midpoint**2) ** 2
    u = t * (1 - pivot) / ((1 - t) * pivot + t * (1 - pivot))
    exponent = ((8 + 4 * feather) / (1 + 11 * feather)) ** 2
    half = 0.5 * (2 * np.minimum(u, 1 - u)) ** exponent
    return np.where(u > 0.5, 1 - half, half)


def vignette(rgb, p):
    a = p.get("PostCropVignetteAmount", 0) / 100
    if not a:
        return rgb
    style = p.get("PostCropVignetteStyle", 1)
    r = radius(rgb.shape[:2], p.get("PostCropVignetteRoundness", 0) / 100).astype(rgb.dtype)
    w = mask(r, p)

    def apply(x):
        t = x if style == 3 else chord(x, scene())
        if a > 0:
            opacity = float(decode(a)) * decode(w)
            result = t + (1 - t) * opacity[..., None]
        else:
            opacity = float(1 - decode(1 + a)) * (1 - decode(1 - w))
            gain = 1 - opacity
            if style != 3:
                power = 1 + 4 * p.get("PostCropVignetteMidpoint", 50) / 100
                lens = 1 / (1 + (2 ** (-5 * a) - 1) * r**power)
                weight = float(decode(p.get("PostCropVignetteFeather", 50) / 100))
                gain += weight * (lens - gain)
                keep = p.get("PostCropVignetteHighlightContrast", 0) / 100
                recover = unit((t.max(-1) - 0.18) / 0.82) * keep
                gain += recover * (1 - gain)
            result = t * gain[..., None]
        return result if style == 3 else chord(result, scene().display)

    return transform(rgb, apply)
