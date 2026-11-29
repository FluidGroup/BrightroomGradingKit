# Negative Blacks: black-point curve or slider interpolation?

**Keep the measured LUT knots.** On the primary −50 RGB chart, even interpolating
the *Lightroom pixels themselves* halfway between −25 and −75 leaves response
MAE 0.006188. Fitting compact black-point curves first and then doing the same
interpolation gives 0.006421. The slider law matters even with perfect endpoint
images. These errors do not add linearly; their difference is not an estimate
of an irreducible curve-fitting error.

## Design

- Existing frozen `gk3-sdr` developed-RGB SDR calibration only. Four grouped
  folds: omit **every** input at one strength. Train on the three remaining RGB
  charts only; no surround enters fitting. At −50 and −100, score the RGB chart
  and both dark and light surrounds. At −25 and −75 only the RGB chart exists.
  Zero is the identity, not a fitted reference. −100 is extrapolation.
- This is cross-validation *within calibration*, not new independent evidence:
  the same base RGB chart appears at all strengths, and all strengths were used
  in the previous study. The historical validation samples (including −37)
  are neither loaded nor scored. No new captures, role/provenance changes or
  runtime/identity changes.
- Fit each training anchor's unique 1,024-level gray ramp to the three-parameter
  curve below. On 8,192 evenly spaced RGB pixels fit two linear endpoint
  corrections in linear ROMM RGB. Each correction is
  `(H-L)*(a0+a1*L+a2*H)`, with L/H the min/max channels. Interpolate the middle
  channel by its original position between the extrema, then convert back to
  linear Display-P3. Each fitted strength has **9 coefficients**.

```text
u = max(0, (sqrt(x) - b)/(1-b))
C(x) = [u * (1 - depth * (1-u)^recovery)]²
```

On nominal [0,1] gray, `b²` is the black clipping point, depth controls the
additional darkening, and recovery controls its roll-off toward white. This is
a candidate parametrization, not Adobe's formula.

1. **Curve + interpolation**: blend the per-strength model predictions. Test
   linear and quadratic Lagrange interpolation on the nearest 2/3 strength
   anchors (including zero, weaker first for ties).
2. **Interpolation alone**: apply the same weights to the training chart's
   full per-pixel target−neutral deltas, then add to the matching input.
   Require identical decoded input and neutral arrays. Diagnostic for the
   repeated RGB chart only; not a usable rendering model for arbitrary images.
3. **Power-weight follow-up**: after inspecting the first two diagnostics, try
   a monotone slider coordinate `s^p`. In each fold fit one exponent on training
   gray ramps alone: minimize mean squared error at each *interior training*
   strength when interpolating its two neighbors. Use the fitted exponent to
   weight the two nearest anchors in the omitted-strength prediction. Also test
   this one change on **installed LUT endpoint renders** at −75, the only
   non-knot in this set. This follow-up is exploratory; coefficients do not
   use the omitted targets, but the development cases are not a blind test.

All scores use all 262,144 pixels per image (apart from named subgroups);
per-pixel error = maximum absolute RGB component difference in extended-linear
Display-P3 (white = 1). Absolute error compares output with target. Response
compares output−input with target−matching neutral. Means/P99 are computed per
image, then averaged unweighted across images. Dark gray: neutral input with
maximum linear component ≤0.05 and channel spread <0.000002.

## Primary fold: omit −50

| −50, all 3 inputs | Absolute MAE | Response MAE | Response P99 |
| --- | ---: | ---: | ---: |
| Shipped LUT (contains −50 knot) | 0.000109 | 0.000022 | 0.000162 |
| Curve + linear | 0.003055 | 0.003011 | 0.009463 |
| Curve + quadratic | 0.001709 | 0.001662 | 0.004822 |
| Curve + power | 0.001372 | 0.001338 | 0.004760 |

The LUT is an incumbent accuracy target, **not** a held-out fit: −25, −50 and
−100 are measured strengths in its resource. Removing a strength from the
experimental model does not remove it from the installed LUT.

| −50, response MAE | RGB chart | Dark surround | Light surround |
| --- | ---: | ---: | ---: |
| Shipped LUT | 0.000041 | 0.000008 | 0.000016 |
| Curve + linear | 0.006421 | 0.001095 | 0.001516 |
| Curve + power | 0.002537 | 0.000915 | 0.000561 |
| Reference pixels + linear | 0.006188 | — | — |
| Reference pixels + power | 0.001669 | — | — |

Changing only the weights improves the RGB error on identical measured
endpoints. The remaining gap between reference+power and curve+power means
that the compact curve/color representation is not exact either.

## Other folds and the production-relevant −75 interval

| Omitted strength | Inputs | LUT response MAE / P99 | Curve + power response MAE / P99 |
| --- | ---: | ---: | ---: |
| −25 | 1 | 0.000038 / 0.000335 | 0.004126 / 0.007107 |
| −75 | 1 | 0.012176 / 0.026020 | 0.007058 / 0.021969 |
| −100 (extrapolation) | 3 | 0.000071 / 0.000329 | 0.007293 / 0.031434 |

The compact power-weighted curve worsens both response MAE and P99 on **7/8**
cases versus the shipped LUT; the sole improvement is −75. Do not roll it out.

At −75, the shipped renderer blends its existing −50 and −100 endpoints 50:50.
Blending the corresponding installed renders in Python reproduces its whole-chart
MAE and P99 to six decimals. Fitting the exponent without −75 gives p=2.36045,
or 61.21% −50 and 38.79% −100. **With these same installed endpoints**, absolute
MAE goes 0.012206 → 0.005617, response MAE 0.012176 → 0.005587 and response
P99 0.026020 → 0.012291. But dark-gray response MAE **worsens** from 0.001232
to 0.002234. The evidence for this reweighting is one RGB chart, no −75 surround.

The narrow next question is whether near-black and chromatic pixels require
different interpolation weights, while leaving stored strengths untouched.
Test that against a genuinely unused strength/input before adoption. Neither
this result nor the extrapolation establishes photographic, RAW/HDR, combined
slider, or GPU fidelity.

## Reproduce

Use the verified calibration sample export from the [first study](tonal-formulas.md).
Only the Blacks calibration manifest and its sample directory are required.
The script verifies the archived manifest and negative-Blacks input, target,
neutral and installed-render hashes against the recorded first-study provenance;
it fails closed for a different export. The manifest retains case IDs, ICC/XMP,
parent and asset hashes. [Results](negative-blacks-folds.json) record fold IDs,
coefficients, weights and all per-case metrics, including unsuccessful variants.

```sh
python3 scripts/references.py verify
python3 scripts/negative-blacks-folds.py "$sample_root" "$fresh_output"
python3 -m unittest discover -s tests -p 'test_tonal_formulas.py'
```

Python 3.12, NumPy/SciPy as in the first study; output is exclusive-create.
No calibration images or fitted candidates are bundled with the runtime.
