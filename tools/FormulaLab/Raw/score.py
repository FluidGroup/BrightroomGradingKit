"""Check RAW replays at quarter resolution after full-resolution development."""

import argparse
import csv
from pathlib import Path

import numpy as np


def read(file):
    x = np.fromfile(file, "<f4").reshape(-1, 4)
    if not np.isfinite(x).all() or np.min(x[:, 3]) < 0.98:
        raise ValueError(file)
    return x[:, :3]


def lstar(x):
    y = x @ np.float32([0.241182, 0.692236, 0.066581])
    return np.where(y > (6 / 29) ** 3, 116 * np.cbrt(y) - 16, 903.296296 * y)


def mae(x):
    return float(np.mean(np.abs(x), dtype=np.float64))


def evaluate(reference, output, variant="analytic"):
    with (reference / "cases.tsv").open() as stream:
        jobs = list(csv.reader(stream, delimiter="\t"))
    base = {}
    for camera, _, h, s, e, key in jobs:
        if float(h) == float(s) == 0 and key != "repeat":
            base[camera, float(e)] = key

    def arrays(camera, key):
        name = camera + "-" + key
        table = read(output / "table" / (name + ".bin"))
        previous = read(reference / "pixels" / (name + "-A.bin"))
        if not np.array_equal(table, previous):
            raise ValueError("The table rendering differs from the #10 baseline for " + name)
        return (
            read(reference / "pixels" / (name + "-R.bin")),
            table,
            read(output / variant / (name + ".bin")),
        )

    for camera, _, high, low, ev, key in jobs:
        h, s, e = map(float, (high, low, ev))
        images = arrays(camera, key)
        target, tab, candidate = map(lstar, images)
        tag = base[camera, e]
        if key == "repeat":
            if not all(np.array_equal(x, y) for x, y in zip(images, arrays(camera, tag))):
                raise ValueError("Failed repeat for " + camera)
            continue
        row = {
            "camera": camera,
            "edit": key,
            "highlights": h,
            "shadows": s,
            "ev": e,
            "tableL": mae(tab - target),
            "formulaL": mae(candidate - target),
            "deltaL": mae(candidate - tab),
            "maxL": float(np.max(abs(candidate - tab))),
            "deltaRGB": mae(abs(images[1] - images[2]).max(axis=-1)),
            "tableResponse": "",
            "formulaResponse": "",
        }
        if h or s:
            a, b, c = map(lstar, arrays(camera, tag))
            row.update(
                tableResponse=mae((tab - b) - (target - a)),
                formulaResponse=mae((candidate - c) - (target - a)),
            )
        yield row


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("reference", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--variant", default="analytic")
    args = ap.parse_args()
    data = list(evaluate(args.reference, args.output, args.variant))
    with (args.output / (args.variant + ".csv")).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
    for k in sorted({x["camera"] for x in data}):
        group = [r for r in data if r["camera"] == k]
        print(k, len(group), "base L*, all L*, edit response, difference vs. table, peak difference")
        for name in ("table", "formula"):
            print(
                name,
                *(
                    round(float(np.mean([r[name + suffix] for r in group if keep(r)])), 6)
                    for suffix, keep in [
                        ("L", lambda t: t["tableResponse"] == ""),
                        ("L", lambda t: True),
                        ("Response", lambda t: t["tableResponse"] != ""),
                    ]
                ),
                round(np.mean([r["deltaL"] for r in group]), 6),
                round(max(r["maxL"] for r in group), 6),
            )
