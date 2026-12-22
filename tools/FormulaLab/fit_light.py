"""Separate the opposite, single and equal slider responses on calibration scenes."""

from collections import defaultdict

import numpy as np

from common import chord, ends, romm, save, unit
from light import field, protect, shape, terms
from supplement import pairs
from tone import scene


def collect():
    groups = defaultdict(list)
    for folder in [None, "fields", "data", "scenes", "ranges", "meter"]:
        for c, x, y in pairs(["Highlights", "Shadows", "HighlightsShadows"], folder):
            groups[c["source"]].append((c, x, y))
    return groups


def frame(group):
    x = chord(unit(romm(group[0][1])), scene())
    _lo, hi = ends(x)
    g = {}
    for c, _, y in group:
        p = c["parameters"]
        ky = (p.get("Highlights2012", 0), p.get("Shadows2012", 0))
        v = chord(unit(romm(y)), scene()).max(-1)
        g[ky] = np.log2(np.maximum(1e-6, v) / np.maximum(1e-6, hi))
    return x, g


def observations():
    for src, group in sorted(collect().items()):
        yield src, *frame(group)


def extract(t, g):
    summary, tail, planes = field(t)
    r = shape(summary, planes)
    _, u = ends(t)
    h, s = -g[-100, 0], -g[0, -100]
    reliable = (u > 0.004) & (u < 0.94) & (u * np.exp2(-h) > 0.001) & (u * np.exp2(-s) > 0.001)
    if (-100, 100) in g:
        d = -g[-100, 100]
        z = u * np.exp2(-d)
        reliable &= (z > 0.002) & (z < 0.96)
        d = d / protect(np.sign(d) * r)
        scale = (1 + r) * protect(r) + (1 - r)
        base = (h + s - np.maximum(d, 0) * protect(r) - np.maximum(-d, 0)) / scale
        if (-50, -50) in g:
            base = (-2 * g[-50, -50] - h - s) / scale
    else:
        # Use the non-dominant single-slider response.
        base = np.minimum(h / np.maximum(0.05, (1 + r) * protect(r)), s / np.maximum(0.05, 1 - r))
        d = None
    k = float(np.clip(np.median(base[reliable]), 0, 1.4))
    if d is None:
        d = h / protect(r) - s - 2 * k * r
    usable = (u > 0.003) & (u < 0.99) & (np.abs(d) < 9)
    rng = np.random.default_rng(619)
    sample = rng.choice(np.flatnonzero(usable), min(4500, int(usable.sum())), replace=False)
    maps = [f.ravel()[sample] for f in planes]
    y = d.ravel()[sample]
    a = terms(summary, maps)
    weight = 0.05 + np.minimum(1.0, u.ravel()[sample] / 0.12)
    weight *= np.where(reliable.ravel()[sample], 1.0, 0.2)
    return tail, k, np.column_stack([a, -y]).astype(float), weight.astype(float)


def solve(samples, ridge=24.0, steps=5):
    X, Y = [], []
    for name, (tail, k, m, w) in samples.items():
        X.append(tail)
        Y.append(k)
    a = np.array(X)
    c = np.linalg.solve(a.T @ a + 0.12 * np.eye(a.shape[1]), a.T @ Y)
    p = None
    for i in range(steps):
        gram = 0.0
        for name, (tail, k, m, w) in samples.items():
            w = w * (0.3 if name.startswith("field-") else 1.0)
            r = w if p is None else w / np.sqrt(1 + ((m @ p) / 0.087) ** 2)
            gram += m.T @ (m * r[:, None])
        mat = gram[:-1, :-1]
        p = np.r_[np.linalg.solve(mat + ridge * np.eye(len(mat)), -gram[:-1, -1]), 1.0]
    return c, p[:-1]


def fit(frames=observations):
    data = {src: extract(t, g) for src, t, g in frames()}
    c, p = solve(data)
    for src, (a, k, m, w) in data.items():
        print(src, np.round([k, a @ c, np.average(abs(m @ np.r_[p, 1]), weights=w)], 4))
    save("light", {"field": p.tolist(), "tail": c.tolist()})


if __name__ == "__main__":
    fit()
