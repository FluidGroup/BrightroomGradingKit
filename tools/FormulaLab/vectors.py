"""Reproducible stress cases, including translucent and extended-range pixels."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from common import chord, romm, unit
from corpus import ROOT, check
from formula import HUES, MIXER, PRIMARY, TINT, WHEELS, apply
from meter import stops
from prepared import prepare_pass
from tone import scene


def parameters(rng):
    yield {}
    yield {"Saturation": 0, "Vibrance": 0, "ColorGradeBlending": 80, "ShadowTint": -75}
    yield {"RedHue": 0.001}
    yield {"HueAdjustmentBlue": -0.3, "ColorGradeMidtoneSat": 87}
    yield {"Vibrance": -0.01, "Saturation": 0.5}
    yield {"Saturation": 0.0001, "ShadowTint": 25}
    for s in (-100, 100):
        yield {"Saturation": s}
        yield {"Vibrance": s}
        yield {"HueAdjustmentBlue": s, "LuminanceAdjustmentYellow": s, "SaturationAdjustmentRed": -s}
        yield {
            "SplitToningBalance": s,
            "ColorGradeBlending": max(0, s),
            "ColorGradeShadowLum": s,
            "SplitToningHighlightHue": 183,
            "SplitToningHighlightSaturation": 100,
            "ColorGradeHighlightLum": -s,
        }
    for _ in range(32):
        p = {}
        for k in sorted(
            PRIMARY
            | MIXER
            | WHEELS
            | HUES
            | {"Saturation", "Vibrance", "ColorGradeBlending", "SplitToningBalance"}
        ):
            start, stop = (
                (0, 360) if k in HUES else (0, 101) if k in TINT or k == "ColorGradeBlending" else (-100, 101)
            )
            p[k] = int(rng.integers(start, stop))
        yield p
    for w, b in [(0, 0), (-0.1, 0.2), (100, -100), (25, 50), (75, -40), (-90, 35), (-100, 100)]:
        yield {"Whites2012": w, "Blacks2012": b}
    for _ in range(12):
        yield {"Whites2012": float(rng.uniform(-100, 100)), "Blacks2012": float(rng.uniform(-100, 100))}

    for ev in (-5, -3.5, -1.1, -1, -0.5, -0.01, -0.0001, 0.0001, 0.01, 0.75, 1.1, 2.0, 2.5, 4, 5):
        yield {"Exposure2012": ev}
    for t, v in [(1, 0), (0, 1), (0, -1), (100, -100), (-100, 100), (80, 20), (-67, -20), (0.001, -0.005)]:
        yield {"IncrementalTemperature": t, "IncrementalTint": v}
    yield {"IncrementalTemperature": -31, "IncrementalTint": 17, "RedHue": 80, "GreenSaturation": -35}
    for c in [-100, -10, -0.05, 0.05, 80, 100]:
        yield {"Contrast2012": c}
        yield {
            "ParametricShadows": c,
            "ParametricDarks": -c,
            "ParametricLights": c,
            "ParametricHighlights": -c,
            "ParametricShadowSplit": 14,
            "ParametricMidtoneSplit": 52,
            "ParametricHighlightSplit": 84,
        }
    for style in [1, 2, 3]:
        for a, r in [(-100, -100), (-50, -47), (-99, 0), (95, 80)]:
            yield {
                "PostCropVignetteAmount": a,
                "PostCropVignetteStyle": style,
                "PostCropVignetteRoundness": r,
                "PostCropVignetteFeather": 0 if r < 0 else 65,
            }


def stress(library):
    rng = np.random.default_rng(3410)
    h, w = 96, 256
    pixels = rng.uniform(-0.1, 1.2, (h, w, 3)).astype("<f4")
    pixels[:8] = np.linspace(0, 1, w, dtype="<f4")[None, :, None]
    pixels[8:16] = np.roll(pixels[:8], 1, axis=1)
    pixels[8:16, :, 1] += 2**-23
    pixels[16:20] = np.array([[0, 1, 0], [1, 0, 1], [0, 0, 1], [1, 1, 0]], np.float32)[:, None, :]
    alpha = np.broadcast_to(
        np.resize(np.array([0, 0.001, 0.01, 0.25, 0.5, 0.9, 1, 1], "<f4"), (h, 1, 1)), (h, w, 1)
    )
    premult = np.concatenate([pixels * alpha, alpha], axis=-1)
    params = list(parameters(rng))
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        premult.tofile(folder / "input.f32")
        (folder / "params.json").write_text(
            json.dumps(
                {
                    "width": w,
                    "height": h,
                    "values": params,
                    "passes": [prepare_pass(pixels, p) for p in params],
                    "headroom": stops(chord(unit(romm(pixels)), scene())),
                }
            )
        )
        executable = ROOT / ".build/release/formula-metal"
        subprocess.run([executable, "vectors", folder, library], check=True)
        errors = []
        for i, p in enumerate(params):
            x = apply(pixels, p) * alpha
            y = np.fromfile(folder / (str(i) + ".f32"), dtype="<f4").reshape(h, w, 4)
            check(np.isfinite(y).all() and np.array_equal(y[..., 3:], alpha), i)
            if i < 2 or not any(p.values()):
                check(np.array_equal(y, premult), "Neutral must be exact")
            error = abs(x - y[..., :3]).max(-1)
            j = np.unravel_index(error.argmax(), error.shape)
            if error[j] > 0.0001:
                print(i, p, error[j], tuple(map(int, j)), pixels[j], x[j], y[j])
            errors.append(error)
        d = np.stack(errors)
        print(len(params), "cases. Mean, p99, worst", d.mean(), np.quantile(d, 0.99), d.max())
        check(d.max() < 0.001, "Metal stress error")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("library", type=Path)
    stress(ap.parse_args().library)
