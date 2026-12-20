"""Rebuild the fitted coefficients in isolation. Never overwrite the reference set."""

import argparse
import importlib
import json
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np

import common
from corpus import check


def distance(a, b):
    if isinstance(a, dict):
        check(a.keys() == b.keys(), "Changed coefficient names")
        return max(distance(a[k], b[k]) for k in a)
    x, y = np.asarray(a), np.asarray(b)
    check(x.shape == y.shape, "Changed coefficient shape")
    return float(np.max(np.abs(x - y)))


def run(destination, source=None):
    original = common.COEFFICIENTS
    destination.mkdir(parents=True, exist_ok=False)
    expected = [
        "scene",
        "balance",
        "exposure",
        "points",
        "meter",
        "light",
        "clarity",
        "dehaze",
        "texture",
        "grain",
    ]
    if source is not None:
        expected.append("raw")
    try:
        common.COEFFICIENTS = destination
        errors = {}
        for name in expected:
            model = importlib.import_module("fit_" + name)
            with (destination / (name + ".log")).open("w") as trace, redirect_stdout(trace):
                if name == "raw":
                    common.save(
                        name, {k: model.fit(y, 8 if k == "default" else 6) for k, y in model.read(source)}
                    )
                else:
                    model.fit()
            actual = common.coefficients(name)
            goal = json.loads((original / (name + ".json")).read_text())
            errors[name] = distance(actual, goal)
            print(name, errors[name], flush=True)
        check(
            max(errors.values()) < 1e-6, "Coefficients differ. Check the chart manifests, BLAS and fit logs."
        )
    finally:
        common.COEFFICIENTS = original


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--raw-source", type=Path)
    options = parser.parse_args()
    run(options.destination, options.raw_source)
