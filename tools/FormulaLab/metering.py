"""Independent exposure, point refinement, frequency and surround probes."""

import argparse
import hashlib
import json
from pathlib import Path

from challenge import acquire, label, setup
from corpus import HERE, ROOT, check

EDITION = "formula-meter"
# A plus-30 exposure of the white point leaves substantial headroom.
PLATES = [
    [256, 192, level, 0, 0, 0, 0, 0]
    for level in [
        0.055,
        0.09,
        0.12,
        0.16,
        0.21,
        0.25,
        0.32,
        0.37,
        0.4,
        0.45,
        0.5,
        0.55,
        0.6,
        0.65,
        0.71,
        0.75,
        0.8,
        0.85,
        0.9,
    ]
]
RAMP = [
    [w, h, a, 0, 0, r, 0, 0]
    for w, h in [(256, 192), (384, 256), (512, 256), (384, 384)]
    for a in [0.18, 0.40, 0.64]
    for r in [1, 2, 4, 8]
]
STEPS = [
    [384, 256, 0.21, 0.86, j, 4, 0, 0]
    for j in list(range(1, 25)) + [32, 41, 48, 64, 72, 95, 96, 120, 144, 160, 192, 224]
]
FACES = [
    [w, h, 0.21, 0.86, j, 4, o, 0]
    for w, h in [(256, 192), (512, 256)]
    for o in [0, 2, 3]
    for j in [2, 5, 10, 19, 38, 72]
]
TEST = [[448, 264, 0.265, 0.71, j, 3, o, 0] for j in [3, 13, 28, 52, 125] for o in [1, 2, 4]]
TEST += [[320, 240, z, 0, 0, 0, 0, 0] for z in [0.085, 0.19, 0.47, 0.62, 0.81]]


def composite(i, test):
    return [
        432 if test else 400,
        288 if test else 256,
        -1,
        0.562 + i * 1.11,
        [0.84, 1.67, 1.1, 0.76, 1.9, 1.21, 2.28][i % 7],
        [0.05, 0.13, 0, 0.19, 0, 0.08][i % 6],
        int(test),
        [0.78, 1.0, 1.07, 0.62, 1.19][i % 5],
    ]


TRAIN = PLATES + RAMP + STEPS + FACES + [composite(i, False) for i in range(13)]
OPTIONS = TRAIN + TEST + [composite(i, True) for i in range(14, 20)]


def edits(mode, test):
    if mode >= 0:
        yield {"Whites2012": 44 if test else 30}
        return
    for k in ("Clarity2012", "Texture", "Dehaze", "Highlights2012", "Shadows2012"):
        for a in [-52, 71] if test else [-100, 100]:
            yield {k: a}
    yield {"Whites2012": 59 if test else 100}
    if test:
        yield {"Highlights2012": -67, "Shadows2012": 49}
        yield {"Highlights2012": -17, "Shadows2012": -5}
        yield {
            "Exposure2012": 0.28,
            "Contrast2012": 18,
            "Highlights2012": -42,
            "Shadows2012": 29,
            "Whites2012": 11,
            "Blacks2012": -20,
        }
    else:
        yield {"Highlights2012": -100, "Shadows2012": 100}
        yield {"Highlights2012": 100, "Shadows2012": -100}
        yield {"Highlights2012": -50, "Shadows2012": -50}
    for a in [27, -35] if test else [-55, 33]:
        yield {
            "RedHue": -25,
            "BlueSaturation": a,
            "Saturation": 14,
            "Vibrance": -36,
            "LuminanceAdjustmentBlue": a,
            "HueAdjustmentBlue": -20,
            "SaturationAdjustmentOrange": 30,
            "SplitToningShadowHue": 23,
            "SplitToningShadowSaturation": 31,
            "ColorGradeHighlightLum": -17,
            "ColorGradeMidtoneHue": 250,
            "ColorGradeMidtoneSat": 21,
            "SplitToningBalance": a,
        }


def build():
    rows = []
    for i, option in enumerate(OPTIONS):
        source = "meter-" + str(i)
        test = i >= len(TRAIN)
        split = "validation" if test else "calibration"
        for p in [{}, *edits(option[2], test)]:
            key = (
                "fm-"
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
        (ref / "generators/chart-suite.swift").write_text(prefix + (HERE / "Meter.swiftpart").read_text())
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
