# BrightroomGradingKit

Optional per-Feature calculations, calibration models and Lightroom research tools for Brightroom's host-owned setup; see [runtime design, usage and comparison results](runtime.md). The separate reference corpus contains synthetic charts, not photographic cases or RAW files. It does not claim Lightroom equivalence.

[Contrast calibration](docs/calibration/contrast.md) uses a pivot that depends on
the input image. Two Lightroom Classic 16.1 studies add 463 exports. Across
70 held-out SDR conditions, mean response error fell from 0.214595 with
standard Brightroom to 0.000249 with GradingKit. All six held-out 16.0
conditions improved as well.

[Optional RAW development](docs/calibration/raw-light.md) applies exposure,
highlights and shadows together to a copy of a configured `CIRAWFilter`.
It is separate from the installed feature calculations.

[Bitmap Highlights and Shadows](docs/calibration/bitmap-light.md) adds
570 Lightroom Classic 16.1 exports. With `GradingImplementation(bitmapLight: .joint)`,
mean response error fell by 29.7% across 136 held-out settings compared
with the legacy implementation. XMP Lab opts into this model.

[Parametric Curve and RGB Primary calibration](docs/calibration/curves-and-primaries.md)
use 241 new Lightroom Classic 16.1 exports. On a separate SDR chart, all 55
active validation settings reduced response error relative to standard
Brightroom. Another 22 settings improved on the older 16.0 validation chart.
Shadow Tint is tracked separately because the measured RGB response was
negligible.

[Positive Exposure calibration](docs/calibration/exposure.md) reduces fixed
chart response MAE from 0.104380 to 0.026887 (calibration, 9 cases) and 0.054997
to 0.029262 (historical validation, 2 cases), without changing negative EV or
the relocated H/S models. These measurements do not establish an unseen
photographic, RAW or HDR holdout.

[XMP Lab](Demo/README.md) is a separate iPhone/iPad demo for importing Lightroom XMPs and previewing approximate mappings through BrightroomParametric. It does not bundle the reference corpus or reproduce Adobe rendering.

[Formula Lab](tools/FormulaLab/README.md) explores equations for 19 developed-image
controls and the optional RAW base. It includes [the equations](tools/FormulaLab/EQUATIONS.md),
a Python reference, Metal parity probes and separate chart, photograph and export
measurements. The experiment runs outside the SDK targets.

## Dataset

- `assets/`: original TIFF, XMP and ICC bytes, deduplicated by SHA-256 filename.
- `studies/` contains 24 historical studies and 5 registered captures, with cases, references, parent comparisons, audits and provenance.
- `generators/`: the new synthetic chart suite plus four historical spatial/frequency chart generators, with source hashes. They support new acquisitions; byte-identical reproduction of every historical input has not been established.
- `catalog.json`: asset inventory, study selection and excluded replay packs.
- `.agents/skills/brightroom-grading-references/SKILL.md`: reusable curation and comparison workflow.
- `scripts/references.py`: Python 3.11+ importer, verifier and replay-directory materializer (standard library only).
- `tools/LightroomComparison/`: comparison and fitting scripts, measurement JSON and two compact frozen chart packs relocated from Brightroom. These are research inputs, not runtime resources.
- `docs/calibration/`: historical model-study notes, including their limitations and unsuccessful experiments.

The historical import has 459 case registrations and 1,121 assets (1,001,916,359 bytes). Registrations can share a case or input across studies; they are not 459 independent experiments. The largest asset is 6,313,750 bytes. TIFFs are retained verbatim: recompression or regeneration would invalidate their registered hashes.

Source: the extracted `lightroom-agent-v2` distribution, specifically chart cases from `replay/` and `previous/packs/`. Companion diagnostics, photographs, RAW/HDR acquisitions, duplicate `postraw-v1` distribution and capture workspaces are outside this initial import. Historical `registrationSHA256` values belong to the upstream registrations; filtered manifest provenance records the original manifest and archive hashes. They are not checksums of our filtered documents.

Case-level requested/resolved settings, output XMP and ICC remain available. The previous studies do not all have a detailed case audit; an empty audit does not mean that a case has been newly verified. Original roles/splits are preserved. Do not treat chart-only comparison as photographic validation, or as a reproduction of Adobe RAW development. Source versions vary by study; resolved settings and audit records are authoritative.

## Coverage

See [target coverage and acquisition plan](coverage-and-acquisition.md). The new capture covers all requested adjustment families, with calibration and validation conditions. Its finite sampling does not exhaust every strength/combination or reproduce every historical calibration binary.

## New acquisition

[Acquisition instructions](acquisition/README.md) cover the 8-condition smoke job
and the 920-condition, 15-source SDR plan (`gk3-smoke` and `gk3-sdr`), plus
the 241-condition curve and primary study (`gk4-curves-primaries`) and the
263- and 200-condition contrast studies (`gk5-contrast` and `gk5-contrast-meter`).
The bitmap light study (`gk6-light`) adds 570 exports from 21 charts.
The complete corpus has 2,661 registrations, 6,629 assets and 2,787,611,320
bytes (about 2.60 GiB). The largest asset is about 6.02 MiB. The original
459 registrations are unchanged.

`tools/compare.swift` and `scripts/compare-study.py` compare host-rendered candidates against frozen references without Lightroom. They currently require macOS/Xcode; no Linux renderer is claimed.

## Verify and replay

```sh
python3 scripts/references.py verify
python3 scripts/references.py materialize replay--basic /tmp/grading-basic
```

The generated directory has the `cases.json`, `references.json` and `assets/` layout accepted by this repository's comparison runner. On a Mac with Xcode and Metal Toolchain, run from the GradingKit checkout:

```sh
swift build --target BrightroomGradingKit
python3 tools/LightroomComparison/A10/run.py /tmp/grading-basic \
  /tmp/grading-basic-run --scope all --paired-neutral --metrics-only \
  --grading-products "$PWD/.build/debug"
```

Use fresh output paths. Some included controls are not supported by that adapter. Crop/geometry can change dimensions, masks need nested XMP interpretation, and grain needs statistical comparison. The dataset preserves those references without claiming runner support. A fresh-clone replay of the new neutral and Exposure +1 captures completed without invoking Lightroom; measurements and remaining mismatches are retained in `studies/gk3-sdr/offline-replay-validation.json`.

The runner resolves Brightroom's pinned checkout from `.build/workspace-state.json`.
Set `BRIGHTROOM_CHECKOUT=/absolute/path/to/Brightroom` to use an explicit compatible
checkout. Brightroom supplies build inputs only; all comparison scripts and packs
are owned here. Use `--modes partial` without `--grading-products` to measure
Brightroom's lightweight standard calculations instead. See
[chart replay](tools/LightroomComparison/Fixtures/README.md).

To reproduce selection in a fresh data checkout:

```sh
python3 scripts/references.py import /path/to/lightroom-agent-v2
python3 scripts/references.py verify
```

The importer does not acquire new Adobe output or alter the source distribution. Archives are read as transport containers only; assets are stored once as ordinary files. No generated `.bin` or compressed calibration models are included in this reference-only import.

## Storage and distribution

All selected files are below GitHub's ordinary per-file limit (largest: about 6 MiB), so this initial snapshot uses ordinary Git and needs no LFS tooling. The historical import is approximately 956 MiB before Git compression; inspect `.git` size before pushing. A future corpus with frequent image replacement may justify LFS. Content-addressed names and immutable studies avoid repeatedly rewriting the same images. None of the corpus should be included in an application's runtime resources.

The upstream photographs and presets are not part of this subset. No new license or redistribution rights are asserted by this import. The repository remains private.
