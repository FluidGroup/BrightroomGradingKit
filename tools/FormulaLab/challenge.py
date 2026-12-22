"""Optional additional synthetic Lightroom probes in a separate, disposable corpus."""

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

from corpus import HERE, ROOT, check

sys.path.insert(0, str(ROOT / "scripts"))
import acquire

LEVELS = [0.01, 0.04, 0.08, 0.12, 0.20, 0.28, 0.35, 0.42, 0.50, 0.58, 0.65, 0.72, 0.8, 0.88, 0.96, 1.0]
FIELDS = (
    [(l, 0, 0, 0, 0) for l in LEVELS]
    + [
        (0.1, 0.95, w, 0, 0)
        for w in [0.002, 0.005, 0.01, 0.02, 0.04, 0.08, 0.15, 0.25, 0.4, 0.5, 0.6, 0.75, 0.9]
    ]
    + [
        (a, b, w, 0, 0)
        for a, b in [(0.1, 0.5), (0.1, 0.7), (0.4, 0.7), (0.4, 0.95)]
        for w in [0.02, 0.15, 0.5, 0.8]
    ]
    + [(0.1, 0.95, w, orientation, 0) for w in [0.02, 0.15, 0.5] for orientation in [1, 2]]
    + [(l, 0, 0, 0, j) for l in [0.4, 0.8] for j in (1, 2, 3, 4)]
    + [(0.0, 1.0, w, 0, 5) for w in [0.25, 0.5, 1, 2, 4]]
)
NEW_FIELDS = (
    [(l, 0, 0, 0, 0) for l in [0.165, 0.32, 0.62, 0.835]]
    + [(0.21, 0.85, w, 1, 0) for w in [0.005, 0.04, 0.1, 0.28, 0.6]]
    + [(0.05, 0.87, w, 0, 5) for w in [0.68, 1.42, 3.18]]
    + [(0.73, 0, 0, 0, j) for j in [1, 2, 3, 4]]
)


def colors(test):
    for a in [-64, -14, 37, 88] if test else [-80, -25, 10, 55, 100]:
        yield {"Vibrance": a, "Saturation": round(-0.53 * a)}
        yield {"Vibrance": a, "Saturation": round(0.87 * a)}
        yield {"WhiteBalance": "Custom", "IncrementalTemperature": a, "IncrementalTint": round(-0.6 * a)}
        yield {"WhiteBalance": "Custom", "IncrementalTemperature": round(0.75 * a), "IncrementalTint": a}
        yield {
            "HueAdjustmentRed": a,
            "HueAdjustmentYellow": -a,
            "SaturationAdjustmentOrange": round(0.57 * a),
            "LuminanceAdjustmentMagenta": -a,
            "LuminanceAdjustmentOrange": round(0.31 * a),
        }
        yield {
            "HueAdjustmentGreen": a,
            "HueAdjustmentAqua": round(0.4 * a),
            "HueAdjustmentBlue": -a,
            "SaturationAdjustmentBlue": -a,
            "SaturationAdjustmentPurple": a,
            "LuminanceAdjustmentAqua": a,
        }
        yield {
            "ColorGradeBlending": abs(a),
            "SplitToningBalance": a,
            "SplitToningShadowHue": 207,
            "SplitToningShadowSaturation": 37,
            "ColorGradeShadowLum": round(-a * 0.45),
            "SplitToningHighlightHue": 46,
            "SplitToningHighlightSaturation": 39,
            "ColorGradeHighlightLum": round(0.42 * a),
        }
        yield {
            "ColorGradeBlending": abs(a),
            "SplitToningBalance": -a,
            "ColorGradeMidtoneHue": 82,
            "ColorGradeMidtoneSat": 37,
            "ColorGradeMidtoneLum": round(0.61 * a),
            "SplitToningHighlightHue": 21,
            "SplitToningHighlightSaturation": 34,
            "ColorGradeGlobalHue": 282,
            "ColorGradeGlobalSat": 27,
            "ColorGradeGlobalLum": round(-a * 0.62),
        }
    for ev in (
        [-3.35, -1.43, -0.65, -0.16, 0.23, 0.69, 1.49, 3.25]
        if test
        else [-4, -3, -1.75, -1.25, -0.75, -0.25, -0.1, 0.11, 0.25, 0.75, 1.25, 1.75, 3, 4]
    ):
        yield {"Exposure2012": ev}
    for a in (
        [-92, -69, -38, -14, 11, 36, 61, 93]
        if test
        else [
            -100,
            -95,
            -85,
            -75,
            -65,
            -55,
            -45,
            -35,
            -25,
            -20,
            -15,
            -10,
            -5,
            -2,
            2,
            5,
            10,
            15,
            20,
            25,
            35,
            45,
            55,
            65,
            75,
            85,
            95,
            100,
        ]
    ):
        yield {"Whites2012": a}
        yield {"Blacks2012": a}
    for a in [-58, 27] if test else [-77, -42, 13, 66]:
        yield {"Blacks2012": a, "Whites2012": -a}
        yield {
            "Exposure2012": 0.32,
            "Contrast2012": a,
            "Highlights2012": -39,
            "Shadows2012": 27,
            "Blacks2012": 12,
            "Whites2012": -22,
        }
        yield {
            "RedHue": a,
            "GreenSaturation": -a,
            "BlueHue": -21,
            "Saturation": 15,
            "Vibrance": -28,
            "HueAdjustmentBlue": 25,
            "ColorGradeGlobalHue": 71,
            "ColorGradeGlobalSat": 20,
        }


def plan(smoke=False):
    rows = []

    def add(source, test, params):
        split = "validation" if test else "calibration"
        parent = None
        for p in [{}, *params]:
            raw = json.dumps([source, p], sort_keys=True).encode()
            key = "fl-" + source + "-" + hashlib.sha256(raw).hexdigest()[:12]
            rows.append(
                {
                    "id": key,
                    "sourceID": source,
                    "kind": "chart",
                    "group": "probe" if p else "neutral",
                    "parameters": p,
                    "role": split if p else "control",
                    "split": split,
                    "parentID": parent,
                    "repeat": 0,
                }
            )
            parent = parent or key

    if smoke:
        add(
            "arc",
            False,
            [
                {"Whites2012": 33},
                {"Blacks2012": -47},
                {"Exposure2012": -0.48},
                {"Saturation": 31, "Vibrance": -63},
                {"ColorGradeMidtoneHue": 53, "ColorGradeMidtoneSat": 25},
            ],
        )
        add("steps-0", False, [{"Texture": 53}])
    else:
        add("arc", False, colors(False))
        add("check", True, colors(True))
        for i in range(len(FIELDS) + len(NEW_FIELDS)):
            test = i >= len(FIELDS)
            levels = (
                [19, 54, 91]
                if test
                else ([15, 25, 40, 50, 75, 90, 100] if i in [1, 5, 8, 12, 15, 22, 61] else [50, 100])
            )
            add("field-" + str(i), test, [{"Whites2012": a} for a in levels])
        for i in range(3):
            for src in ("waves-", "steps-"):
                add(
                    src + str(i),
                    i == 2,
                    [
                        {k: a}
                        for k in ("Clarity2012", "Dehaze", "Texture", "Highlights2012", "Shadows2012")
                        for a in ([-73, 36] if i == 2 else [-100, -50, 50, 100])
                    ],
                )
    check(len({c["id"] for c in rows}) == len(rows), "Duplicate condition")
    return {"edition": "formula-smoke" if smoke else "formula", "cases": rows}


def field_plan():
    rows = []

    def add(source, test, params):
        split = "validation" if test else "calibration"
        parent = None
        for p in [{}, *params]:
            raw = json.dumps([source, p], sort_keys=True).encode()
            key = "ff-" + source + "-" + hashlib.sha256(raw).hexdigest()[:12]
            rows.append(
                {
                    "id": key,
                    "sourceID": source,
                    "kind": "chart",
                    "group": "field" if p else "neutral",
                    "parameters": p,
                    "role": split if p else "control",
                    "split": split,
                    "parentID": parent,
                    "repeat": 0,
                }
            )
            parent = parent or key

    def frames(test):
        def frame(style, a, **p):
            return {"PostCropVignette" + k: v for k, v in dict(Style=style, Amount=a, **p).items()}

        for style in (1, 2, 3):
            for a in [-91, -34, 61] if test else [-100, -85, -70, -50, -30, -10, 50, 100]:
                yield frame(style, a)
            if style != 3:
                for amount in [67] if test else [25, 50, 75, 100]:
                    yield frame(style, -63, HighlightContrast=amount)
            if test:
                yield frame(style, -82, Midpoint=33, Feather=73, Roundness=-61)
                yield frame(style, 75, Midpoint=67, Feather=28, Roundness=53)
        if not test:
            for key, levels in [
                ("Midpoint", [0, 5, 15, 25, 35, 65, 75, 85, 95, 100]),
                ("Feather", [5, 10, 15, 20, 25, 35, 45, 65, 75, 85, 95]),
                ("Roundness", [-100, -95, -85, -73, -60, -50, -40, -25, -10, 25, 50, 100]),
            ]:
                for level in levels:
                    yield frame(3, -50, **{key: level})

    for name, test in [("arc", False), ("check", True)]:
        add(name, test, frames(test))
    sections = [
        0,
        2,
        4,
        6,
        8,
        10,
        12,
        14,
        15,
        16,
        20,
        22,
        25,
        27,
        30,
        35,
        40,
        45,
        49,
        53,
        55,
        58,
        59,
        61,
        63,
        65,
        69,
        72,
        75,
        79,
    ]
    for i in sections:
        test = i >= len(FIELDS)
        h, s = (-73, 42) if test else (-100, 100)
        params = [
            {"Highlights2012": h},
            {"Shadows2012": -s},
            {"Highlights2012": h, "Shadows2012": s},
            {"Highlights2012": -h, "Shadows2012": s},
            {"Clarity2012": s},
            {"Dehaze": s},
            {"Dehaze": -s},
        ]
        add("field-" + str(i), test, params)
    check(len({c["id"] for c in rows}) == len(rows), "Duplicate condition")
    return {"edition": "formula-fields", "cases": rows}


def balance_plan():
    rows = []
    for source, test in [("arc", False), ("check", True)]:
        split = "validation" if test else "calibration"
        params = [{}]

        def wb(t, v):
            return {"WhiteBalance": "Custom", "IncrementalTemperature": t, "IncrementalTint": v}

        temps = (
            [-94, -73, -56, -32, -11, 11, 39, 67, 91]
            if test
            else [
                -100,
                -90,
                -80,
                -70,
                -60,
                -50,
                -40,
                -30,
                -20,
                -10,
                0,
                10,
                20,
                30,
                40,
                50,
                60,
                70,
                80,
                90,
                100,
            ]
        )
        tints = [-71, -17, 42, 83] if test else [-100, -65, -30, 0, 30, 65, 100]
        for t in temps:
            for v in tints:
                if (t, v) != (0, 0):
                    params.append(wb(t, v))
        if not test:
            params.extend(
                wb(t, v) for t, v in [(-80, 42), (-80, 45), (-80, 51), (-80, 57), (-70, 79), (-60, 91)]
            )
        for i in [-37, 28, 61] if test else [-75, -46, -21, 15, 49, 84]:
            params.append(wb(i, -23) | {"RedHue": -24, "BlueSaturation": 29})
            params.append(
                {
                    "ColorGradeMidtoneHue": 190,
                    "ColorGradeMidtoneSat": 55,
                    "ColorGradeMidtoneLum": i,
                    "SplitToningShadowHue": 12,
                    "SplitToningShadowSaturation": 43,
                }
            )
            params.append({"SplitToningBalance": i, "ColorGradeHighlightLum": -62, "ColorGradeShadowLum": 44})
            params.append(
                {
                    "ColorGradeBlending": abs(i),
                    "ColorGradeShadowLum": i,
                    "SplitToningShadowHue": 45,
                    "SplitToningShadowSaturation": 36,
                    "ColorGradeMidtoneHue": 320,
                    "ColorGradeMidtoneSat": 15,
                }
            )
        for size in [17, 49, 83] if test else [0, 25, 50, 75, 100]:
            params.append({"GrainAmount": 50, "GrainSize": size, "GrainFrequency": 35})
        for p in params:
            raw = json.dumps([source, p], sort_keys=True).encode()
            key = "fw-" + source + "-" + hashlib.sha256(raw).hexdigest()[:12]
            if not p:
                parent = key
            rows.append(
                {
                    "id": key,
                    "sourceID": source,
                    "kind": "chart",
                    "group": "balance" if p else "neutral",
                    "parameters": p,
                    "role": split if p else "control",
                    "split": split,
                    "parentID": parent if p else None,
                    "repeat": 0,
                }
            )
    check(len({c["id"] for c in rows}) == len(rows), "Duplicate condition")
    return {"edition": "formula-balance", "cases": rows}


def setup(base):
    # Use the unchanged host acquisition and registration functions in a standalone catalog.
    for name in ("assets", "generators", "scripts", "tools", "acquisition"):
        (base / name).mkdir(parents=True, exist_ok=True)
    for name in [
        "tools/embed-inputs.swift",
        "tools/inspect.swift",
        "acquisition/neutral.xmp",
        "scripts/references.py",
    ]:
        shutil.copyfile(ROOT / name, base / name)
    plug = "acquisition/ReferenceExporter.lrplugin"
    shutil.copytree(ROOT / plug, base / plug)
    prefix = (
        (ROOT / "generators/chart-suite.swift").read_text().partition("if CommandLine.arguments.dropFirst")[0]
    )
    (base / "generators/chart-suite.swift").write_text(prefix + (HERE / "Charts.swiftpart").read_text())
    acquire.write(
        base / "catalog.json", {"assets": {}, "studies": [], "caseRegistrations": 0, "assetBytes": 0}
    )
    acquire.write(base / "fields.json", FIELDS + NEW_FIELDS)


def label(base, edition):
    info = base / edition / "GradingKitCapture.lrplugin" / "Info.lua"
    title = "Brightroom " + edition
    info.write_text(
        info.read_text()
        .replace("Brightroom GradingKit Acquisition", title)
        .replace("Export prepared Brightroom references", "Export " + title)
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["prepare", "register"])
    ap.add_argument("base", type=Path)
    ap.add_argument("--catalog", type=Path)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--fields", action="store_true")
    ap.add_argument("--balance", action="store_true")
    opts = ap.parse_args()
    base = opts.base.resolve()
    ref = base / "corpus"
    if opts.action == "prepare" and not ref.exists():
        setup(ref)
    check(
        acquire.read(ref / "fields.json") == [list(f) for f in FIELDS + NEW_FIELDS],
        "Changed chart definitions",
    )
    acquire.ROOT = ref
    make_plan = field_plan if opts.fields else lambda: plan(opts.smoke)
    if opts.balance:
        make_plan = balance_plan
    edition = make_plan()["edition"]
    acquire.CHART_STUDIES[edition] = (str(ref / "fields.json"), make_plan)
    if opts.action == "prepare":
        acquire.prepare(base / edition, opts.catalog, edition)
        label(base, edition)
    else:
        acquire.register(base / edition, edition)


if __name__ == "__main__":
    main()
