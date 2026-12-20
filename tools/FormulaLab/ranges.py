"""Independent exposure, point refinement, frequency and surround probes."""

import argparse
import hashlib
import json
from pathlib import Path

from challenge import acquire, label, setup
from corpus import HERE, ROOT, check

EDITION = "formula-ranges"
BASE = [[640, 256, 0, 0, 0, 0, 0, 0]]
SWEEPS = [
    [384, 192, 1, a, b, g, 0, 0] for a, b in [(0.0, 1.0), (0.07, 0.65), (0.28, 0.88)] for g in [0.5, 1.0, 2.0]
]
STEPS = [
    [384, 192, 2, a, b, 1, f, 0]
    for a, b in [(0.06, 0.48), (0.15, 0.81), (0.36, 0.97)]
    for f in [0.13, 0.5, 0.87]
]
FREQUENCIES = [[384, 192, 3, 0.22, 0.76, 1.0, s, 0] for s in [1, 2, 4, 8, 16, 32, 64, 128]]
SCALES = [[w, w // 2, 4, 0.16, 0.72, 1.0, w // f, 0] for w in [192, 768] for f in [16, 64]]
TRAIN = BASE + SWEEPS + STEPS + FREQUENCIES + SCALES
TEST = [
    [496, 256, 0, 0, 0, 0, 0, 1],
    [448, 224, 1, 0.04, 0.92, 1.27, 0, 1],
    [448, 224, 2, 0.12, 0.69, 1.0, 0.76, 1],
    [448, 224, 3, 0.18, 0.82, 1.0, 12, 1],
    [448, 224, 4, 0.23, 0.66, 1.0, 7, 1],
]
OPTIONS = TRAIN + TEST


def edits(mode, test):
    if mode == 0:
        sweep = (
            [-475, -262, -182, -117, -89, -33, -7, 8, 19, 47, 72, 134, 187, 214, 273, 324, 361, 412, 479]
            if test
            else [
                -500,
                -400,
                -325,
                -300,
                -275,
                -250,
                -225,
                -200,
                -175,
                -150,
                -125,
                -105,
                -100,
                -90,
                -80,
                -70,
                -60,
                -50,
                -40,
                -30,
                -20,
                -15,
                -10,
                -5,
                -2,
                -1,
                1,
                2,
                5,
                10,
                15,
            ]
            + list(range(20, 501, 10))
        )
        for e in sweep:
            yield {"Exposure2012": e / 100}
        for refine in [16, 73] if test else [0, 25, 50, 100]:
            for curve in [["0, 0", "70, 32", "176, 210", "255, 255"], ["0, 20", "122, 164", "255, 232"]]:
                p = {"ToneCurveName2012": "Custom", "ToneCurvePV2012": curve, "CurveRefineSaturation": refine}
                yield p
                yield p | {
                    "ToneCurvePV2012Red": ["0, 8", "95, 147", "255, 252"],
                    "ToneCurvePV2012Blue": ["0, 0", "178, 155", "255, 233"],
                }
        return
    if test:
        for key in ("Clarity2012", "Texture", "Dehaze", "Highlights2012", "Shadows2012", "Whites2012"):
            for a in [-64, 82]:
                yield {key: a}
        yield {"Highlights2012": -61, "Shadows2012": 33}
        yield {"Highlights2012": 42, "Shadows2012": -71}
        return
    for h, s in [(-100, 0), (0, -100), (-100, 100), (100, -100), (-50, -50), (100, 0), (0, 100)]:
        yield {k: v for k, v in [("Highlights2012", h), ("Shadows2012", s)] if v}
    yield {"Whites2012": 100}
    if mode >= 2:
        for k in ("Clarity2012", "Texture", "Dehaze"):
            for a in [-100, 100]:
                yield {k: a}


def build():
    rows = []
    for i, option in enumerate(OPTIONS):
        source = "range-" + str(i)
        test = i >= len(TRAIN)
        split = "validation" if test else "calibration"
        for p in [{}, *edits(option[2], test)]:
            key = (
                "fr-"
                + source
                + "-"
                + hashlib.sha256(json.dumps([source, p], sort_keys=True).encode()).hexdigest()[:12]
            )
            if not p:
                root = key
            rows.append(
                {
                    "id": key,
                    "sourceID": source,
                    "kind": "chart",
                    "group": "test" if p else "neutral",
                    "parameters": p,
                    "role": split if p else "control",
                    "split": split,
                    "parentID": root if p else None,
                    "repeat": 0,
                }
            )
    check(len({c["id"] for c in rows}) == len(rows), "Duplicate condition")
    return {"edition": EDITION, "cases": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["prepare", "register"])
    ap.add_argument("base", type=Path)
    ap.add_argument("--catalog", type=Path)
    opts = ap.parse_args()
    base = opts.base.resolve()
    ref = base / "corpus"
    if opts.action == "prepare":
        check(not ref.exists(), "Choose a fresh, independent directory")
        setup(ref)
        prefix = (
            (ROOT / "generators/chart-suite.swift")
            .read_text()
            .partition("if CommandLine.arguments.dropFirst")[0]
        )
        (ref / "generators/chart-suite.swift").write_text(prefix + (HERE / "Ranges.swiftpart").read_text())
        acquire.write(ref / "options.json", OPTIONS)
    check(acquire.read(ref / "options.json") == OPTIONS, "Changed scene definitions")
    acquire.ROOT = ref
    acquire.CHART_STUDIES[EDITION] = (str(ref / "options.json"), build)
    if opts.action == "prepare":
        acquire.prepare(base / EDITION, opts.catalog, EDITION)
        label(base, EDITION)
    else:
        acquire.register(base / EDITION, EDITION)


if __name__ == "__main__":
    main()
