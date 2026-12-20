# Bitmap Highlights and Shadows

XMP Lab selects this opt-in model for developed SDR RGB input. Use the
original signed amounts in −100...100. For one XMP adjustment, pass both
amounts together so both controls see the same pixels.

```swift
var setup = AdjustmentRendering.Setup()
let grading = GradingImplementation(bitmapLight: .joint)
setup.replace(HighlightsFeature.self, with: grading.highlights)
setup.replace(ShadowsFeature.self, with: grading.shadows)
setup.replace(HighlightsShadowsFeature.self, with: grading.highlightsShadows)
let renderer = FeatureRenderer(adjustmentRendering: setup.makeRendering())
let image = try renderer.makeImage(
  from: input, feature: HighlightsShadowsFeature(highlights: -37, shadows: 17))
```

Use `HighlightsFeature(lightroomAmount:)` or `ShadowsFeature(lightroomAmount:)`
for a single amount. Setting the other amount to zero gives the same
response. Keep the [legacy implementation](highlights-shadows.md) by
omitting the initializer argument. Installing two independent features
still evaluates them in the authored order. XMP Lab inserts one stage
after Contrast and before Vibrance. That order is a host decision.

## Evidence

Lightroom Classic 16.1 exported 570 16-bit ProPhoto RGB TIFFs from
[21 synthetic Display P3 charts](../../studies/gk6-light/provenance.json).
Each source has a matched neutral. The 15 calibration sources contribute
435 active settings. The other six change the dimensions, layout, exposure
distribution and strengths and supply 114 unseen settings. The experiment
also uses 42 calibration and 22 validation settings from gk3-sdr, preserving
their original roles. Calibration uses no photographs.

For each pixel subtract the original from the rendered result and compare
that change to Lightroom's change from its own neutral export. Take the
maximum absolute RGB channel error in extended linear Display P3 and
average over pixels. Each setting then contributes equal weight.

| Held-out controls | Cases | Legacy MAE | Joint MAE | Lower error |
|---|---:|---:|---:|---:|
| Highlights | 42 | 0.019811 | 0.013214 | 32 |
| Shadows | 42 | 0.012465 | 0.009244 | 32 |
| Both | 52 | 0.025320 | 0.018003 | 41 |
| All | 136 | 0.019649 | 0.013819 | 105 |

The 114 new cases average 0.016947 → 0.010804. The older 22 average
0.033649 → 0.029441, with worse means on each single-control subset.
The largest new error occurs on the bright color chart at −44/−68
(0.037909 → 0.116203). A separate local comparison on one 24 MP developed
photograph improved 7 of 11 settings, averaging 0.016287 → 0.014254.
Both extremes of Shadows alone regressed on that photograph. These results
do not establish general photographic, HDR or RAW accuracy. No clipped
input detail can be reconstructed from this bitmap adjustment.

## Calculation

The guide measures alpha-weighted first and second moments of log
luminance using linear ROMM RGB. Two Gaussian surrounds use 1.4% and
8.7% of the long edge. A third statistic covers the entire image. Guide
intermediates have a maximum long edge of 384 pixels and share a cache
scope across export strips. Full-resolution color and luminance feed
the final kernel. A small fitted function with two 16-unit hidden layers
predicts endpoint gains from these statistics, the pixel and both controls.
The gain difference decreases with chroma. Interpolation preserves the
middle channel's position and adds back the extended-range residual.
The response fades to neutral below the measured scene contrast range
to protect uniform fields. The fit is an approximation. Adobe's internal
pipeline and processing order are unknown.

## Replay

```sh
python3 scripts/references.py verify
swift build -c release --product grading-compare
python3 scripts/check_bitmap_light.py .tmp/light-replay \
  --renderer .build/release/grading-compare --report .tmp/light-summary.json
```

The [summary](bitmap-light-results.json) records the counts and worst cases.
The replay checks reference identity, neutral pairing, recipe version,
per-case error ceilings and group averages. Use new output directories.
To refit, use the calibration split only and a Python environment with
NumPy, SciPy and CPU PyTorch (tested with 2.16.0). The package ships the
fitted Metal constants. No Python runtime is needed by clients.

```sh
mkdir -p .tmp/light-fit
for study in gk3-sdr gk6-light; do
  .build/release/grading-compare "$PWD" ".tmp/light-fit/$study.json" \
    calibration light 0.75 --samples ".tmp/light-fit/$study" --study "$study"
done
python3 scripts/fit_bitmap_light.py .tmp/light-fit .tmp/BitmapLightFit.metalh
```
