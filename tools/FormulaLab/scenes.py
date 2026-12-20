"""Generate a second study with varying resolutions and held-out scene geometry."""

import argparse
import hashlib
import json
from pathlib import Path

from challenge import acquire, label, setup
from corpus import HERE, ROOT, check

GRAIN = [
    [320, 256],
    [640, 320],
    [640, 640],
    [1152, 320],
    [1152, 800],
    [1792, 1200],
    [2048, 448],
    [3000, 2000],
]
GRAIN_TEST = [[880, 448], [1440, 1080], [2336, 1568]]
SPOT = [
    [level, 0, 0, 0, 384, 256]
    for level in [
        0.03,
        0.24,
        0.37,
        0.391,
        0.396,
        0.402,
        0.408,
        0.416,
        0.44,
        0.592,
        0.60,
        0.603,
        0.608,
        0.61,
        0.63,
        0.68,
        0.78,
        0.93,
    ]
] + [
    [a, b, w, kind, 384, 256]
    for a, b in [(0.14, 0.91), (0.33, 0.77)]
    for kind in [0, 1, 2, 3]
    for w in [0.005, 0.013, 0.025, 0.065, 0.19, 0.42]
]
SPOT_TEST = [
    [level, 0, 0, 0, 448, 256] for level in [0.095, 0.28, 0.365, 0.421, 0.49, 0.596, 0.631, 0.98]
] + [[0.26, 0.84, w, kind, 448, 256] for kind in [0, 2, 3] for w in [0.008, 0.027, 0.1, 0.23, 0.46]]
SCENE = [
    [
        384,
        256,
        i * 0.93,
        [1.0, 1.8, 0.62, 1.35, 0.81, 2.65][i % 6],
        [0.0, 0.12, 0.045, 0.24][(i // 2) % 4],
        [0.0, 0.024, 0.096, 0.24][(i // 4) % 4],
        [0.99, 0.88, 0.71, 1.0][(i // 3) % 4],
        0,
    ]
    for i in range(16)
]
SCENE_TEST = [
    [448, 320, 0.51 + i * 1.36, g, t, f, p, 1]
    for i, (g, t, f, p) in enumerate(
        [
            (1.12, 0.15, 0.015, 0.95),
            (0.52, 0, 0.21, 0.99),
            (2.13, 0.19, 0, 0.83),
            (1.75, 0.05, 0.061, 0.65),
            (0.77, 0.25, 0, 1.0),
            (2.9, 0, 0.009, 0.82),
        ]
    )
]
OPTIONS = {"grain": GRAIN + GRAIN_TEST, "spot": SPOT + SPOT_TEST, "scene": SCENE + SCENE_TEST}
EDITION = "formula-scenes"


def scene_edits(test, i):
    if test:
        for k in ["Highlights2012", "Shadows2012", "Clarity2012", "Texture", "Dehaze", "Blacks2012"]:
            for a in (-64, 47):
                yield {k: a}
        for h, s in [(-77, 44), (35, -55), (60, 41), (-65, -21), (-94, 86)]:
            yield {"Highlights2012": h, "Shadows2012": s}
        for w in (-58, 34, 82):
            yield {"Whites2012": w}
        for e in (-1.87, 0.84):
            yield {"Exposure2012": e}
        yield {"Contrast2012": 58}
        yield {"WhiteBalance": "Custom", "IncrementalTemperature": -47, "IncrementalTint": 24}
        yield {"ParametricLights": -31, "ParametricShadows": 20}
        yield {"ToneCurveName2012": "Custom", "ToneCurvePV2012": ["0, 7", "75, 63", "158, 179", "255, 246"]}
        yield {"RedHue": 31, "BlueSaturation": 42, "GreenHue": -18}
        yield {"Saturation": -45, "Vibrance": 55}
        yield {"LuminanceAdjustmentBlue": -44, "HueAdjustmentMagenta": 24, "SaturationAdjustmentOrange": 51}
        yield {
            "ColorGradeBlending": 47,
            "ColorGradeShadowLum": 22,
            "SplitToningHighlightHue": 42,
            "SplitToningHighlightSaturation": 32,
            "ColorGradeMidtoneSat": 38,
            "ColorGradeMidtoneHue": 234,
        }
        values = [(0.43, -33, -57, 24, 18, -29), (-0.62, 51, 35, -41, -30, 33)]
    else:
        for k in ["Highlights2012", "Shadows2012"]:
            for a in (-100, -50, 50, 100):
                yield {k: a}
        for h, s in [(-100, 100), (100, -100), (-50, -50), (50, 50), (-70, 30), (30, -70)]:
            yield {"Highlights2012": h, "Shadows2012": s}
        yield {"Whites2012": 100}
        if i % 2 == 0:
            for k in ["Clarity2012", "Texture", "Dehaze"]:
                for a in [-100, 100]:
                    yield {k: a}
            for e in [-2.0, 0.5, 1.0, 2.0]:
                yield {"Exposure2012": e}
            yield {"WhiteBalance": "Custom", "IncrementalTemperature": -55, "IncrementalTint": 43}
        values = [(0.5, 40, -35, 27, 25, -18), (-0.67, -40, 48, -79, -24, 20), (0.76, -42, -55, 24, -25, -17)]
        if i % 3 == 0:
            for c in [
                {"Exposure2012": 0.75},
                {"Contrast2012": -55},
                {"Highlights2012": -55, "Shadows2012": 40},
                {"Blacks2012": 24},
                {"Whites2012": -36},
            ]:
                for p in [
                    {"Exposure2012": 0.75},
                    {"Contrast2012": -55},
                    {"Whites2012": -36},
                    {"Highlights2012": -55, "Shadows2012": 40},
                    {"Blacks2012": 24},
                ]:
                    if min(c) < min(p):
                        yield c | p
    for e, c, h, s, w, b in values:
        tone = {
            "Exposure2012": e,
            "Contrast2012": c,
            "Highlights2012": h,
            "Shadows2012": s,
            "Whites2012": w,
            "Blacks2012": b,
        }
        color = {
            "RedHue": round(0.6 * c),
            "BlueSaturation": -c,
            "HueAdjustmentBlue": h,
            "LuminanceAdjustmentOrange": w,
            "SaturationAdjustmentAqua": b,
            "Vibrance": s,
            "Saturation": b,
            "ColorGradeMidtoneHue": 210,
            "ColorGradeMidtoneSat": 17,
            "SplitToningShadowHue": 35,
            "SplitToningShadowSaturation": 12,
            "ColorGradeBlending": 65,
            "SplitToningBalance": h,
        }
        yield tone
        yield color
        yield tone | color


def build():
    rows = []

    def add(source, test, edits):
        split = "validation" if test else "calibration"
        for p in [{}, *edits]:
            key = (
                "fs-"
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

    for i, (w, h) in enumerate(OPTIONS["grain"]):
        test = i >= len(GRAIN)
        if test:
            sweep = [(17, 18), (42, 70), (67, 46), (85, 89)]
        else:
            sweep = [(size, rough) for size in (0, 25, 42, 70, 100) for rough in (0, 100)]
            sweep += [(42, 70), (65, 35)]
        add(
            "noise-" + str(i),
            test,
            [{"GrainAmount": 20, "GrainSize": s, "GrainFrequency": r} for s, r in sweep],
        )
    for i, _ in enumerate(OPTIONS["spot"]):
        test = i >= len(SPOT)
        add("spot-" + str(i), test, [{"Whites2012": w} for w in ([53, 87] if test else [100])])
    for i, _ in enumerate(OPTIONS["scene"]):
        test = i >= len(SCENE)
        add("scene-" + str(i), test, scene_edits(test, i))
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
        (ref / "generators/chart-suite.swift").write_text(prefix + (HERE / "Scenes.swiftpart").read_text())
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
