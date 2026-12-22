"""Separate the inescapable seed mismatch from grain appearance and detail loss."""

import csv

import numpy as np

from corpus import CACHE, cases, check, pixels
from fit_grain import metrics
from formula import apply


def main():
    rows = []
    for c in cases("validation", ["Grain"]):
        if not c["source"].startswith("noise-"):
            continue
        x = pixels(c, "input")
        target = metrics(pixels(c, "root"), pixels(c, "reference"))
        for name in ("current", "formula"):
            y = pixels(c, "current") if name == "current" else apply(x, c["parameters"])
            result = metrics(x, y)
            d = np.abs(target - result)
            check(np.isfinite(d).all(), c["id"])
            rows.append(
                {
                    "id": c["id"],
                    "source": c["source"],
                    "variant": name,
                    "targetStd": target[0],
                    "modelStd": result[0],
                    "targetAdjacent": target[1],
                    "modelAdjacent": result[1],
                    "stdError": d[0],
                    "adjacentError": d[1],
                    "correlationError": d[1:9].mean(),
                    "detailError": d[9:].mean(),
                }
            )
    check(bool(rows), "Use formula-scenes")
    with (CACHE / "grain-statistics.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for name in ("current", "formula"):
        group = [r for r in rows if r["variant"] == name]
        print(
            name,
            len(group),
            {k: round(float(np.mean([r[k] for r in group])), 6) for k in rows[0] if k.endswith("Error")},
        )


if __name__ == "__main__":
    main()
