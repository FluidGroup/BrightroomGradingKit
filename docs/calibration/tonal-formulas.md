# Compact formulas for Blacks and negative Whites

## Decision

Research only: **do not replace the runtime tables yet**. Compact formulas are
possible, but the selected candidates do not preserve the existing accuracy.
Negative Blacks is promising at the unused −37 setting: all three validation
inputs improve in mean response error. However, its RGB validation P99 worsens,
and seven of eight calibration inputs regress in MAE. Positive Blacks and
negative Whites remain worse on the validation RGB chart.

No runtime calculation, identity, calibration resource, migration fixture or
threshold changes. The Swift comparison tool exports reference/baseline samples;
the formulas run in Python/NumPy, not in the app or a Metal shader.

## Evidence and selection

- Fixed `gk3-sdr` exports, Lightroom Classic 16.0 / Camera Raw 19 / PV15.4,
  embedded ICC and 16-bit output; corpus verification passed 1,387 registrations
  and 3,616 hashes. No new Lightroom capture.
- Three families: positive Blacks, negative Blacks, negative Whites. Each uses
  eight calibration cases and three historical validation cases: 24 / 9 total.
- Calibration: RGB fit chart at magnitudes 25/50/75/100; dark and light surrounds
  at 50/100. Validation: separate RGB chart, middle surround and validation
  surround at +63 Blacks or −37 Blacks/Whites. Roles and parent/neutral links
  are unchanged. These are historical labels, not a newly acquired blind test.
- Gray fitting uses 1,024 distinct neutral input levels per RGB calibration
  strength. Selection and color fitting use 8,192 deterministic evenly spaced
  pixels per calibration case, equal case weighting. Final evaluation uses all
  262,144 pixels per image. Validation output never enters fitting or selection.
- Explored five-/seven-coefficient beta-shaped curves and 12-/24-coefficient
  polynomial curves; P3/ROMM, channelwise/extrema/scale/offset mappings; optional
  chroma-dependent endpoint corrections. All 356 candidate scores, including
  rejected non-monotone curves, are retained in `tonal-formula-models.json`.
- Lowest calibration mean response error among candidates passing a sampled
  gray monotonicity gate wins. The gate checks 4,097 levels at 101 strengths;
  it is not a continuous-domain proof or a color-gamut safety guarantee.

The pre-validation freeze has SHA-256
`973dce63ce89be5ba513406f2dbb42cd45f0c951fcfb482fc5736116f7431cb3`.
The consolidated reproducer subsequently generated exactly the same selected
coefficients. The committed model records that freeze, source sample hashes and
all candidate scores. `tonal-formula-results.json` links the model/script hashes,
corpus manifests, source/target/neutral/XMP/ICC provenance and per-case metrics.

## The selected formula

For slider magnitude `s = abs(amount)/100` and a scalar linear-light component
`x` inside `[0,1]`, all selected gray curves have this form:

```text
u = x^(1/gamma)
C(x,s) = max(0, x + x*(1-x) * sum(j=1..3, i=0..7, c[j,i]*s^j*u^i))
```

There are 24 fitted gray coefficients per family. `gamma` is 1 for Blacks and
1.8 for negative Whites. This is a compact polynomial approximation, not a
recovered Adobe formula or a reduction to a few perceptually named parameters.
The simpler beta curves did not achieve sufficient RGB accuracy.

RGB is converted from linear Display-P3 to linear ROMM RGB. Let `L` and `H` be
its minimum and maximum components. Two polynomial corrections depend on chroma:

```text
Dq(L,H,s) = (H-L) * sum(k=1..2, i+j<=d, a[q,k,i,j]*s^k*L^i*H^j)
low  = C(L,s) + Dlow(L,H,s)
high = C(H,s) + Dhigh(L,H,s)
out[channel] = low + (rgb[channel]-L)/(H-L) * (high-low)
```

For `H == L`, use the gray curve directly. Convert the result back to P3.
The chroma term vanishes on gray and at zero strength. It encodes relationships
between RGB components, not interactions between different sliders.

| Family | Chroma degree | Total fitted coefficients | Float32 coefficient payload |
| --- | ---: | ---: | ---: |
| Positive Blacks | 2 | 48 | 192 bytes |
| Negative Blacks | 1 | 36 | 144 bytes |
| Negative Whites | 2 | 48 | 192 bytes |

The three candidates need 528 bytes of fitted Float32 coefficients, excluding
code, matrices and serialization. This is **not a measured app-size reduction**.
The current 5,424,365-byte `TonalPointCalibration.lzfse` is shared with positive
Whites and remains unchanged; these candidates would not remove it in full.
Float32 NumPy evaluation differs from Float64 by at most 0.00002603 on these
samples. That is not an iOS/Metal precision or performance measurement.

## Full-image results

Errors are per-pixel maximum absolute RGB component differences in
extended-linear Display-P3, nominal white = 1 (not a percent or Delta E).
Response error subtracts each engine's change from its matching neutral/input:
`(candidate-input) - (Lightroom-target-Lightroom-neutral)`.
Tables use unweighted means of per-case metrics; P99 is calculated per image.

| Family | Split / cases | Absolute MAE: LUT → formula | Response MAE: LUT → formula | MAE regressions |
| --- | --- | --- | --- | ---: |
| Positive Blacks | Calibration / 8 | 0.000168 → 0.002663 | 0.000115 → 0.002634 | 7 |
| Positive Blacks | Validation / 3 | 0.000336 → 0.001821 | 0.000298 → 0.001815 | 3 |
| Negative Blacks | Calibration / 8 | 0.001639 → 0.002219 | 0.001561 → 0.002208 | 7 |
| Negative Blacks | Validation / 3 | 0.001067 → 0.000570 | 0.001031 → 0.000540 | 0 |
| Negative Whites | Calibration / 8 | 0.000995 → 0.003219 | 0.000944 → 0.003195 | 5 |
| Negative Whites | Validation / 3 | 0.000458 → 0.001105 | 0.000449 → 0.001083 | 1 |

A regression means formula response MAE exceeds the LUT's by more than 0.00001.
For negative Blacks, validation mean response MAE falls 47.6%, but mean P99
increases 0.001716 → 0.001838. Its RGB chart alone changes from P99 0.002216
to 0.003421. The existing LUT is especially accurate at stored strength knots;
its sparse strength interpolation is a useful next investigation target, not
grounds to replace those accurate knots with the current polynomial.

The chroma corrections reduce sampled calibration MAE versus gray-curve extrema
mapping from 0.010028 → 0.002578 (positive Blacks), 0.002472 → 0.002183
(negative Blacks), and 0.009471 → 0.003001 (negative Whites). A good gray fit
alone does not explain color rendering. This evidence does not identify Adobe's
internal color model, nor prove that a smaller formula cannot do better.

## Limits and next decision

No photographic, RAW, HDR, alpha, GPU throughput, video stability or cross-SDK
formula validation. Selected formulas are not an approved extended-range policy.
No validation-based tuning occurred. All original migration tests remain intact.

This experiment measures standalone controls under different backgrounds, not
Whites/Blacks parameter coupling. The new corpus's two combined tonal recipes
include positive Whites, Exposure, Contrast and H/S simultaneously. They do not
isolate the negative-Whites/Blacks interactions studied here; the current replay
adapter also does not implement Contrast. No ignored-parameter combined render
is counted as a success. Pair-isolated references or a fully supported joint
comparison are needed before claiming interaction fidelity.

Keep the LUTs. The next bounded experiment is a structured negative-Blacks curve
or compact piecewise curve with explicit toe/clipping and strength interpolation,
retaining color accuracy and P99 as acceptance criteria. Reusing these validation
results for future design decisions would make them development evidence; obtain
additional held-out strengths/inputs before making a new generalization claim.

## Reproduce

The follow-up [negative Blacks strength ablation](negative-blacks-folds.md)
separates error from fitting the tone curve from error introduced by
interpolating between slider settings. It does not reuse −37 as a holdout.

Use macOS/Xcode and Python 3.12 with NumPy 2.5.5 and SciPy 1.18.1 for the recorded
fit. SciPy is a research-only fitting dependency, imported lazily; it is not an
app dependency or needed by the formula unit tests/evaluator.

```sh
python3 scripts/references.py verify
swift build --product grading-compare
root=/absolute/path/to/new-tonal-experiment
mkdir "$root"
for control in blacks negative-whites; do
  .build/debug/grading-compare "$PWD" "$root/$control-calibration.json" \
    calibration "$control" 0.75 --samples "$root/$control-calibration"
done
python3 scripts/tonal-formulas.py fit "$root" "$root/model.json"
# Freeze model.json before producing/inspecting validation output.
for control in blacks negative-whites; do
  .build/debug/grading-compare "$PWD" "$root/$control-validation.json" \
    validation "$control" 0.75 --samples "$root/$control-validation"
done
python3 scripts/tonal-formulas.py evaluate "$root" "$root/model.json" "$root/results.json"
python3 -m unittest discover -s tests -p 'test_tonal_formulas.py'
```

Outputs refuse overwrites. Fitting rejects validation rows even if a file is
renamed to look like calibration. Evaluation checks calibration sample hashes
against the frozen model. Machine/SDK decoding differences may change raw sample
hashes; a fresh machine should perform its own full fit/freeze/evaluate sequence.

Local checks: 11 formula tests, unchanged Exposure accuracy replay and its six
gate tests, and seven adapter tests passed. The Swift comparison executable
built and rendered all 33 selected cases. This research-only follow-up introduces
no runtime or iOS implementation to validate; existing integration CI remains
the check on the unchanged renderer.
