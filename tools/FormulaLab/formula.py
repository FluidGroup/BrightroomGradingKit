"""Compose the experimental operators on straight-alpha-free, linear P3 images.

Use an authored parameter dictionary (changes from the study neutral), not the
entire contents of an XMP packet. Unknown controls must fail visibly.
"""

import itertools

import numpy as np

from balance import adapt_scene, balance
from clarity import clarity
from common import chord, substep, transform
from dehaze import dehaze
from grading import grading, wheels
from intensity import saturation
from light import response as light
from mixer import BANDS, mix
from points import points
from texture import texture
from tone import contrast, exposure, parametric, pivot, point_curve, scene
from vignette import vignette


def fields(prefix, suffixes):
    return {prefix + name for name in suffixes.split()}


PRIMARY = {c + k for c in ("Red", "Green", "Blue") for k in ("Hue", "Saturation")}
BALANCE = {"WhiteBalance", "IncrementalTemperature", "IncrementalTint", "ShadowTint"} | PRIMARY
BASIC = fields("", "Exposure2012 Contrast2012 Highlights2012 Shadows2012 Whites2012 Blacks2012")
PARAMETRIC = fields("Parametric", "Shadows Darks Lights Highlights")
CURVES = {"ToneCurvePV2012"} | fields("ToneCurvePV2012", "Red Green Blue")
MIXER = {k + "Adjustment" + b for b in BANDS for k in ("Hue", "Saturation", "Luminance")}
TINT = fields("SplitToning", "ShadowSaturation HighlightSaturation") | fields(
    "ColorGrade", "MidtoneSat GlobalSat"
)
WHEELS = TINT | fields("ColorGrade", "ShadowLum MidtoneLum HighlightLum GlobalLum")
HUES = fields("SplitToning", "ShadowHue HighlightHue") | fields("ColorGrade", "MidtoneHue GlobalHue")
FRAME = fields("PostCropVignette", "Amount Style HighlightContrast Midpoint Roundness Feather")
GRAIN = fields("Grain", "Amount Size Frequency")
SWITCHES = {"ToneCurveName2012", "WhiteBalance"}
CONTROLS = (
    BALANCE
    | BASIC
    | PARAMETRIC
    | fields("Parametric", "ShadowSplit MidtoneSplit HighlightSplit")
    | CURVES
    | SWITCHES
    | {"CurveRefineSaturation"}
    | MIXER
    | WHEELS
    | HUES
    | FRAME
    | GRAIN
    | {
        "Texture",
        "Dehaze",
        "Clarity2012",
        "Saturation",
        "Vibrance",
        "SplitToningBalance",
        "ColorGradeBlending",
    }
)


def identity_curve(points):
    # An authored linear curve is still neutral. Validate all of its points
    # before bypassing, including endpoints and the direction of the knots.
    rows = [tuple(float(z) for z in item.split(",")) for item in points]
    return (
        all(len(row) == 2 and row[0] == row[1] for row in rows)
        and rows[0][0] == 0
        and rows[-1][0] == 255
        and all(a[0] < b[0] for a, b in itertools.pairwise(rows))
    )


def validate(p):
    missing = p.keys() - CONTROLS
    if missing:
        raise ValueError(f"Unsupported fields {sorted(missing)}")
    if p.get("WhiteBalance", "Custom") != "Custom" or p.get("ToneCurveName2012", "Custom") != "Custom":
        raise ValueError("Only Custom control values are measured")
    if "CurveRefineSaturation" in p and "ToneCurvePV2012" not in p:
        raise ValueError("Refinement requires an active master curve")
    if any(k.endswith("Split") for k in p):
        a, b, c = [
            p.get("Parametric" + k + "Split", v)
            for k, v in [("Shadow", 25), ("Midtone", 50), ("Highlight", 75)]
        ]
        if (
            not all(isinstance(v, (int, float, np.integer, np.floating)) for v in (a, b, c))
            or not 0 < a < b < c < 100
        ):
            raise ValueError("Parametric splits must increase in (0,100)")
    for k, v in p.items():
        if k in SWITCHES:
            continue
        if k in CURVES:
            if not isinstance(v, (list, tuple)) or len(v) < 2 or not all(isinstance(pair, str) for pair in v):
                raise ValueError(f"Invalid {k} points")
            continue
        if (
            isinstance(v, bool)
            or not isinstance(v, (int, float, np.integer, np.floating))
            or not -100 <= v <= 360
        ):
            raise ValueError(f"Invalid {k} = {v}")
        if k == "Exposure2012":
            lower, upper = -5, 5
        elif k in HUES:
            lower, upper = 0, 360
        elif k == "PostCropVignetteStyle":
            if v not in (1, 2, 3):
                raise ValueError(f"Invalid style {v}")
            continue
        elif k in GRAIN | TINT | {
            "CurveRefineSaturation",
            "ColorGradeBlending",
            "PostCropVignetteHighlightContrast",
            "PostCropVignetteFeather",
            "PostCropVignetteMidpoint",
        } or k.endswith("Split"):
            lower, upper = 0, 100
        else:
            lower, upper = -100, 100
        if not lower <= v <= upper:
            raise ValueError(f"Invalid {k} = {v}")
    if p.get("PostCropVignetteHighlightContrast", 0) and p.get("PostCropVignetteStyle") == 3:
        raise ValueError("Inactive Highlights control in Paint Overlay")


def level(p, keys):
    return max((abs(float(p[k])) for k in p.keys() & keys), default=0.0)


def basic(src, p):
    amount = p.get("Contrast2012", 0)
    exponent = pivot(src) if amount else None
    result = light(src, p.get("Highlights2012", 0) / 100, p.get("Shadows2012", 0) / 100)
    result = substep(src, result, level(p, {"Highlights2012", "Shadows2012"}))
    ev = p.get("Exposure2012", 0)
    result = substep(result, exposure(result, ev), abs(ev) * 100)
    result = substep(result, points(result, p), level(p, {"Whites2012", "Blacks2012"}))
    return contrast(result, amount, exponent)


def apply(rgb, p, *, seed=1234):
    src = np.asarray(rgb)
    if (
        src.ndim != 3
        or src.shape[2] != 3
        or not src.size
        or src.dtype not in (np.float32, np.float64)
        or not np.all(np.isfinite(src))
    ):
        raise ValueError("Expected a finite H×W×3 float32 or float64 image")
    validate(p)

    def active(keys):
        return any(p.get(k, 0) for k in keys)

    # Never force display clipping between adjacent scene-space operators.
    prep = PRIMARY | {"IncrementalTemperature", "IncrementalTint"}
    prepare = active(prep)
    change = active({"Vibrance", "Saturation"})
    hsl = active(MIXER)
    if active(BASIC | PARAMETRIC | {"Clarity2012", "Dehaze", "Texture"}):
        if prepare:
            src = substep(src, balance(src, p), level(p, prep))
            prepare = False
        src = basic(src, p)
        for key, op in [("Texture", texture), ("Clarity2012", clarity), ("Dehaze", dehaze)]:
            amount = p.get(key, 0)
            src = substep(src, op(src, amount), abs(amount))
        src = parametric(src, p)

    grade = active(WHEELS)
    curve = any(not identity_curve(p[k]) for k in p.keys() & CURVES)

    def color(x):
        s = chord(x, scene())
        if prepare:
            s = adapt_scene(s, p)
        if p.get("Saturation", 0):
            s = saturation(s, p["Saturation"] / 100.0)
        if hsl or p.get("Vibrance", 0):
            s = mix(s, p)
        y = chord(s, scene().display)
        drivers = MIXER | {"Vibrance", "Saturation"}
        y = substep(x, y, level(p, drivers | prep if prepare else drivers))
        return wheels(y, p) if grade and not curve else y

    if prepare or change or hsl:
        src = transform(src, color)
        if not curve:
            grade = False
    if curve:
        src = point_curve(src, p)
    if grade:
        src = grading(src, p)
    src = substep(src, vignette(src, p), abs(p.get("PostCropVignetteAmount", 0)))
    if p.get("GrainAmount", 0):
        from grain import grain

        src = substep(src, grain(src, p, seed), p["GrainAmount"])
    return src
