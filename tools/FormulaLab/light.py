"""An edge-dependent EV field and two global ramps for developed RGB."""

from functools import lru_cache

import numpy as np

from common import chord, coefficients, smooth, transform
from spatial import adjust, blur, guide, luminance, moments, scaled
from tone import scene


def anchors(z):
    # Retain a range when outliers are present, but ignore a clipped black border.
    valid = z[z > -11.25]
    if valid.size < 4:
        return -12.0, -11.0, -10.0, 0.0, 0.0
    floor = np.mean(z <= -11.25)
    lower = np.quantile(valid, 0.0005 if floor > 0.0001 else 0.001)
    high = np.quantile(z, 0.99987)
    if np.mean(z > -0.01) > 0.0005:
        high = 0.0
    key = np.log2(np.mean(np.exp2(0.36 * z))) / 0.36
    key += 0.045 * (np.std(z) - 1.8)
    # A mostly uniform scene behaves differently from a smooth ramp with the
    # same extrema. Estimate this continuously using two-bin concentration.
    hist = np.histogram(z, bins=120, range=(-12.01, 0.01))[0]
    concentration = np.partition(hist, -2)[-2:].sum() / z.size
    flat = smooth(0.56, 0.93, concentration)
    dark = np.clip(np.quantile(z, 0.08), -9.0, -3.0)
    contrast = np.mean(abs(z - blur(z, 0.012 * max(z.shape))))
    key -= 0.42 * (1 - smooth(0.018, 0.11, contrast))
    key += flat * (dark - key)
    lower += flat * (max(-11.15, float(np.min(z))) - lower)
    high += flat * (float(np.max(z)) - high)
    return min(lower, key - 0.25), key, max(high, key + 0.25), flat, concentration


def overlap_basis(q, lo, mid, hi, flat, energy):
    active = q[q > -11.25]
    if active.size < 4:
        active = q
    low, rare, lim, quart, med, high, peak = np.quantile(active, [0, 0.0001, 0.002, 0.25, 0.5, 0.999, 1])
    dev = np.std(active)
    span = max(0.01, hi - lo)
    feet = max(0.0, med - low - 3.0)
    gap = max(0.0, peak - mid - 3 * dev)
    # A short tonal range has a small overlap. A long, sparsely occupied toe widens it.
    local = np.mean(abs(q - blur(q, 0.023 * max(q.shape))))
    lowpass = np.min(blur(q, 0.008 * max(q.shape)))
    normal = [
        span * 0.01,
        feet * 0.10,
        feet**2 * 0.02,
        gap,
        (quart - lim) * 0.2,
        np.mean(q < -8),
        (np.mean(q < mid) - 0.5) * feet,
        (np.mean(q < mid) - 0.5) * span * 0.1,
        local,
        (low - lowpass) * 0.3,
        (hi - med) * 0.25,
        np.mean(q < lo + 0.75) * 3,
    ]
    strong = [
        1.0,
        max(0.0, mid - rare - 3 * dev) / 6,
        (high - lim) / 8,
        max(0.0, peak - mid - dev) / 5,
        hi,
        np.std(q) / 2,
        np.mean(q < mid - 1),
        np.mean(q > mid + 1),
        np.mean(q > mid + 2),
    ]
    left = mid - lo
    right = hi - mid
    normal += [
        left / 5,
        right / 5,
        (left - 3) ** 2 / 8,
        (right - 3) ** 2 / 8,
        (left - 3) * (right - 3) / 8,
        (left - 3) * (dev - 1.5) * 0.5,
        (right - 3) * (dev - 1.5) * 0.5,
        left / (1 + right),
        np.abs(q - mid).mean(),
        energy,
    ]
    strong += [float(q.min()), span * 0.5, energy, span * (1.0 - energy / (dev + 0.001)), np.mean(q < mid)]
    return np.r_[(1 - flat) * np.array(normal), flat * np.array(strong)]


def field(t):
    z = np.log2(luminance(t) + 1 / 4096)
    q = guide(z, 384)
    size = max(q.shape)
    lo, mid, hi, flat, _mass = anchors(q)
    a, b = mid - lo, hi - mid
    dev = np.std(q)
    variation = np.mean(abs(q - mid))
    small, sigma = moments(q, 0.010 * size)
    medium, tau = moments(q, 0.039 * size)
    broad, rho = moments(q, 0.108 * size)
    detail = np.mean(abs(q - medium))
    # The overlap amplitude of the two inactive tails is nearly constant per scene.
    energy = np.std(blur(guide(z, 768), 1.75))
    tail = overlap_basis(q, lo, mid, hi, flat, energy)
    texture = np.mean(abs(q - small))
    sharp = min(1.0, energy / (dev + 0.001))
    light = np.mean(q > mid)
    values = np.array([mid, a, b, flat, dev, variation, detail, np.mean(tau), texture, sharp, light])
    planes = (small, sigma, medium, tau, broad, rho)
    return values, tail, [z] + [scaled(y, z.shape) for y in planes]


def shape(summary, planes):
    mid, a, b = summary[:3]
    z = planes[0]
    r = np.clip((z - mid) / np.where(z < mid, a, b), -1.0, 1.0)
    return r


def terms(summary, planes):
    mid, a, b, flat, dev, variation, detail, contrast, _texture, sharp, light = summary
    z, small, sigma, medium, tau, broad, rho = planes
    u = z - mid
    v = small - mid
    w = medium - mid
    r = broad - mid
    # Remove small texture while keeping broad transitions at strong edges.
    fine = (u - v) / (1 + sigma * sigma)
    local = (v - w) / (1 + tau * tau)
    diffuse = (w - r) / (1 + rho * rho)
    guided = u - fine - local - 0.5 * diffuse
    point = np.ones_like(z)
    absolute = np.abs(guided)
    inputs = [
        point,
        u,
        v,
        w,
        r,
        u * abs(u) / 4,
        guided * absolute / 4,
        w * abs(w) / 4,
        fine,
        local,
        diffuse,
        sigma,
        tau,
        rho,
        np.abs(u),
        absolute,
        np.abs(v),
        np.abs(r),
        np.abs(fine),
        np.abs(local),
        np.abs(diffuse),
        (u - v) * absolute,
        (v - w) * absolute,
        (w - r) * absolute,
        (u - v) * sigma,
        (v - w) * tau,
        (w - r) * rho,
        fine * absolute,
        local * absolute,
        diffuse * absolute,
        guided / (1 + tau),
        guided / (1 + rho),
        guided / (1 + sigma),
        guided * sigma,
        guided * tau,
        guided * rho,
        r * r / 4,
        guided**2 / 4,
    ]
    position = np.clip(guided / np.where(guided < 0, a, b), -1.0, 1.0)
    edge = position**3
    envelope = np.minimum(guided**2 * 0.25, 1.0)
    inputs.extend(
        [
            position,
            position * abs(position),
            edge,
            abs(edge),
            edge * guided,
            edge * rho,
            edge * tau,
            edge * (dev - 1.5),
            edge * flat,
            envelope,
            envelope * guided,
            envelope * r,
            envelope * tau,
        ]
    )
    for param in ((mid + 3) / 2, dev - 1.5, variation - 1.0, detail, contrast, (a + b) / 8 - 1):
        inputs.extend([point * param, guided * param, absolute * param, r * param])
    inputs = [(1.0 - flat) * y for y in inputs]
    for param in (
        1.0,
        (mid + 4) / 3,
        (a + b - 4) / 6,
        dev - 1.5,
        contrast,
        (sharp - 1) * 3,
        light - 0.5,
        (b - 3) / 4,
    ):
        inputs.extend([point * flat * param, guided * flat * param, r * flat * param])
    inputs.extend(
        [
            y * flat
            for y in (
                u,
                v,
                w,
                sigma,
                tau,
                rho,
                fine,
                local,
                diffuse,
                u * abs(u) / 4,
                guided * absolute / 4,
                absolute,
                np.abs(u),
                guided / (1 + sigma),
            )
        ]
    )
    return np.stack(inputs, axis=-1)


def protect(v):
    x = np.clip(v, 0.0, 1.0)
    return 1.0 - 0.5 * x**4 - 0.075 * x * (1 - x)


def combine(h, s, d, k, r):
    high, low = h, s
    if h * s >= 0:
        overlap = min(abs(h), abs(s)) * np.sign(h)
        high += overlap
        low += overlap
    elif abs(h) > abs(s):
        high, low = h + s, (h + s) * abs(s / h)
    else:
        low, high = h + s, (h + s) * abs(h / s)
    bright = h * np.maximum(d, 0.0) + high * k * (1 + r)
    dark = s * np.maximum(-d, 0.0) + low * k * (1 - r)
    return np.where(bright < 0, bright * protect(r), bright) + np.where(dark > 0, dark * protect(-r), dark)


@lru_cache
def weights():
    c = coefficients("light")
    return np.asarray(c["tail"]), np.asarray(c["field"], np.float32)


def limit_lift(t, ev):
    room = np.maximum(0.0, -np.log2(luminance(t) + 1e-6))
    spread = np.maximum(0.00001, 0.9 * np.minimum(room, ev))
    excess = ev - room
    knee = ev - np.maximum(0.0, excess + spread) ** 2 / (4 * spread)
    return np.where(excess > spread, room, knee)


def response(rgb, h, s):
    if not h and not s:
        return rgb

    def apply(x):
        t = chord(x, scene())
        summary, tail, planes = field(t)
        k, d = weights()
        overlap = float(np.clip(tail @ k, 0.0, 1.4))
        shift = np.empty(t.shape[:2], t.dtype)
        # Bound the temporary basis matrix to 16k samples even when the input is large.
        stride = max(1, 16384 // t.shape[1])
        for i in range(0, len(t), stride):
            tile = [p[i : i + stride] for p in planes]
            deflection = np.clip(terms(summary, tile) @ d, -8.0, 8.0)
            shift[i : i + stride] = combine(h, s, deflection, overlap, shape(summary, tile))
        shift *= smooth(0.001, 0.18, summary[4])
        return adjust(t, limit_lift(t, shift))

    return transform(rgb, apply)
