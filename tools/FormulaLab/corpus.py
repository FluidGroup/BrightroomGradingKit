"""Replay only active authored chart conditions, keeping parent links and original splits."""

import hashlib
import json
import os
from collections import Counter
from functools import cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REFERENCE = Path(os.environ.get("FORMULA_CHALLENGE", ROOT)).resolve()
STUDIES = (
    (os.environ.get("CHALLENGE_STUDY", "formula"),)
    if "FORMULA_CHALLENGE" in os.environ
    else ("gk3-sdr", "gk4-curves-primaries", "gk5-contrast", "gk5-contrast-meter", "gk6-light")
)
CACHE = Path(os.environ.get("LAB", ROOT / ".tmp" / "formula-lab")).resolve()


def check(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def family(p):
    if not p:
        return "Neutral"
    if "Exposure2012" in p and any(key.startswith("ColorGrade") for key in p):
        return "Stack"
    if "PostCropVignetteAmount" in p:
        return "Vignette"
    if "GrainAmount" in p:
        return "Grain"
    if "IncrementalTemperature" in p or "IncrementalTint" in p:
        return "WBPrimaries" if "RedHue" in p else "WhiteBalance"
    if any(k.startswith("ToneCurve") for k in p):
        return "PointCurve"
    if any(k.startswith(("SplitToning", "ColorGrade")) for k in p):
        return "CombinedColor" if any("Adjustment" in k for k in p) else "ColorGrading"
    if any("Adjustment" in k for k in p):
        return "ColorMixer"
    if p.keys() == {"ShadowTint"}:
        return "ShadowTint"
    prim = any(k.startswith(("Red", "Green", "Blue", "ShadowTint")) for k in p)
    if any(k.startswith("Parametric") for k in p):
        return "PrimariesCurve" if prim else "ParametricCurve"
    if prim:
        return "Calibration"
    if p.keys() == {"Whites2012", "Blacks2012"}:
        return "WhitesBlacks"
    if len(p) == 1:
        return next(iter(p)).removesuffix("2012")
    if p.keys() == {"Vibrance", "Saturation"}:
        return "SaturationVibrance"
    if p.keys() == {"Highlights2012", "Shadows2012"}:
        return "HighlightsShadows"
    if p.keys() <= {
        "Exposure2012",
        "Contrast2012",
        "Highlights2012",
        "Shadows2012",
        "Whites2012",
        "Blacks2012",
    }:
        return "CombinedTone"
    raise ValueError(p)


@cache
def manifest():
    records = []
    for study in STUDIES:
        directory = REFERENCE / "studies" / study

        def read(name, directory=directory):
            return json.loads((directory / (name + ".json")).read_text())

        cases = {c["id"]: c for c in read("cases")["cases"]}
        refs = {r["id"]: r for r in read("references")["references"]}
        audit = read("case-audit")
        check(cases.keys() == refs.keys() == audit.keys(), study)
        for key, c in cases.items():
            r, a = refs[key], audit[key]
            ins = r["inspection"]
            check(a["status"] == "authored-target-confirmed" and c["kind"] == "chart", key)
            check(ins["bits"] == 16 and r["settingsSHA256"] == c["settingsSHA256"], key)
            root, seen = c, set()
            while root["role"] != "control":
                check(root["id"] not in seen, key)
                seen.add(root["id"])
                root = cases[root["parentID"]]
                check(root["inputSHA256"] == c["inputSHA256"] and root["split"] == c["split"], key)
            check(not root["parameters"], key)
            p = c["parameters"]
            if "GrainAmount" in p:
                for field, default in (("GrainSize", 42), ("GrainFrequency", 70)):
                    check(p.get(field, default) == float(r["resolvedSettings"][field]), key)
            records.append(
                {
                    "study": study,
                    "id": key,
                    "role": c["role"],
                    "split": c["split"],
                    "group": c["group"],
                    "source": c["sourceID"],
                    "input": c["input"],
                    "reference": r["reference"],
                    "parent": c.get("parentID"),
                    "root": root["id"],
                    "parameters": p,
                    "family": family(p),
                    "width": ins["width"],
                    "height": ins["height"],
                    "inputSHA": c["inputSHA256"],
                    "outputSHA": r["referenceSHA256"],
                    "xmp": c["settingsSHA256"],
                    "outputXMP": ins["metadataSHA256"],
                    "profile": ins["iccSHA256"],
                    "process": a["processVersion"],
                    "creator": a["creator"],
                    "inactive": a.get("inactiveRequestedControls", []),
                }
            )
    check(len({r["id"] for r in records}) == len(records), "Duplicate case IDs")
    return records


def cases(role=None, families=None, studies=STUDIES):
    """Do not allow inactive, diagnostic or control rows into a fit."""
    return [
        c
        for c in manifest()
        if not c["inactive"]
        and c["study"] in studies
        and c["role"] in ((role,) if role else ("calibration", "validation"))
        and (families is None or c["family"] in families)
    ]


def pixels(c, kind, folder=CACHE):
    if kind in ("input", "reference"):
        name = Path(c[kind]).stem
    elif kind in ("root", "parent"):
        name = Path(index()[c[kind]]["reference"]).stem
    else:
        name = c["id"] + "-" + kind
    return np.memmap(folder / (name + ".f32"), mode="r", dtype="<f4", shape=(c["height"], c["width"], 4))[
        ..., :3
    ]


@cache
def index():
    return {c["id"]: c for c in manifest()}


def prepare():
    CACHE.mkdir(exist_ok=True, parents=True)
    records = manifest()
    raw = json.dumps(records, indent=2, sort_keys=True)
    manifest_path = CACHE / "manifest.json"
    if manifest_path.exists():
        check(raw == manifest_path.read_text(), "Choose a new LAB folder for changed data")
    else:
        manifest_path.write_text(raw)
    print(Counter(c["family"] for c in records if not c["inactive"] and c["role"] == "validation"))
    print("Inactive exclusions", [c["id"] for c in records if c["inactive"]])
    print(
        "source overlap between roles",
        sum(
            c["split"] == "validation"
            and c["inputSHA"] in {t["inputSHA"] for t in records if t["role"] == "calibration"}
            for c in records
        ),
    )
    print(len(records), "records", sha(manifest_path))


if __name__ == "__main__":
    prepare()
