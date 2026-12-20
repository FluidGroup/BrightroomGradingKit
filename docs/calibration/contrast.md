# Contrast2012 on developed RGB

GradingKit models Lightroom Classic's positive and negative contrast responses
with a pivot measured over the input to `ContrastFeature`. With the same ramp
and slider value, changing only the surrounding pixels moves the point where
the response changes sign. At +100, that point is near **59.3%** on the encoded
input ramp for a uniform 50% gray surround and **43.3%** for equal areas of
black and white. Both surrounds have the same mean encoded value. You can
inspect the `gray-50` and `step-50` exports and their own neutral parents in
[gk5-contrast](../../studies/gk5-contrast/cases.json).

## Use

```swift
import BrightroomGradingKit
import BrightroomParametric

var setup = AdjustmentRendering.Setup()
setup.replace(ContrastFeature.self, with: GradingImplementation().contrast)
let renderer = FeatureRenderer(adjustmentRendering: setup.makeRendering())
let effect = ContrastFeature(lightroomAmount: -8)
let result = try renderer.makeImage(from: source, feature: effect)
```

The full `GradingImplementation().install(into:)` also installs this calculation.
The initializer divides XMP units by 100. Standard Brightroom keeps its existing
`CIColorControls` calculation. GradingKit clamps finite offsets to −1…+1.
Zero and nonfinite offsets bypass the grading calculation. XMP Lab rejects
out-of-range fields before building its feature list.

## Evidence

Both studies use Lightroom Classic 16.1, Camera Raw settings 19.1 and Process
Version 15.4. The 128 × 64, 16-bit Display P3 inputs were exported at their
original dimensions to 16-bit ProPhoto RGB. Each input has its own neutral
export. All 463 records passed the authored-target audit. The [capture
procedure](../../acquisition/README.md#contrast-and-metering-studies) and
[plan](../../scripts/contrast_plan.py) record the sources, settings and splits.

| Study | Calibration | Validation | Neutral | What varies |
| --- | ---: | ---: | ---: | --- |
| gk5-contrast | 146 | 46 | 71 | Signed strength, gray and color ramps, lattices, fields and mixtures |
| gk5-contrast-meter | 82 | 24 | 94 | Near-black levels, 60 color fields, pattern scale and independent palettes |

The diagnostic wedge occupies the first four rows of each surround chart.
Its 512 steps stay fixed while the remaining 60 rows vary. The compact charts
instead combine a 2,048-step ramp, color ramps and a lattice. The metering
study isolates how dark and saturated fields affect the pivot. Validation
uses different sources and strengths, including −8 and small positive values.
The comparison also selects all 23 single-control settings in the older
`gk3-sdr` study. Calibration and validation keep their original roles.
Mixed Light settings are excluded.

## Approximation

The following equations describe GradingKit's fit to the exported pixels.
Adobe's internal processing order and RAW implementation remain unknown.

1. Match into extended-linear Display P3, unpremultiply and convert to linear
   ROMM RGB. The model operates on the bounded part of the color.
2. Estimate a gray value from the full RGB extrema. The interpolation fraction
   is the position of `0.30 R + 0.59 G + 0.11 B` between those extrema.
   Apply the inverse [primary tone model](curves-and-primaries.md) to both
   endpoints before interpolating. At the toe, blend from a slope of 1.22
   to the fitted table over 0.0006…0.0016.
3. Average `0.4741 − 0.37557 log2(max(gray, 0) + 1/4096)` with alpha weights.
   Clamp the resulting exponent `g` to 0.45…5. The linear pivot is `2^(−g)`.
   Use `g = 1.75` when the input is unbounded or has zero coverage.
4. For a linear sample `x`, set `t = x^(1/g)`, `e = min(t, 1 − t)` and
   `a = Contrast2012 / 100`. A positive amount maps to
   `t + 0.76 a e (2t − 1)`. A negative amount maps the lower half to
   `e / (1 + (2^a − 1)(1 − 2e))` and mirrors this value about 0.5 on the
   upper half. Raise the mapped value to `g` to return to linear light.
5. For color, take the same two inset samples as Parametric Curve in ROMM
   coordinates encoded with the sRGB transfer function. Decode those samples,
   map them as above, encode and extend their secant to the original channel
   positions. Add the resulting linear difference back to the original color
   to retain extended-range residuals, then premultiply.

[ContrastRecipe.swift](../../Sources/BrightroomGradingKit/Calibration/ContrastRecipe.swift)
builds a lazy Core Image graph. The [Metal kernels](../../Sources/BrightroomGradingKit/Kernels/CurveAndPrimaryKernels.metal)
share the primary tone table. The guide has a maximum long side of 512 pixels.
A single alpha-weighted statistic is cached per graph for reuse by export
tiles. The full-resolution response stays on the GPU, with no CPU readback
or extra model asset. Measuring the guide still requests pixels across the
entire input and can increase decoding time and transient memory for RAW.
Moving a crop or an upstream exposure adjustment can change the pivot.

## Replay

Use a fresh result directory and summary path. The frozen references need
no Lightroom installation. Run with Python 3.11+ and Xcode with the Metal
Toolchain from the GradingKit checkout.

```sh
python3 scripts/references.py verify
swift build --product grading-compare
python3 scripts/check_contrast_accuracy.py .tmp/contrast \
  --renderer .build/debug/grading-compare --report .tmp/contrast-summary.json
```

For each pixel, subtract the renderer's neutral from its adjusted RGB and do
the same for Lightroom. Take the largest absolute channel difference between
those two changes in extended-linear Display P3. Response MAE averages that
error over pixels. Each row averages the individual case scores equally.

| Lightroom Classic | Study | Split | Cases | Standard | GradingKit |
| --- | --- | --- | ---: | ---: | ---: |
| 16.1 | gk5-contrast | Calibration | 146 | 0.3393199 | 0.0002344 |
| 16.1 | gk5-contrast | Validation | 46 | 0.1759638 | 0.0003653 |
| 16.1 | gk5-contrast-meter | Calibration | 82 | 0.4427820 | 0.0001152 |
| 16.1 | gk5-contrast-meter | Validation | 24 | 0.2886367 | 0.0000251 |
| 16.0 | gk3-sdr | Calibration | 17 | 0.2691363 | 0.0013333 |
| 16.0 | gk3-sdr | Validation | 6 | 0.1523311 | 0.0018932 |

All 76 held-out conditions improved. Their worst case response MAE was
0.003570 or less, and the largest case response P99 was at most 0.010220.
The [check](../../scripts/check_contrast_accuracy.py) requires each active
case to improve on standard Brightroom, with response and absolute MAE below
0.006 and response P99 below 0.016. It verifies membership, source and
reference hashes, matched parents, settings, capture metadata, finite errors
and the `gk5-contrast-v1` implementation identity.

These scores describe synthetic SDR inputs with one active adjustment.
Large inputs use a reduced guide, so fine textures and preview size can
affect metering. Camera profiles, RAW development, HDR, clipping recovery
and interactions with other controls need separate evidence.
