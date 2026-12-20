"""Access the optional supplemental calibration probes without merging test sets."""

import json
import os
from pathlib import Path

from corpus import CACHE, cases, check, pixels


def pairs(families, folder=None):
    if folder is None:
        for c in cases("calibration", families):
            yield c, pixels(c, "root"), pixels(c, "reference")
        return
    if folder in ("scenes", "ranges", "meter"):
        base = CACHE.parent / ("extension" if folder == "scenes" else folder)
        directory = Path(os.environ.get("FORMULA_" + folder.upper(), base / "data"))
    else:
        directory = Path(os.environ.get("FORMULA_EXTRA", CACHE.parent / "extra")) / folder
    data = json.loads((directory / "manifest.json").read_text())
    held = {c["inputSHA"] for c in data if c["split"] == "validation"}
    held.update(c["inputSHA"] for c in cases("validation"))
    by_id = {c["id"]: c for c in data}
    for c in data:
        if c["role"] != "calibration" or c["inactive"] or c["family"] not in families:
            continue
        check(c["split"] == "calibration" and c["inputSHA"] not in held, c["id"])
        n = by_id[c["root"]]
        check(not n["parameters"] and n["inputSHA"] == c["inputSHA"], c["id"])
        yield c, pixels(n, "reference", directory), pixels(c, "reference", directory)
