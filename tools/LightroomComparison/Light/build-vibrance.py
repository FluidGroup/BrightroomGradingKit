"""Build the Vibrance atlas from the registered Lightroom Classic SDR calibration split."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

import numpy as np
from scipy.interpolate import PchipInterpolator


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="GradingKit corpus root")
    parser.add_argument("output", type=Path, help="new uncompressed atlas")
    args = parser.parse_args()
    study = args.root / "studies/gk3-sdr"
    cases = json.loads((study / "cases.json").read_text())["cases"]
    references = {r["id"]: r for r in json.loads((study / "references.json").read_text())["references"]}
    audits = json.loads((study / "case-audit.json").read_text())
    fit = [c for c in cases if c["group"] == "Vibrance" and c["sourceID"] == "rgb-fit"
           and c["role"] == "calibration"]
    amounts = sorted(c["parameters"]["Vibrance"] for c in fit)
    if amounts != [-100, -75, -50, -25, 25, 50, 75, 100] or len({c["parentID"] for c in fit}) != 1:
        raise ValueError("Expected the eight signed strengths with one common neutral export")

    def reference(case_id):
        ref = references[case_id]
        path = args.root / ref["reference"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != ref["referenceSHA256"]:
            raise ValueError(f"Reference hash mismatch for {case_id}")
        return path

    parent = next(c for c in cases if c["id"] == fit[0]["parentID"])
    if parent["parameters"] or any(c["inputSHA256"] != parent["inputSHA256"] for c in fit):
        raise ValueError("Neutral must be an unadjusted export of the same input")
    images = {0: reference(parent["id"])}
    for case in fit:
        audit = audits[case["id"]]
        if audit["status"] != "authored-target-confirmed" or audit["inactiveRequestedControls"]:
            raise ValueError(f"Unconfirmed Vibrance capture {case['id']}")
        images[case["parameters"]["Vibrance"]] = reference(case["id"])

    dimension = 32
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "decoded"
        decoder = Path(__file__).with_name("decode.swift")
        subprocess.run(["xcrun", "swift", str(decoder), str(output), *map(str, images.values())], check=True)

        def nodes(amount):
            # 4 identical pixels per patch. R varies fastest, then G, then B.
            pixels = np.fromfile(output / (images[amount].stem + ".rgba32f"), dtype="<f4")
            return pixels.reshape(256, 1024, 4)[:128, 1::4, :3].reshape(dimension ** 3, 3)

        strengths = np.array(sorted(images)) / 100
        neutral = nodes(0)
        values = np.stack([nodes(amount) - neutral for amount in sorted(images)])
    diagonal_step = 1 + dimension + dimension ** 2
    values[:, ::diagonal_step, :] = 0  # keep the achromatic axis exact
    slopes = PchipInterpolator(strengths, values, axis=0).derivative()(strengths)

    atlas = np.ones((dimension ** 2, 2 * len(strengths) * dimension, 4), dtype="<f2")
    for knot in range(len(strengths)):
        for offset, samples in enumerate((values[knot], slopes[knot])):
            column = (2 * knot + offset) * dimension
            atlas[:, column:column + dimension, :3] = samples.reshape(-1, dimension, 3)[::-1]
    if not np.isfinite(atlas).all():
        raise ValueError("Nonfinite calibration")
    with args.output.open("xb") as stream:
        stream.write(b"BRVIB001" + struct.pack("<II", dimension, len(strengths)))
        stream.write(atlas.tobytes())


if __name__ == "__main__":
    main()
