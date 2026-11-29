---
name: brightroom-grading-references
description: Curate synthetic Lightroom reference data and compare Brightroom adjustment rendering against frozen exports in BrightroomGradingKit. Use for chart selection, reference verification, calibration experiments, and reference dataset updates.
---

# Brightroom grading references

Work from the repository root. Read `README.md` for the dataset layout and replay commands. `catalog.json` identifies the included studies and every asset's size/hash. No Lightroom installation is needed to replay frozen exports; acquiring new exports does require Lightroom.

For target coverage or a new acquisition, read `coverage-and-acquisition.md`. It lists the requested controls, observed gaps and proposed chart/export conditions. Reference availability is not proof that fitting and independent validation are complete. Color Calibration includes RGB Primary Hue/Saturation and Shadow Tint; it is separate from Color Mixer, and developed-RGB measurements do not establish RAW camera-profile equivalence.

## Select and verify

- Run `python3 scripts/references.py verify` before using the references. An LFS pointer is not image data; if LFS is configured, fetch actual objects first.
- Choose a study using its `cases.json`, `references.json`, `parent-pairs.json`, and `case-audit.json`. Preserve original role/split labels; do not fit on validation cases. Some studies have only historical role labels, and identical bytes may occur in different studies: deduplication does not make them independent evidence.
- Retain the case's exact input, requested XMP, resolved settings, output XMP, ICC, output precision, dimensions, parent/neutral, and provenance. Inspect `omittedInactiveSettings` and `inactiveRequestedControls`: a stored control may be inapplicable in the selected mode (for example Vignette Highlights in Paint Overlay). Do not fit an active response from such a probe. A successful render alone does not establish compatibility. Audit statuses distinguish confirmed settings from normalized or unconfirmed settings; do not silently use diagnostics as calibration targets.
- RGB lattices and ramps measure pixelwise color transforms. Surround charts measure image-dependent tone response; frequency/edge charts measure spatial effects. A single RGB LUT cannot establish spatial equivalence. Synthetic-only results do not establish photographic, RAW, or HDR quality.

## Compare

Materialize a study into a new directory using `scripts/references.py materialize`. Use this repository's `tools/LightroomComparison/A10/run.py` with `--grading-products` for installed calculations; README describes pinned Brightroom checkout resolution. Keep outputs outside this repository. Report absolute error and response relative to the matching neutral/parent separately, with the comparator's color space and units. Preserve unsuccessful experiments. New run directories avoid overwriting evidence.

Geometry/crop cases can change dimensions; the existing SDR comparator rejects them. Nested mask XMP and other controls may be unsupported by the adapter. Classify unsupported cases explicitly rather than counting ignored parameters as successful reproductions. Grain needs statistical/frequency evaluation in addition to pixel errors.

## Acquire new references

Read `acquisition/README.md` before using the new 920-condition plan. Run the 8-condition smoke plugin and audit its exports before the full job. `scripts/acquire.py prepare` creates only a job and inputs; it does not execute Lightroom. `register` is the gate from an acquisition workspace to the portable corpus. Never report prepared cases as acquired outputs. When native app control is unavailable, hand off the concrete plugin/menu operation to the user, then inspect actual exports before proceeding.

The installed Lightroom 16.0 differs from historical captures. Freeze Process Version explicitly and retain actual output version metadata. Grain repeat cases reuse the same imported catalog photo. A fresh run is required after a failed or previously imported job; never reset catalog settings to hide a stale capture.

## Extend the dataset

`scripts/references.py import` accepts an extracted `lightroom-agent-v2` distribution and writes a fresh synthetic subset. It reads existing transport ZIPs but stores no archives. It selects only `kind=chart`, retains in-study parent pairs and audits, and copies only referenced content-addressed assets. Review the resulting scope before committing; original photos, DNGs, supplied photo presets and capture workspaces remain outside this dataset. Leave source files unchanged.

A new acquisition should freeze Lightroom version, process version, all neutral controls, ICC, bit depth, resize/sharpening choices, and requested versus resolved settings. Record input/output hashes and separate fitting from held-out validation. Keep new experiments distinct from frozen studies; never relabel the historical roles to improve a score.

This repository is a reference corpus, not an application resource bundle. A future optional rendering implementation may consume generated calibration products; it must not depend on the research images at runtime. Keep Brightroom's parameter interfaces independent of Lightroom-specific rendering behavior.
