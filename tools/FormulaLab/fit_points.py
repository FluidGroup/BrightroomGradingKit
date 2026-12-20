"""Fit continuous tonal-point laws on the additional arc ramp plus the RGB cube."""

import numpy as np
from scipy.optimize import least_squares

from common import chord, romm, save, unit
from supplement import pairs
from tone import scene


def samples(k, direction):
    rng = np.random.default_rng(1239)
    for source in (None, "data"):
        for c, src, dst in pairs([k], source):
            amount = c["parameters"][k + "2012"] / 100
            if c["source"] not in ("arc", "rgb-fit") or direction * amount <= 0:
                continue

            def convert(z):
                return chord(unit(romm(z.reshape(-1, 3)[::7].astype(float))), scene())

            x, y = convert(src), convert(dst)
            hi, out = x.max(-1), y.max(-1)
            gray = x @ np.array([0.25, 0.5, 0.25])
            valid = (hi > 0.002) & (hi < 0.98) & (out < 0.98) & (x.min(-1) > 0.001)
            pick = rng.choice(np.flatnonzero(valid), 1200, replace=False)
            yield np.stack([np.full_like(hi, abs(amount)), gray, hi, out])[..., pick]


def fit():
    a, l, t, y = np.hstack(list(samples("Blacks", 1)))

    def cost(p):
        k = np.polynomial.polynomial.polyval(a, p)
        d = a * (1 - l) ** 2 / (k * (1 + 8 * l) + 9 * a * l)
        return (t * (1 + d) - y) / (t + 0.1)

    result = least_squares(cost, [1.6, -0.5, 0.025], loss="soft_l1", f_scale=0.00015)
    print("Lift", result.x, np.mean(abs(result.fun)))
    params = {"lift": result.x.tolist()}

    a, l, t, y = np.hstack(list(samples("Whites", -1)))
    # Invert the normalized response, then refine in the forward direction.
    shape = (6, 6)
    design = np.polynomial.polynomial.polyvander2d(2 * a - 1, 2 * np.sqrt(l) - 1, np.subtract(shape, 1))
    r = np.append(np.full(1, 1.0), np.zeros(design.shape[1] - 1))
    effect = t * l * (1 - l * l) * a

    def solve(p):
        denom = np.maximum(0.0001, a + (1 - a) * (design @ p))
        return np.r_[(t - y - effect / denom) / (t + 0.1), p * 0.0005]

    def jac(p):
        denom = np.maximum(0.0001, a + (1 - a) * (design @ p))
        return np.vstack(
            (design * (effect * (1 - a) / (denom**2 * (t + 0.1)))[:, None], np.eye(len(p)) * 0.0005)
        )

    res = least_squares(solve, r, jac=jac, loss="soft_l1", f_scale=0.0003, max_nfev=75)
    print("Roll", res.nfev, np.mean(abs(res.fun)))
    params["roll"] = res.x.reshape(shape).tolist()

    a, l, t, y = np.hstack(list(samples("Blacks", -1)))
    z = np.maximum(0.0, (a - 0.25) / 0.75)
    x = t > 0.45
    u = np.polynomial.polynomial.polyvander(z, 4) * z[:, None] ** 2
    d = (t - y) / np.maximum(1 - t, 0.001) - 0.02 * a
    p = least_squares(
        lambda p: (u[x] @ p - d[x]) * (1 - t[x]), np.zeros(5), loss="soft_l1", f_scale=0.00006
    ).x
    params["black"] = p.tolist()
    depth = 0.02 * a + u @ p
    v = unit(np.log2(0.45 / np.maximum(0.001, t)) / 8)
    design = np.polynomial.polynomial.polyvander2d(2 * a - 1, 2 * v - 1, [3, 4])
    design *= (v * depth * (1 - t))[:, None]
    rhs = y - t + (1 - t) * depth
    j = (y > 0.0025) & (t < 0.45)
    r = np.linalg.lstsq(design[j], rhs[j], rcond=None)[0]

    def fn(p):
        prediction = t - depth * (1 - t) + design @ p
        return np.r_[(unit(prediction) - y) / (t + 0.06), 0.001 * p]

    def jac(p):
        prediction = t - depth * (1 - t) + design @ p
        return np.vstack((design * ((prediction > 0) / (t + 0.06))[:, None], np.eye(len(p)) * 0.001))

    res = least_squares(fn, r, jac=jac, loss="soft_l1", f_scale=0.00055)
    print("Drop", p, np.mean(abs(res.fun)))
    params["toe"] = res.x.reshape(4, 5).tolist()
    save("points", params)


if __name__ == "__main__":
    fit()
