"""Audit joins and fold boundaries before summarizing the bitmap studies."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

import numpy as np

from check_metal import COLOR_FAMILIES, FAMILIES
from corpus import CACHE, check, sha
from formula import CONTROLS, validate

PACKS = ["data", "extra/data", "extra/fields", "extra/balance", "extension/data", "ranges/data", "meter/data"]
METRICS = ("response", "response99", "absolute", "parent", "meanLStar", "meanDE76")
UNAVAILABLE = {"WhiteBalance", "WBPrimaries"}
SPECIAL = UNAVAILABLE | {"Grain", "Vignette"}


def read(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def by_id(path):
    rows = read(path)
    d = {r["id"]: r for r in rows}
    check(len(d) == len(rows), f"Duplicate case in {path.name}")
    return d


def write(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def audit(base, packs):
    records = {}
    provenance = []
    for folder in packs:
        path = base / folder / "manifest.json"
        rows = json.loads(path.read_text())
        counts = Counter("inactive" if c["inactive"] else c["role"] for c in rows)
        provenance.append(
            {
                "study": folder,
                "records": len(rows),
                "calibration": counts["calibration"],
                "validation": counts["validation"],
                "inactive": counts["inactive"],
                "control": counts["control"],
                "manifestSHA256": sha(path),
            }
        )
        for c in rows:
            key = c["id"]
            check(key not in records and c["process"] == "15.4", key)
            check(c["role"] == "control" or c["split"] == c["role"], key)
            records[key] = c | {"folder": folder}
    for key, c in records.items():
        root = records[c["root"]]
        check(
            root["role"] == "control"
            and root["inputSHA"] == c["inputSHA"]
            and not root["parameters"]
            and c["split"] == root["split"],
            key,
        )
    calibration = {
        c["inputSHA"] for c in records.values() if c["role"] == "calibration" and not c["inactive"]
    }
    held = {c["inputSHA"] for c in records.values() if c["role"] == "validation" and not c["inactive"]}
    older = base / "data" / "previous--packs--white-surrounds" / "manifest.json"
    if older.exists():
        items = json.loads(older.read_text())
        check(
            not any(Path(c["input"]).stem in held for c in items if c["role"] == "calibration"),
            "Supplementary Whites fit has seen validation input",
        )
        check(
            not any(Path(c["input"]).stem in calibration for c in items if c["role"] == "validation"),
            "Overlapping supplementary Whites test input",
        )
    excluded = {
        key for key, c in records.items() if c["role"] == "validation" and c["inputSHA"] in calibration
    }
    print("Validation cases removed for source overlap", sorted(excluded))
    print("Unique calibration and held sources", len(calibration), len(held - calibration))
    return records, excluded, provenance


def join(base, packs, records, excluded, role):
    data = []
    for folder in packs:
        condition = {
            k for k, c in records.items() if c["folder"] == folder and c["role"] == role and not c["inactive"]
        }
        directory = base / folder
        variants = ["formula", "current"]
        if role == "validation":
            variants.append("identity")
        output = {v: by_id(directory / f"{v}-{role}.csv") for v in variants}
        for name, rows in output.items():
            expected = {k for k in condition if name != "current" or records[k]["family"] not in UNAVAILABLE}
            check(set(rows) == expected, f"{name} {role} {folder} missing or extra cases")
            for k, r in rows.items():
                check(
                    all(
                        records[k][field] == r[field]
                        for field in ("role", "family", "study", "source", "group")
                    ),
                    k,
                )
                check(np.isfinite([float(r[field]) for field in METRICS]).all(), k)
        for k in sorted(condition - excluded):
            c = records[k]
            data.append(
                {
                    "id": k,
                    "family": c["family"],
                    "study": c["study"],
                    "input": c["inputSHA"],
                    "parameters": c["parameters"],
                    "scores": {v: rows[k] for v, rows in output.items() if k in rows},
                }
            )
    return data


def summarize(data, role, include_studies):
    groups = defaultdict(list)
    for case in data:
        f = case["family"]
        groups["all", f].append(case)
        if include_studies:
            groups[case["study"], f].append(case)
        if f in (
            "Whites",
            "Blacks",
            "Exposure",
            "Contrast",
            "Highlights",
            "Shadows",
            "Clarity",
            "Dehaze",
            "Texture",
        ):
            v = case["parameters"][f + "2012" if f not in ("Texture", "Dehaze") else f]
            groups["signed", f + ("+" if v > 0 else "-")].append(case)
        if f not in SPECIAL:
            groups["paired", "all"].append(case)
            if f in COLOR_FAMILIES:
                groups["paired", "color"].append(case)
    results = []
    for (subset, f), rows in sorted(groups.items()):
        comp = "none" if f in UNAVAILABLE else "amount only" if f == "Vignette" else "joint"
        if f == "Grain":
            comp = "different seeds"
        for variant in sorted(rows[0]["scores"]):
            scores = [r["scores"][variant] for r in rows]
            result = {k: format(mean(float(r[k]) for r in scores), ".10g") for k in METRICS}
            result.update(
                medianResponse=format(median(float(r["response"]) for r in scores), ".10g"),
                worstCase=format(max(float(r["response"]) for r in scores), ".10g"),
            )
            results.append(
                dict(
                    role=role,
                    subset=subset,
                    family=f,
                    variant=variant,
                    comparison=comp,
                    count=len(rows),
                    sources=len({c["input"] for c in rows}),
                    **result,
                )
            )
    return results


def coverage(records, excluded):
    """Count authored fields, including non-numeric selectors and point arrays."""
    fields = defaultdict(lambda: {"calibration": [], "validation": []})
    for key, c in records.items():
        if key in excluded or c["role"] == "control" or c["inactive"]:
            continue
        validate(c["parameters"])
        for k, v in c["parameters"].items():
            fields[k][c["role"]].append(v)
    check(fields.keys() <= CONTROLS, "Unrecognized control in audited data")
    output = []
    for k in sorted(CONTROLS):
        buckets = fields[k]
        values = buckets["calibration"] + buckets["validation"]
        row = {"field": k, **{r: len(v) for r, v in buckets.items()}}
        numeric = values and all(isinstance(v, (float, int)) for v in values)
        output.append(
            {**row, "minimum": min(values) if numeric else "", "maximum": max(values) if numeric else ""}
        )
    return output


def paired_summary(data):
    """Balance slider-heavy inputs against inputs with just a few settings."""
    groups = defaultdict(list)
    for c in data:
        family = c["family"]
        if family in SPECIAL:
            continue
        groups[family].append(c)
        groups["all"].append(c)
        if family in COLOR_FAMILIES:
            groups["color"].append(c)

    output = []
    for name, group in sorted(groups.items()):
        by_input = defaultdict(list)
        for c in group:
            by_input[c["input"]].append([float(c["scores"][v]["response"]) for v in ("current", "formula")])
        cases = np.asarray([r for g in by_input.values() for r in g])
        sources = np.stack([np.mean(g, axis=0) for g in by_input.values()])
        for basis, pairs in [("case", cases), ("source", sources)]:
            before, after = pairs.T
            output.append(
                {
                    "family": name,
                    "weight": basis,
                    "n": len(pairs),
                    "current": mean(before),
                    "formula": mean(after),
                    "change": mean(after - before),
                    "improved": int((after < before).sum()),
                    "same": int((after == before).sum()),
                    "worse": int((after > before).sum()),
                }
            )
    return output


def parity(base, packs, records):
    rows = {}
    for folder in packs:
        file = base / folder / "parity-validation.csv"
        if file.exists():
            rows.update(by_id(file))
    expected = {
        k
        for k, c in records.items()
        if c["role"] == "validation" and not c["inactive"] and c["family"] in FAMILIES
    }
    check(rows.keys() == expected, "Incomplete Metal parity results")
    result = []
    for family in ["all", *FAMILIES]:
        data = [r for r in rows.values() if family == "all" or r["family"] == family]
        if not data:
            continue
        worst = max(float(r["differenceMax"]) for r in data)
        check(worst < 0.001, "Float32 GPU divergence")
        result.append(
            {
                "family": family,
                "count": len(data),
                "response": mean(float(r["difference"]) for r in data),
                "p99": mean(float(r["difference99"]) for r in data),
                "maximum": worst,
            }
        )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--base", type=Path, default=CACHE.parent)
    parser.add_argument("--main-only", action="store_true")
    parser.add_argument("--calibration", action="store_true")
    parser.add_argument("--metal", action="store_true")
    args = parser.parse_args()
    packs = PACKS[:1] if args.main_only else PACKS
    records, excluded, provenance = audit(args.base, packs)
    out = args.destination
    out.mkdir(parents=True, exist_ok=True)
    write(out / "studies.csv", provenance)
    write(out / "fields.csv", coverage(records, excluded))
    for role in ["validation", "calibration"] if args.calibration else ["validation"]:
        data = join(args.base, packs, records, excluded, role)
        print(role, len(data), "cases", len({c["input"] for c in data}), "inputs")
        results = summarize(data, role, role == "validation")
        write(out / (role + ".csv"), results)
        if role == "validation":
            write(out / "pairs.csv", paired_summary(data))
    if args.metal:
        write(out / "parity.csv", parity(args.base, packs, records))


if __name__ == "__main__":
    main()
