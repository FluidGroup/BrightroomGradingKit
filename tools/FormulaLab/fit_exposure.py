"""Fit a monotone Bezier shoulder on positive exposures of a gray chart."""

import numpy as np
from scipy.interpolate import BSpline
from scipy.optimize import nnls
from scipy.special import comb

from common import romm, save, unit
from exposure import knots
from supplement import pairs
from tone import scene


def ramps(folder="ranges"):
    for c, x, y in pairs(["Exposure"], folder):
        if c["source"] != "range-0":
            continue
        e = c["parameters"]["Exposure2012"]

        def read(z):
            ramp = z[: int(np.ceil(0.34 * (len(z) - 1)))].astype(float)
            t = scene()(unit(romm(ramp)).mean(-1))
            return -np.log2(np.maximum(1e-12, t.ravel()))

        yield e, read(x), read(y)


def basis(t, n):
    j = np.arange(n + 1)
    return comb(n, j) * t[..., None] ** j * (1.0 - t[..., None]) ** (n - j)


def solve(rows, degree, interior, ridge=1e-5):
    # The first row is an exact identity at zero stops. The first and last
    # Bezier ordinates of every row are 0 and 2. Fit only interior ordinates.
    xs, ys = [], []
    grid = np.linspace(0, 1, 193)
    shape = basis(grid, degree)
    for ev, d, u in rows:
        if ev <= 0 or ev > 2:
            continue
        x = (2 + ev) * grid
        idx = np.argsort(d)
        values = np.interp(x, np.r_[0.0, d[idx]], np.r_[0.0, u[idx]])
        mix = BSpline.design_matrix([ev], knots(interior), 3).toarray()[0]
        block = np.einsum("ij,k->ikj", shape[:, 1:-1], mix).reshape(len(x), -1)
        identity = np.arange(1, degree) * 2 / degree
        ys.append(values - 2 * shape[:, -1] - block[:, : degree - 1] @ identity)
        xs.append(block[:, degree - 1 :])
    data, target = np.vstack(xs), np.hstack(ys)
    # The linear constraints enforce monotonicity at every dose, since
    # the cubic B-spline blending weights are nonnegative.
    diff = np.diff(np.eye(degree + 1), axis=0)
    a = np.kron(np.eye(len(interior) + 3), diff[:, 1:-1])
    b = np.tile(2 * diff[:, -1], len(interior) + 3)
    gram = data.T @ data + ridge * (a.T @ a)
    beta = np.linalg.solve(gram, data.T @ target - ridge * a.T @ b)
    # Also require the ordinates to decrease with slider strength.
    # At fixed input the argument d/(2+ev) decreases too. The curve then
    # cannot darken a highlight when the user increases Exposure.
    step = -np.diff(np.eye(len(interior) + 4), axis=0)
    a = np.vstack((a, np.kron(step[:, 1:], np.eye(degree - 1))))
    b = np.r_[b, np.kron(step[:, 0], identity)]
    if np.min(a @ beta + b) < 0:
        # Nonnegative least squares for the dual of the quadratic program.
        v = np.linalg.solve(gram, a.T)
        q = a @ v
        factor = np.linalg.cholesky(0.5 * (q + q.T) + 1e-9 * np.max(np.diag(q)) * np.eye(len(q)))
        active, _ = nnls(factor.T, np.linalg.solve(factor, -a @ beta - b), maxiter=20000)
        beta += v @ active
    rows = np.vstack([np.arange(1, degree) * 2 / degree, beta.reshape(-1, degree - 1)])
    rows = np.maximum.accumulate(np.clip(rows, 0.0, 2.0), axis=1)
    return np.minimum.accumulate(rows, axis=0)


def fit():
    interior = [0.09, 0.23, 0.48, 0.83, 1.26, 1.62]
    data = list(ramps())
    p = solve(data, 10, interior)
    save("exposure", {"knots": interior, "ordinates": p.tolist()})


if __name__ == "__main__":
    fit()
