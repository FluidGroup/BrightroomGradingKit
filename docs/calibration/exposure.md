# Positive Exposure calibration, version 3

## Frozen selection

Start: GradingKit `6f6b03876753b9d360b519303e1e310ef159efaa`, Brightroom
`dca5849f9bb69ab2c5cba3614b1b7fac94e94c8f` (unchanged). The 31-case replay
reproduced the prior Exposure and joint H/S results. H/S has large errors on
light surrounds, especially -100/+100 (response MAE 0.426203), while Exposure
+4 EV has 0.371036. Exposure is the bounded, pointwise improvement chosen here;
H/S requires separate spatial/interaction work, not a silent migration-baseline
replacement. All 45 frozen migration cases and their thresholds remain intact.

Selection uses only the five **positive-EV calibration** registrations in
`gk3-sdr`: the historical RGB overlap at +1, and RGB fit at +0.5/+1/+2/+4 EV.
They are repeated synthetic charts, not five independent images. Four negative
calibration cases are monitored, not fitted. Roles, assets, XMP, ICC and parent
relationships are unchanged. Capture: Lightroom Classic 16.0 / Camera Raw 19 /
PV15.4; embedded-ICC decoding of 16-bit ProPhoto RGB exports.

The version-2 curve applies a rational shoulder independently in linear P3.
Neutral ramps show an underestimated low/midtone gain, and channelwise mapping
leaves chromatic error. The replacement converts linear P3 to linear ROMM RGB
using the existing Bradford-adapted matrices, curves minimum/maximum channels,
and linearly interpolates the middle channel between them. It is an empirical
RGB transform, not a claim about Adobe's algorithm.

For positive EV, `g = 2^(1.5 * EV)` and
`f(x) = x*g / (1 + (shoulder/0.75)*(g^1.125 - 1)*max(x,0)^1.125)^(1/1.125)`.
The existing default shoulder remains 0.75; it now scales this new curve's
compression, not version-2 output. At zero shoulder the positive gain is
`2^(1.5 * EV)`. Custom shoulders are not Lightroom-calibrated. Negative EV keeps
the exact previous `2^EV` gain; zero is the host's exact neutral bypass. No new
runtime model or image resource is added. Exposure identity alone becomes
version 3 / `gk3-sdr-positive-exposure-v1`; other identities stay version 2.

Exploratory calibration-only optimization of gain exponent, curve power and
middle-channel interpolation gave approximately 1.51568 / 1.13443 / 0.99975
(positive-case response MAE 0.017350 on full images). A simpler fixed grid over
gain exponents 1.4/1.5/1.6 and powers 1/1.125/1.25 with full interpolation chose
**1.5 / 1.125**, positive-case response MAE **0.018076**. The grid and rejected
ablations are retained in the experiment report. Constants and the contract
were frozen before evaluating new validation output; validation is not an
optimization input. Baseline validation scores were already known historically.

New accuracy contract: fixed Lightroom-derived samples on macOS and iOS, plus
full-image calibration/validation replay with absolute and neutral-response
MAE separately. Aggregate limits are 0.035 calibration and 0.040 validation,
with no individual case allowed to exceed its version-2 error by more than
0.00001. These are engineering bounds, not a perceptual-equivalence claim.

Negative-EV, photographic, RAW, HDR, other Lightroom versions and arbitrary
combinations are not improved or validated by this study. Extended inputs and
alpha are retained without an 8-bit intermediate or clipping; numerical
headroom is not HDR accuracy. The two historical validation cases remain
historical validation, not a proven pristine holdout.

## Reproduce

Run from the repository root with Python 3.11+ and the existing
`tools/LightroomComparison/requirements.txt` dependencies. Use new paths outside
the checkout; commands refuse to overwrite outputs. No Lightroom app is needed.

```sh
python3 scripts/references.py verify
swift run grading-compare "$PWD" /path/to/new/calibration.json calibration exposure 0.75 \
  --calibration-samples /path/to/new/pixels
python3 scripts/calibrate-exposure.py /path/to/new/calibration.json \
  /path/to/new/pixels /path/to/new/grid.json
swift run grading-compare "$PWD" /path/to/new/validation.json validation exposure 0.75
python3 scripts/check-exposure-accuracy.py /path/to/new/calibration.json /path/to/new/validation.json
```

The fitting script rejects validation input. It reads only original input,
Lightroom target and neutral Float32 arrays, never GradingKit output. Its
optional `--fixture /path/to/new/samples.json` extracts the fixed 32×8 cell-center
samples used by `ExposureCalibrationTests`; it cannot overwrite an existing
fixture. The committed fixture has SHA-256
`8e7af493560f3a77b8f635c931c0e2f57c82a3db24590bfee6a5728434a76d05`.
Each case retains pixel indices, dimensions, EV, role, parent, input/target/neutral
hashes, requested and output XMP hashes, ICC hash, bit depth and process version.
Those 1,280 input/target/neutral RGB samples are test resources, not runtime
resources. Capture environment: macOS 26.6.2 / Xcode 26.6 (17F113), RGBAf in
extended-linear Display-P3. The fitting grid used Python 3.12 / NumPy 2.5.5;
the optional exploratory optimizer used SciPy 1.18.1 and seed 1. Runtime has no
Python dependency.

## Results and residuals

Full-image results, rejected grid/space/interpolation alternatives and all
31 before/after case records are in `exposure-v3-results.json`. Exposure's
absolute / response MAE becomes **0.026906 / 0.026887** for nine calibration
cases and **0.029284 / 0.029262** for two historical validation cases. This is a
74.2% / 46.8% response improvement. All six positive cases improve, all five
negative cases and twenty H/S cases are unchanged, and no selected case's MAE
or P99 worsens. At +4 EV the response P99 is still **0.476636**, despite MAE
falling from 0.371036 to 0.038238; averages do not guarantee low error everywhere.
The -1.3 EV validation response MAE remains **0.048559**.

macOS and iOS 26.5 Simulator passed the fixed-reference tests, all thirteen
registration routes, graph/export/video, partial installation, independent
configurations, context color-space checks, and the unchanged 45-case migration
contract. iOS document Undo/Redo passed. The original eight Light/four wheel
replays and 192 evidence guards passed. Full suites retain their unrelated
Grain/negative-Highlights failures; see `runtime.md`. No test or threshold was
removed or relaxed.
