"""Distill the two project-owned neutral curves in the optional ProRAW branch."""

import argparse
import re
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.special import softmax

from common import save
from scene import Scene


def read(path):
    source = path.read_text()
    for key, name in [("default", "lightness"), ("apple", "appleLightness")]:
        segment = source.split("constant float " + name + "[] = {", 1)[-1].split("};", 1)[0]
        y = np.array(list(map(float, re.findall(r"(\d+\.\d+)f", segment))))
        if len(y) != 59 or y[0] != 0 or y[-1] != 100 or np.any(np.diff(y) < 0):
            raise ValueError(f"Missing or invalid {name}. Supply the ProRAW experiment source.")
        yield key, y


def fit(y, n):
    x = np.arange(59) / 4 - 12.0
    left, right = float(x[y == 0].max()), float(x[y == 100].min())
    dense = np.linspace(left, right, round((right - left) * 16) + 1)
    target = np.interp(dense, x, y)
    t = (dense - left) / (right - left)

    def pack(row):
        u = np.cumsum(softmax(row[:n]))
        v = np.cumsum(softmax(row[n : 2 * n]))
        return {"x": np.r_[0, u[:-1], 1], "y": np.r_[0, v[:-1], 1], "slope": np.exp(row[2 * n :])}

    def loss(row):
        return 100 * Scene(pack(row))(t) - target

    best = None
    for a in [0, 0.35, 0.7, 1.0]:
        xi = np.linspace(0, 1, n + 1)
        u = (1 - a) * xi + a * np.interp(100 * xi, target, t)
        v = np.interp(u, t, target) / 100
        s = np.clip(np.gradient(v, u), 1e-6, None)
        start = np.log(np.r_[np.diff(u), np.maximum(1e-8, np.diff(v)), s])
        result = least_squares(loss, start, bounds=(-25, 8), max_nfev=220)
        if best is None or result.cost < best.cost:
            best = result
    model = pack(best.x)
    delta = abs(best.fun)
    print(n, "MAE / max L*", round(delta.mean(), 6), round(delta.max(), 6), flush=True)
    return dict(domain=[left, right], **{k: v.tolist() for k, v in model.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--sweep", action="store_true")
    args = parser.parse_args()
    output = {}
    for k, y in read(args.path):
        print(k, flush=True)
        for count in range(5, 10) if args.sweep else [8 if k == "default" else 6]:
            output[k] = fit(y, count)
    if not args.sweep:
        save("raw", output)
