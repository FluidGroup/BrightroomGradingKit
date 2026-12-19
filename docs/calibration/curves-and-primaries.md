# Parametric Curve and RGB primaries

Install `GradingImplementation` to give `ParametricCurveFeature` and
`ColorCalibrationFeature` their measured developed-RGB responses. To select
only these two calculations, use their typed properties. Apply primaries
before the curve when combining the two.

```swift
import BrightroomGradingKit
import BrightroomParametric
import CoreImage

func preview(_ source: CIImage) throws -> CIImage {
  let grading = GradingImplementation()
  var setup = AdjustmentRendering.Setup()
  setup.replace(ColorCalibrationFeature.self, with: grading.colorCalibration)
  setup.replace(ParametricCurveFeature.self, with: grading.parametricCurve)
  let primaries = ColorCalibrationFeature(
    red: .init(hue: 12, saturation: -8),
    green: .init(hue: 27, saturation: 9),
    blue: .init(hue: -32, saturation: 34))
  let curve = ParametricCurveFeature(
    shadows: -21, darks: 19, lights: 33, highlights: -24,
    splits: .init(shadow: 19, midtone: 48, highlight: 81)!)
  let edit = FilterFeature(name: "Combined", id: "combined", effects: [.init(primaries), .init(curve)])
  return try FeatureRenderer(adjustmentRendering: setup.makeRendering())
    .makeImage(from: source, feature: edit)
}
```

The values above reproduce [one of the three compound settings](../../tests/BrightroomGradingKitTests/CurvePrimaryCalibrationTests.swift).
The four region amounts and the six primary amounts use signed XMP units
from −100 to 100. Split positions use percentages with a minimum one-point
gap and default to 25, 50 and 75. Moving just the split positions leaves
the source unchanged. [XMP Lab](../../Demo/README.md) demonstrates import.

Adobe describes the region sliders, split positions, RGB primary adjustments
and shadow cast control in [Lightroom Classic's tone and color guide](https://helpx.adobe.com/lightroom-classic/desktop/process-and-develop-photos/image-tone-color.html).
The models below are empirical approximations inferred from exported pixels.

## Measurements

[241 cases](../../studies/gk4-curves-primaries/cases.json) were exported with
Lightroom Classic 16.1, Camera Raw settings 19.1 and Process Version 15.4.
The inputs are two 128 × 64 16-bit Display-P3 TIFFs. The exports are
16-bit ProPhoto RGB TIFFs with no resizing or output sharpening.
[Capture audit](../../studies/gk4-curves-primaries/case-audit.json) ·
[Input hashes and provenance](../../studies/gk4-curves-primaries/provenance.json) ·
[Reacquisition](../../acquisition/README.md#compact-curve-and-primary-study)

The first 2,048 pixels of each chart form a gray ramp. The next 2,048
cover six color ramps and two dark ramps. The last 4,096 form a 16³
lattice. Calibration samples include the endpoints, i/(n−1). Validation
uses (i+0.5)/n, different dark ramp hues and different settings. Each chart
has a separate neutral parent.

| Split | Curve | RGB primaries | Both | Tint only | Neutral |
| --- | ---: | ---: | ---: | ---: | ---: |
| Calibration | 140 | 38 | 0 | 4 | 1 |
| Validation | 32 | 20 | 3 | 2 | 1 |

For each pixel, measure the largest absolute RGB-channel difference between
the rendered change from input and Lightroom's change from the matched
neutral export. The table gives mean response error in extended-linear
Display P3 (SDR white = 1), averaged equally across cases. Absolute MAE
compares the rendered and exported pixels directly. P99 is the mean of
the per-case 99th percentiles of response error.

| Lightroom Classic | Validation setting | Cases | Standard response MAE | GradingKit response MAE | GradingKit P99 | GradingKit absolute MAE |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 16.1 | Parametric Curve | 32 | 0.0579408 | 0.0000519 | 0.0004113 | 0.0001017 |
| 16.1 | RGB primaries | 20 | 0.0277959 | 0.0000339 | 0.0003419 | 0.0000866 |
| 16.1 | Primaries then curve | 3 | 0.0679147 | 0.0000668 | 0.0004315 | 0.0001020 |
| 16.0 | Parametric Curve | 9 | 0.0431766 | 0.0000355 | 0.0003345 | 0.0001095 |
| 16.0 | RGB primaries | 13 | 0.0213360 | 0.0000389 | 0.0003666 | 0.0001046 |

All 55 active 16.1 validation settings improved over standard Brightroom,
as did 22 on the existing 1024 × 256 [16.0 RGB validation chart](../../studies/gk3-sdr/cases.json).
The older replay selects only cases whose controls belong to the measured
families. Mixed white balance, mixer and grading cases are excluded.
[Aggregate results including all calibration and tint diagnostics](curves-and-primaries-results.json)

### Shadow Tint

On the compact charts, the largest change from the matching zero-tint
export was below 2/65535 per linear ROMM channel (16-bit export normalized
and raised to 1.8). This covers six isolated settings and ±100 with the same
RGB primary adjustments. The calibrated recipe retains the authored
`shadowTint` but applies zero change. Tint-only cases on both validation
charts are diagnostics, excluded from the improvement counts. Brightroom's
standard calculation separately provides a generic shadow color adjustment.

These results cover synthetic developed SDR colors. They do not establish
behavior on camera RAW, camera profiles, HDR, real photographs or arbitrary
combinations of other edits. In particular, camera-dependent shadow color
correction remains unmeasured.

## How the calculations work

The [Metal kernels](../../Sources/BrightroomGradingKit/Kernels/CurveAndPrimaryKernels.metal)
work on unpremultiplied pixels in a bounded linear ROMM domain. They add
the computed change back to the original linear Display-P3 pixel, preserving
the extended-range residual and alpha. A hue-preserving mapping samples
a curve just inside the lowest and highest channels. For a relative middle
channel m, the inset fractions are 0.5m(1−m) times (1−m, m). Extrapolate
the two results back to the extrema, clamp and restore the middle position.

### Curve

[The curve recipe](../../Sources/BrightroomGradingKit/Calibration/ParametricCurveRecipe.swift)
decodes the split positions with the sRGB transfer function. For each
interval it moves the split s to 0.5 using x(1−s)/(x(1−s)+(1−x)s),
applies two successive cubic corrections and inverts the mapping by
replacing s with 1−s. Each cubic adds t(1−t) times a linear interpolation
of the two endpoint slope corrections. Only strong inward moves require
the second cubic. The upper controls reflect the lower controls. Apply
shadows and highlights in their respective halves, then darks and lights
across the full interval. Hue interpolation uses sRGB-encoded ROMM channels
with the scalar curve evaluated in linear light.

### Primaries

[The primary recipe](../../Sources/BrightroomGradingKit/Calibration/ColorCalibrationRecipe.swift)
uses the hue-preserving mapping in linear ROMM to undo an estimated
tone response. It applies a primary hue matrix (0.0033 per unit), then a
saturation matrix (0.004 per unit), clamps, and reapplies the tone response.
[The fitter](../../scripts/fit_primary_tone.py) uses 36 calibration pairs
with primary adjustments and zero shadow tint. It excludes clipped or
inconsistent channel orderings, solves a weighted linear least-squares
problem with a slope-change penalty and verifies strict monotonicity.
The compiled source holds 257 cosine-spaced inverse tone samples. A
shared 4096 × 1 two-channel float image holds the forward and inverse
displacements, using 32 KiB of sample data. No reference TIFF ships in
the library.

## Reproduce

Use macOS, Xcode with the Metal toolchain, and Python 3.11+. NumPy, SciPy
and tifffile are needed only to regenerate the tone samples. The accuracy
check and all ten comparisons run without Lightroom.

```sh
out=$(mktemp -d)
python3 scripts/references.py verify
python3 scripts/fit_primary_tone.py "$out/PrimaryToneSamples.swift"
cmp "$out/PrimaryToneSamples.swift" Sources/BrightroomGradingKit/Calibration/PrimaryToneSamples.swift
swift build --product grading-compare
python3 scripts/check_curve_primary_accuracy.py "$out/results" \
  --renderer .build/debug/grading-compare --report "$out/report.json"
swift test --filter 'CurvePrimaryCalibrationTests|GradingSetupIntegrationTests|ColorAdjustmentContextTests'
```

The generated comparison files include per-case absolute and response errors,
implementation identities and reference hashes. Omit `--renderer` to check
existing results. The check rejects missing, duplicate and mismatched cases,
nonfinite metrics, response or absolute MAE at or above 0.0005, and response
P99 at or above 0.002. Each active case must also improve over the standard
recipe. For raw float samples from a single group, append `--samples` and
a new directory to `swift run grading-compare . "$out/curve.json" validation parametric-curve 0.75`.
