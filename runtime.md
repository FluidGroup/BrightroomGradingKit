# Experimental rendering runtime

`BrightroomGradingKit` is an optional Swift product depending only on
`BrightroomParametric`. Brightroom core, Engine and UI do not depend on it.
The accompanying Brightroom change is [Brightroom #354](https://github.com/FluidGroup/Brightroom/pull/354).
The remote dependency is pinned to that review's commit, not a local path;
replace it with a released version after the boundary is released.

```swift
let rendering = AdjustmentRendering.overridingSupportedFeatures(
  with: GradingImplementation()
)
let graph = try FeatureRenderer(adjustmentRendering: rendering)
  .makeImage(from: image, feature: ExposureFeature(ev: 1))
```

`Examples/EditorHost/GradingEditor.swift` compiles as a separate example target
on iOS. Its toggle changes only host render configuration, using the same
document binding and existing `ImageEditor` controls. The same selection goes
to `.adjustmentRendering(rendering)` and `document.render(adjustmentRendering:)`.
It neither rewrites slider values nor commits an undo step.

## Scope and errors

| Feature | This runtime |
| --- | --- |
| `ExposureFeature` | Custom premultiplied-float Metal kernel: EV gain with a configurable positive-exposure shoulder. The default shoulder is 0.75, chosen on the calibration split only. |
| `HighlightsShadowsFeature` | One joint response from the original signed pair and a Gaussian luminance guide (radius = 2% of chain-entry diagonal). The interaction is computed before any standard feature decomposition. This heuristic is **less accurate than standard** on the measured joint cases. |
| All other Brightroom features, including standalone `HighlightsFeature` / `ShadowsFeature` | Deliberately retain standard recipes and their existing algorithm choices; they are not implemented by this runtime. |
| Parametric Curve, Vibrance, Color Calibration primaries/Shadow Tint | No corresponding Brightroom authored feature in this baseline; future parameter/API work, not counted as supported. |

Neither supported type has an `algorithm` property. Choosing
`overridingSupportedFeatures` explicitly replaces supported calculations; it
does not infer which authored algorithm was a default. See Brightroom's
`docs/adjustment-rendering.md` for the complete type/unit/algorithm/resource
matrix and migration plan. No existing feature values, range validation,
initializers or persistence/history formats change.

Kernels operate in extended-linear Display-P3, matching into/out of the CI
working space. Output remains a lazy `CIImage`, cropped to its input extent;
alpha is unpremultiplied for color math then restored. No 8-bit intermediate,
display clamp, input decoding, or UIKit rendering crosses the boundary.
Neutral adjustments bypass kernel/resource lookup. Spatial neighborhoods
resolve against the evaluation context's chain entry, already scaled for
preview; they do not re-base on a downstream crop. This is developed-RGB SDR
research, not Adobe HDR/RAW processing or photographic validation.

Missing metallib, invalid kernel or failed image construction **throws**;
none is turned into nil/identity/standard. Nil is reserved for deliberate
unsupported-feature delegation. Each renderer retains its own immutable
selection; only immutable loaded kernels are shared. Identity includes the
semantic math version, exposure shoulder and joint/neighborhood model version.
Changing any output-affecting math/model must update that identity.

## Resources and remaining migration

Only `Sources/BrightroomGradingKit` and its generated Metal plugin outputs form
the runtime target. The plugin currently emits iOS, simulator, macOS and
Catalyst metallibs. Research `assets/`, `studies/`, `acquisition/`, TIFF/XMP,
and comparison outputs are not runtime resources. The separate example and
comparison executable are not dependencies of the library product.

SwiftPM still downloads this repository (the frozen corpus alone is 2.49 GiB
before Git compression). That cost is distinct from application resources.
Brightroom still bundles **16,984,622 bytes / 16.20 MiB** of original calibration
files, plus its compiled kernels. This slice does **not** fix unused model
bundling. A later release must add typed hooks for the remaining calibrated
types, move original recipe/model bytes into optional implementation targets,
and settle legacy standard/algorithm compatibility before removing any data.
Do not regenerate historical bins/LZFSE from the 920-condition acquisition and
assume byte identity; preserve hashes/provenance and record missing generators.

## Replay (macOS + Xcode/Metal Toolchain)

```sh
python3 scripts/references.py verify  # Python 3.11+, standard library only
swift test
swift run grading-compare "$PWD" /path/to/new-calibration.json calibration exposure 0.75
swift run grading-compare "$PWD" /path/to/new-validation.json validation exposure 0.75
swift run grading-compare "$PWD" /path/to/new-joint-calibration.json calibration joint 0.75
swift run grading-compare "$PWD" /path/to/new-joint-validation.json validation joint 0.75
xcodebuild -scheme BrightroomGradingKit-Package test \
  -destination 'platform=iOS Simulator,name=iPhone 17,OS=26.5' \
  -parallel-testing-enabled NO -test-timeouts-enabled YES \
  -default-test-execution-time-allowance 180 \
  -skipMacroValidation -skipPackagePluginValidation
```

Use fresh output paths; comparison refuses to overwrite results. Only exact
Exposure-only and two-control Highlights/Shadows cases in `gk3-sdr` are
interpreted. Other dictionaries/curves/controls are excluded, not approximated
by another feature. The selected 31 cases have `authored-target-confirmed`
audits, no inactive requested controls, Process Version 15.4 and 16-bit
ProPhoto RGB reference TIFFs (Lightroom Classic 16.0). Original requested XMP,
resolved settings, output XMP, ICC and source hashes remain in the frozen
case/reference/audit manifests; emitted measurements retain case, input,
reference and neutral-parent identity for joining that metadata.

Comparisons decode embedded ICC profiles and render to RGBA32-float in
**extended-linear Display-P3**. Per-pixel error is max absolute RGB-channel
difference; MAE is its image mean and P99 its 99th percentile, in linear
component units (not ΔE or display-code units). Absolute error is
`candidate − reference`; response error subtracts the matching neutral's
`input − neutralReference`. Dimensions must match. Aggregate results below
are unweighted means of per-case MAEs, not pooled-pixel statistics.

## Frozen comparison results

Exposure shoulder was swept over 0.25, 0.5, 0.75 and 1 on 9 calibration cases;
response MAEs were 0.272043, 0.136835, **0.104380**, 0.111910 respectively.
0.75 was frozen before the 2 held-out validation cases were evaluated. Joint
tone constants are a fixed heuristic, not a fitted or independently validated
model; its calibration and validation scores are reported, not used to claim
equivalence. There was no fitting on the validation split.

| Family / split / case count | Standard absolute / response MAE | GradingKit absolute / response MAE |
| --- | --- | --- |
| Exposure calibration / 9 | 0.919067 / 0.919068 | 0.104388 / 0.104380 |
| Exposure validation / 2 | 0.100043 / 0.100039 | 0.055007 / 0.054997 |
| Joint H/S calibration / 10 | 0.115835 / 0.115834 | 0.166232 / 0.166243 |
| Joint H/S validation / 10 | 0.039136 / 0.039141 | 0.109332 / 0.109341 |

Large positive EV outputs can exceed 1 in the candidate's float buffer while
the reference TIFF is bounded, which contributes strongly to absolute error.
Negative EV currently uses plain gain and is not improved by the shoulder.
Historical and new chart registrations are not all independent evidence; this
table is not a photographic, RAW/HDR, or full-control accuracy claim. The joint
result is intentionally retained as an unsuccessful accuracy experiment: it
proves replaceable pixel processing, not a better default renderer.
