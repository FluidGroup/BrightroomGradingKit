"""Float SDR scores. Values above 1 and negative samples are kept."""

import argparse
import csv
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np

from corpus import CACHE, cases, check, index, pixels

# Linear Display P3 to D50 XYZ, relative to the white point.
XYZ = np.array(
    [[0.515102, 0.291965, 0.157153], [0.241182, 0.692236, 0.066582], [-0.001049, 0.041882, 0.784377]],
    np.float32,
)
WHITE = XYZ.sum(axis=1)


def lab(x):
    y = x @ (XYZ / WHITE[:, None]).T
    f = np.where(y > (6 / 29) ** 3, np.cbrt(y), y * 841 / 108 + 4 / 29)
    return np.stack(
        [116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1
    )


def errors(diff, key):
    d = np.max(np.abs(diff), axis=-1).ravel()
    i = int(0.99 * (len(d) - 1))
    mean = float(np.mean(d, dtype=np.float64))
    top = float(np.max(d))
    d.partition(i)
    return {key: mean, key + "99": float(d[i]), key + "Max": top}


def metrics(c, prediction, parent=None):
    original = pixels(c, "input")
    target = pixels(c, "reference")
    neutral = pixels(c, "root")
    check(original.shape == prediction.shape and np.isfinite(prediction).all(), c["id"])
    change = prediction - original
    expected = target - neutral
    result = errors(change - expected, "response")
    result.update(errors(prediction - target, "absolute"))
    # Match a non-neutral parent with the same model, not the raw input.
    if parent is not None:
        result.update(errors((prediction - parent) - (target - pixels(c, "parent")), "parent"))
    else:
        result.update(
            {k.replace("response", "parent"): v for k, v in result.items() if k.startswith("response")}
        )
    # Perceptual diagnostic, not used for selection. Whole frame (no gamma rounding).
    la, lb = lab(prediction), lab(target)
    result["meanDE76"] = float(np.mean(np.linalg.norm(la - lb, axis=-1), dtype=np.float64))
    result["meanLStar"] = float(np.mean(abs(la[..., 0] - lb[..., 0]), dtype=np.float64))
    return result


def suite(run, variant, role="validation", families=None, folder=CACHE, studies=None, *, name=None):
    chosen = cases(role, families, **({"studies": studies} if studies else {}))

    @lru_cache(maxsize=4)
    def predict(key):
        c = index()[key]
        if c["role"] == "control":
            return pixels(c, "input")
        return run(c)

    out = []
    for c in chosen:
        if variant == "current" and c["family"] in ("WhiteBalance", "WBPrimaries"):
            continue
        p = predict(c["id"])
        parent = predict(c["parent"]) if c["parent"] != c["root"] else None
        d = metrics(c, p, parent)
        out.append({k: c[k] for k in ("id", "study", "family", "role", "source", "group")} | d)
    check(bool(out), variant)
    dest = folder / ((name or variant) + "-" + role + ".csv")
    with dest.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=out[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(out)
    return out


def stats(rows):
    groups = defaultdict(list)
    for item in rows:
        groups[item["family"]].append(item)
    return {
        k: dict(
            n=len(group),
            **{
                field: float(np.mean([float(r[field]) for r in group]))
                for field in ("response", "response99", "absolute", "parent", "meanLStar", "meanDE76")
            },
        )
        for k, group in sorted(groups.items())
    }


def summary(rows):
    for k, v in stats(rows).items():
        print(
            f"{k:20} {v['n']:3d} {v['response']:.6f} {v['response99']:.6f} "
            f"{v['absolute']:.6f} {v['parent']:.6f} {v['meanDE76']:.3f}",
            flush=True,
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("variant", choices=["current", "identity", "formula"])
    parser.add_argument("--role", default="validation", choices=["calibration", "validation"])
    parser.add_argument("--families", nargs="+")
    parser.add_argument("--name")
    parser.add_argument("--output", type=Path, default=CACHE)
    args = parser.parse_args()
    if args.variant == "formula":
        from formula import apply

        def run(c):
            return apply(pixels(c, "input"), c["parameters"])
    else:

        def run(c):
            return pixels(c, "input" if args.variant == "identity" else "current")

    check(not args.families or args.name, "Choose --name for a partial run")
    print("family                 n rel     rel99    abs      parent   dE76")
    summary(suite(run, args.variant, args.role, args.families, args.output, name=args.name))


if __name__ == "__main__":
    main()
