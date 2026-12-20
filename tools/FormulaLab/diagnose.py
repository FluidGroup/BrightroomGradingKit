"""Within-chart controls that isolate the slider law from its spatial estimate.

The extra input in each experiment is an edit of the same chart at another
strength. This is diagnostic only and must not be used at render time.
"""

from collections import defaultdict
from statistics import mean

import numpy as np

from common import chord, ends, romm, transform, unit
from corpus import CACHE, check, pixels
from fit_light import collect, frame
from fit_meter import strength
from formula import apply
from light import combine, field, limit_lift, protect, shape
from points import change, parameters
from report import write
from spatial import adjust
from supplement import pairs
from surrounds import DIRECTORY, sample_pairs
from tone import scene


def error(a, b):
    return float(np.mean(np.max(abs(a - b), axis=-1), dtype=np.float64))


def brightness(x):
    return chord(unit(romm(x)), scene())


def whites():
    for rows in [pairs(["Whites"]), pairs(["Whites"], "data"), sample_pairs("calibration")]:
        charts = defaultdict(list)
        for c, src, target in rows:
            if c["parameters"]["Whites2012"] > 0:
                charts[c["source"]].append((c, src, target))
        for group in charts.values():
            full = next((i for i in group if i[0]["parameters"]["Whites2012"] == 100), None)
            if full is None or len(group) < 2:
                continue
            t = brightness(full[1])
            estimate = strength(t, brightness(full[2]))
            if estimate is None:
                continue
            for c, src, dst in group:
                p = c["parameters"]
                if p["Whites2012"] == 100:
                    continue
                z = change(t, p["Whites2012"] / 100, 0, parameters(), headroom=estimate)
                predicted = transform(src, lambda _, z=z: chord(z, scene().display))
                yield c["source"], "Whites+", error(apply(src, p), dst), error(predicted, dst)


def lights():
    for name, rows in sorted(collect().items()):
        t, g = frame(rows)
        required = {(-100, 0), (0, -100), (-100, 100)}
        if not required.issubset(g):
            continue
        summary, _, planes = field(t)
        r = shape(summary, planes)
        _, u = ends(t)
        h, s, d = -g[-100, 0], -g[0, -100], -g[-100, 100]
        mask = (
            (u > 0.004)
            & (u < 0.94)
            & (u * 2**-h > 0.001)
            & (u * 2**-s > 0.001)
            & (u * 2**-d > 0.002)
            & (u * 2**-d < 0.96)
        )
        if mask.sum() < 40:
            continue
        d = d / protect(np.sign(d) * r)
        k = (h + s - np.maximum(d, 0) * protect(r) - np.maximum(-d, 0)) / ((1 + r) * protect(r) + (1 - r))
        overlap = float(np.clip(np.median(k[mask]), 0, 1.4))
        for c, src, dst in rows:
            p = c["parameters"]
            a, b = p.get("Highlights2012", 0), p.get("Shadows2012", 0)
            if (a, b) in required:
                continue
            shift = combine(a / 100, b / 100, d, overlap, r)
            result = transform(src, lambda _, t=t, shift=shift: adjust(t, limit_lift(t, shift)))
            yield name, c["family"], error(apply(src, p), dst), error(result, dst)


def old_whites():
    out = []
    for c, neutral, target in sample_pairs("validation"):
        src = pixels(c, "input", DIRECTORY)
        values = [src, pixels(c, "current", DIRECTORY), apply(src, c["parameters"])]
        scores = [error(y - src, target - neutral) for y in values]
        out.append({"id": c["id"], "identity": scores[0], "current": scores[1], "formula": scores[2]})
    return out


def run():
    groups = defaultdict(list)
    for records in (whites(), lights()):
        for name, family, modeled, observed in records:
            check(np.all(np.isfinite([modeled, observed])), name)
            groups[family].append((name, modeled, observed))
    results = []
    for key, data in sorted(groups.items()):
        results.append(
            {
                "family": key,
                "count": len(data),
                "sources": len({t[0] for t in data}),
                "modeled": mean(c[1] for c in data),
                "usingOtherStrength": mean(c[2] for c in data),
            }
        )
    for r in results:
        print(r)
    write(CACHE / "inversion.csv", results)
    write(CACHE / "surrounds.csv", old_whites())


if __name__ == "__main__":
    run()
