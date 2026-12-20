"""Estimate grain from flat zones and checkerboards on the training charts."""

import numpy as np
from scipy.optimize import least_squares

from common import encode, romm, save, unit
from grain import amplitudes, geometry, softness, taps, widths
from supplement import pairs


def flat(x):
    height, width = x.shape[:2]
    return encode(unit(romm(x[7 : int(height * 0.41), 8 : width - 8])))[..., 0]


def checker(x):
    height, width = x.shape[:2]
    z = encode(unit(romm(x[int(0.74 * height) : -8])))[..., 0]
    return [z[:, int((i + 0.08) * width / 5) : int((i + 0.92) * width / 5)] for i in range(5)]


def metrics(x, y):
    z = flat(y) - flat(x)
    z -= z.mean()
    sig = z.std()
    z /= max(1e-12, sig)
    axis = [np.mean(z[:, :-i] * z[:, i:]) for i in (1, 2, 3, 4, 6, 8)]
    diagonal = [np.mean(z[:-i, :-i] * z[i:, i:]) for i in (1, 2)]
    attenuation = []
    for a, b in zip(checker(x), checker(y)):
        a = a - a.mean()
        attenuation.append(np.sum(a * (b - b.mean())) / np.sum(a * a))
    return np.array([sig, *axis, *diagonal, *attenuation])


def correlation(x, mode, p):
    a, b, c = [taps(s, 21) for s in widths(x, p)]

    def autocov(u, v):
        r = np.correlate(u, v, "full")[len(u) - 1 :]
        return np.r_[r[0] * r[[0, 1, 2, 3, 4, 6, 8]], r[1:3] ** 2]

    cov = autocov(c, c) if mode else autocov(a, a) - 2 * autocov(a, b) + autocov(b, b)
    return cov[1:] / cov[0]


def response(s):
    w = taps(s, 12)
    z = np.arange(-12, 13)
    return np.array(
        [(w @ (1 - 2 * np.minimum(z % (2 * i), -z % (2 * i)) / i)) ** 2 for i in [1, 2, 4, 8, 16]]
    )


def fit():
    data = []
    for c, x, y in pairs(["Grain"], "scenes"):
        p = c["parameters"]
        size, r = p["GrainSize"], p["GrainFrequency"]
        if not c["source"].startswith("noise-") or r not in (0, 100):
            continue
        d = np.hypot(*x.shape[:2])
        data.append((d, size, geometry(d, size), int(r == 100), metrics(x, y)))

    def estimate(fn, start, **kwargs):
        result = least_squares(fn, start, **kwargs)
        if not result.success:
            raise RuntimeError(result.message)
        print("Residual RMS", np.sqrt(np.mean(result.fun**2)))
        return result.x

    def spectral(p):
        return np.concatenate([correlation(t, r, p) - m[1:9] for _, _, t, r, m in data])

    def spread(p):
        return [np.log(amplitudes(t, p.reshape(-1, 2))[r] / (5 * m[0])) for _, _, t, r, m in data]

    def blur(p):
        return np.concatenate([response(softness(d, s, p)) - m[9:] for d, s, _, r, m in data if s > 25])

    kernel = estimate(
        spectral,
        [0.39, 0.62, 0.40, 0.16, 0.25, 0.195, 0.0, 0.0, 0.0],
        bounds=(
            [0.30, 0.46, 0.30, 0.08, 0.18, 0.1, -0.25, -0.25, -0.15],
            [0.50, 0.95, 0.55, 0.24, 0.48, 0.35, 0.25, 0.25, 0.15],
        ),
    )
    std = estimate(spread, np.zeros(12))
    soft = estimate(blur, [0.19, 0.14, 0.8, 0.8], bounds=([0, 0, 0.1, 0.1], [0.4, 1, 2, 2]))
    save(
        "grain",
        {
            "widths": kernel.reshape(3, 3).tolist(),
            "amplitudes": std.reshape(-1, 2).tolist(),
            "softness": soft.tolist(),
        },
    )


if __name__ == "__main__":
    fit()
