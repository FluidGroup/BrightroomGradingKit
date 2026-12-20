"""Small, image-independent-size inputs to the additional Metal parity probes.

The Python runner supplies coefficients per setting and, for exposure and
contrast, a single photograph statistic. No Lightroom output is used here.
"""

import numpy as np

from balance import adaptation
from common import decode, romm, unit
from exposure import parameters
from tone import exposure_lift, exposure_scene, pivot, primary_matrix, slopes


def shoulder(ev):
    """Full two-stop passes, final width, and centered power coefficients."""
    order = max(0, int(np.ceil(ev / 2)) - 1)
    q = min(1.0, -ev) if ev < 0 else ev - order * 2
    c = parameters(float(q))[0]
    return [[ev, order, 2 + q, 0], *np.pad(c, (0, 12 - len(c))).reshape(3, 4).tolist()]


def prepare_pass(rgb, p):
    def pack(name, rows):
        out = np.asarray(rows, float)
        if out.ndim != 2 or out.shape[1] != 4 or not np.isfinite(out).all():
            raise ValueError(name)
        return {"name": name, "parameters": out.tolist()}

    if "Exposure2012" in p:
        ev = p["Exposure2012"]
        lift = exposure_lift(exposure_scene(unit(romm(rgb)), ev), ev) if ev > 0 else 0
        return pack("exposure", [[ev, lift, min(1, abs(ev) * 100), 0], *shoulder(ev - lift)])
    if "IncrementalTemperature" in p or "IncrementalTint" in p:
        t, v = p.get("IncrementalTemperature", 0), p.get("IncrementalTint", 0)
        if t == v == 0:
            raise ValueError("Use the color pass for neutral balance")
        m, ev, gains = adaptation(t / 100, v / 100)
        matrix = primary_matrix(p) @ m * 2**-ev / gains
        strength = min(1, max(abs(v) for k, v in p.items() if k not in {"WhiteBalance", "ShadowTint"}))
        return pack(
            "balance", [*np.column_stack([matrix, gains]), [*np.argsort(gains), strength], *shoulder(ev)]
        )
    if "Contrast2012" in p:
        amount = p["Contrast2012"]
        strength = 0.0076 * amount if amount > 0 else 2 ** (amount / 100) - 1
        return pack("contrast", [[strength, pivot(rgb), 0, 0]])
    if any(k.startswith("Parametric") for k in p):
        a, b, c, d = (p.get("Parametric" + k, 0) for k in ("Shadows", "Darks", "Lights", "Highlights"))
        splits = [
            decode(p.get("Parametric" + k + "Split", v) / 100)
            for k, v in [("Shadow", 25), ("Midtone", 50), ("Highlight", 75)]
        ]
        return pack("parametric", [[*splits, 0], [*slopes(a), *-slopes(-d)], [*slopes(b), *-slopes(-c)]])
    if "PostCropVignetteAmount" in p:
        a = p["PostCropVignetteAmount"] / 100
        style = p.get("PostCropVignetteStyle", 1)
        r = p.get("PostCropVignetteRoundness", 0) / 100
        f = p.get("PostCropVignetteFeather", 50) / 100
        m = p.get("PostCropVignetteMidpoint", 50) / 100
        k = m - 0.5
        b = (np.sqrt(0.5) + 0.45478 * k + 0.12994 * k * k) ** 2
        keep = p.get("PostCropVignetteHighlightContrast", 0) / 100
        return pack(
            "vignette", [[a, style, r, keep], [b, ((8 + 4 * f) / (1 + 11 * f)) ** 2, 1 + 4 * m, decode(f)]]
        )
    return None
