"""Optional independent positive Whites sweep. Earlier PV 15.4, no case-audit file."""

import json

from corpus import CACHE, ROOT, cases, check, pixels, sha

STUDY = "previous--packs--white-surrounds"
DIRECTORY = CACHE / STUDY


def records():
    folder = ROOT / "studies" / STUDY
    data = json.loads((folder / "cases.json").read_text())["cases"]
    refs = {r["id"]: r for r in json.loads((folder / "references.json").read_text())["references"]}
    roots = {c["inputSHA256"]: c for c in data if c["role"] == "control"}
    held = {c["inputSHA256"] for c in data if c["split"] == "validation"}
    held.update(c["inputSHA"] for c in cases("validation"))
    rows = []
    for c in data:
        key = c["id"]
        root = roots[c["inputSHA256"]]
        r = refs[key]
        actual = r["resolvedSettings"]
        baseline = refs[root["id"]]["resolvedSettings"]
        changes = {k for k in actual.keys() | baseline.keys() if actual.get(k) != baseline.get(k)}
        check(
            c["kind"] == "chart"
            and r["inspection"]["bits"] == 16
            and c["settingsSHA256"] == r["settingsSHA256"],
            key,
        )
        check(changes <= {"Whites2012", "RawFileName"} and actual["ProcessVersion"] == "15.4", key)
        check(float(actual["Whites2012"]) == c["parameters"].get("Whites2012", 0), key)
        check(root["split"] == c["split"] and not root["parameters"], key)
        if c["role"] == "calibration":
            check(c["split"] == "calibration" and c["inputSHA256"] not in held, key)
        rows.append(
            {
                "id": key,
                "role": c["role"],
                "input": c["input"],
                "reference": r["reference"],
                "source": root["id"].removesuffix("-neutral"),
                "root": root["id"],
                "width": r["inspection"]["width"],
                "height": r["inspection"]["height"],
                "inactive": [],
                "parameters": c["parameters"],
                "family": "Whites" if c["parameters"] else "Neutral",
            }
        )
    return rows


def sample_pairs(role):
    rows = records()
    by_id = {r["id"]: r for r in rows}
    for row in rows:
        if row["role"] == role:
            yield row, pixels(by_id[row["root"]], "reference", DIRECTORY), pixels(row, "reference", DIRECTORY)


if __name__ == "__main__":
    DIRECTORY.mkdir(exist_ok=True, parents=True)
    data = records()
    for path in {row[k] for row in data for k in ("input", "reference")}:
        check(sha(ROOT / path) == (ROOT / path).stem, path)
    (DIRECTORY / "manifest.json").write_text(json.dumps(data, indent=2))
