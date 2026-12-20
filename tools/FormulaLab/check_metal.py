"""Compare matched Float32 charts against the vectorized CPU implementation."""

import argparse
import csv
import json
from collections import defaultdict

from common import chord, romm, unit
from corpus import CACHE, cases, check, pixels
from formula import apply
from meter import stops
from prepared import prepare_pass
from score import errors, suite, summary
from tone import scene

COLOR_FAMILIES = (
    "Calibration",
    "ShadowTint",
    "Saturation",
    "Vibrance",
    "SaturationVibrance",
    "ColorMixer",
    "ColorGrading",
    "CombinedColor",
)
FAMILIES = COLOR_FAMILIES + (
    "Exposure",
    "WhiteBalance",
    "WBPrimaries",
    "Contrast",
    "ParametricCurve",
    "Vignette",
    "Whites",
    "Blacks",
    "WhitesBlacks",
)


def prepare(role):
    cache = {}
    result = {}
    programs = {}
    for c in cases(role, FAMILIES):
        spec = prepare_pass(pixels(c, "input"), c["parameters"])
        if spec is not None:
            programs[c["id"]] = spec
        if c["parameters"].get("Whites2012", 0) <= 0:
            continue
        if c["inputSHA"] not in cache:
            t = chord(unit(romm(pixels(c, "input"))), scene())
            cache[c["inputSHA"]] = stops(t)
        result[c["id"]] = cache[c["inputSHA"]]
    (CACHE / f"prepared-{role}.json").write_text(json.dumps(programs, allow_nan=False, indent=2))
    (CACHE / f"headroom-{role}.json").write_text(json.dumps(result, allow_nan=False, indent=2))


def parity(role="validation"):
    groups = defaultdict(list)
    rows = []
    for c in cases(role, FAMILIES):
        actual = pixels(c, "analytic")
        expected = apply(pixels(c, "input"), c["parameters"])
        result = errors(actual - expected, "difference")
        groups[c["family"]].append(result)
        rows.append(dict(id=c["id"], family=c["family"], **result))
    if not rows:
        raise ValueError("No Metal cases")
    with (CACHE / f"parity-{role}.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for k, items in sorted(groups.items()):
        print(
            k,
            len(items),
            sum(t["difference"] for t in items) / len(items),
            max(t["differenceMax"] for t in items),
            flush=True,
        )
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", choices=["calibration", "validation"], default="validation")
    ap.add_argument("--prepare", action="store_true")
    args = ap.parse_args()
    if args.prepare:
        prepare(args.role)
        raise SystemExit(0)
    rows = parity(args.role)
    summary(suite(lambda c: pixels(c, "analytic"), "metal", args.role, FAMILIES))
    check(max(t["differenceMax"] for t in rows) < 0.001, "Float32 path diverged")
