"""Compress the existing primary calibration. Do not open any validation output."""

import re

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import least_squares

from common import save
from corpus import ROOT
from scene import Scene


def fit():
    source = ROOT / "Sources/BrightroomGradingKit/Calibration/PrimaryToneSamples.swift"
    s = np.array([float(z) for z in re.findall(r"\d+\.\d{8}", source.read_text())])
    x = 0.5 - 0.5 * np.cos(np.pi * np.arange(257) / 256)
    assert len(x) == len(s) and s[0] == 0 and s[-1] == 1
    knots = np.array([0, 0.0025, 0.01, 0.022, 0.048, 0.115, 0.225, 0.35, 0.55, 0.74, 0.9, 0.983, 1.0])
    spline = PchipInterpolator(x, s)
    start = np.log(np.r_[np.diff(spline(knots)), spline.derivative()(knots)])
    start[len(knots) - 1] = np.log(1.22)

    def unpack(p):
        v = np.r_[0.0, np.exp(p[: len(knots) - 1]).cumsum()]
        return {"x": knots.tolist(), "y": (v / v[-1]).tolist(), "slope": np.exp(p[len(knots) - 1 :]).tolist()}

    def err(p):
        curve = Scene(unpack(p))
        return np.r_[(curve(x) - s) / (s + 0.003), (curve.display(s) - x) / (x + 0.008), (p - start) * 0.001]

    result = least_squares(err, start, max_nfev=200)
    print("max scene deviation", abs(Scene(unpack(result.x))(x) - s).max())
    save("scene", unpack(result.x))


if __name__ == "__main__":
    fit()
