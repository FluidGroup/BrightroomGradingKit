"""A common exposure shoulder, in stops below scene white."""

from functools import lru_cache
from math import comb

import numpy as np
from scipy.interpolate import BSpline

from common import coefficients, unit


def knots(values):
    return np.r_[np.repeat(0.0, 4), values, np.repeat(2.0, 4)]


def power(row):
    # Expand a Bezier ordinate once per slider. The centered argument lies
    # in [-1,1], which avoids the cancellation of a power series at t=1.
    n = len(row) - 1
    v = np.polynomial.Polynomial([0.5, 0.5])
    return sum(a * comb(n, j) * v**j * (1 - v) ** (n - j) for j, a in enumerate(row)).coef


@lru_cache(maxsize=128)
def parameters(amount):
    p = coefficients("exposure")
    y = np.asarray(p["ordinates"])
    row = BSpline(knots(p["knots"]), y, 3, extrapolate=False)(amount)
    c = power(np.r_[0.0, row, 2.0])
    return c, np.polynomial.polynomial.polyder(c)


def stops(d, ev):
    if ev == 0:
        return d
    # The shoulder is reapplied after every two added stops.
    if ev > 2:
        return stops(stops(d, 2.0), ev - 2.0)
    q = ev if ev > 0 else min(-ev, 1.0)
    span = 2 + q
    c, derivative = parameters(float(q))
    polyval = np.polynomial.polynomial.polyval
    d = np.maximum(0.0, d)
    if ev > 0:
        u = polyval(2 * unit(d / span) - 1, c.astype(d.dtype))
        return np.where(d >= span, d - ev, np.where(d == 0, 0.0, np.clip(u, 0.0, 2.0)))
    # For reductions beyond one stop, apply the excess as a straight
    # multiplier before solving the last stop. Invert on its bracket only.
    y = d - ev - q
    result = d - ev
    use = (y < 2.0) & (y > 0.0)
    v = y[use].astype(float)
    z = np.clip(2 * (v + q) / span - 1, -1, 1)
    for _ in range(7):
        z = np.clip(z - (polyval(z, c) - v) / np.maximum(polyval(z, derivative), 1e-7), -1, 1)
    bad = np.abs(polyval(z, c) - v) > 1e-8
    if bad.any():
        a, b = -np.ones(bad.sum()), np.ones(bad.sum())
        for _ in range(23):
            mid = (a + b) * 0.5
            lower = polyval(mid, c) < v[bad]
            a, b = np.where(lower, mid, a), np.where(lower, b, mid)
        z[bad] = (a + b) * 0.5
    out = np.where(y <= 0, 0.0, result)
    out[use] = span * 0.5 * (1 + z)
    return out


def gain(t, ev):
    if ev == 0:
        return t
    d = -np.log2(np.maximum(t, 1e-20))
    return np.where(t <= 0, 0.0, np.exp2(-stops(d, ev)))
