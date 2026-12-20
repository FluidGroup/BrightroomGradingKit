# Target coverage and next acquisition

Scope requested 2026-11-15: Exposure, Contrast, Highlights, Shadows, Whites, Blacks, Point Curve (master/R/G/B), Parametric Curve, White Balance, Vibrance, Saturation, Color Mixer, Color Grading, Texture, Clarity, Dehaze, post-crop Vignette, Grain and Color Calibration (RGB Primary Hue/Saturation and Shadow Tint).

This is an inventory of the selected synthetic corpus, not a claim of matching Brightroom output. Values below are authored values in the retained manifests. Inspect resolved output settings/audits before using a case for fitting. A compound recipe is not evidence for each control independently. Historical validation cases must stay validation cases.

## Follow-up measurements

[Bitmap light](docs/calibration/bitmap-light.md) covers 435 calibration
settings, 114 validation settings and 21 neutral controls. It measures
both signs of Highlights and Shadows alone and all four sign combinations
together. It does not establish their interaction with Exposure or Contrast.

[The two contrast studies](docs/calibration/contrast.md) isolate
`Contrast2012` across different gray levels, spatial patterns and colors in
Lightroom Classic 16.1. They add 228 calibration settings, 70 held-out
settings and 165 matched neutral controls. The comparison also covers 23
single-control settings in `gk3-sdr`. Interactions with the other Light
controls and the RAW pipeline remain open.

[The 16.1 study](docs/calibration/curves-and-primaries.md) adds 140
parametric-curve and 42 calibration-panel measurements for model development,
57 held-out measurements and two neutral controls. The validation chart
includes non-default splits, six primary controls, three compound settings
and two separate Shadow Tint diagnostics. The supported runtime calculations
operate on developed SDR RGB. Camera-dependent Shadow Tint, photographic
generalization, RAW and HDR still need separate evidence.

## Existing evidence

| Target | Available selected evidence | Acquisition gap |
| --- | --- | --- |
| Exposure | Single RGB-chart sweeps at −2, −1, +1, +2 EV | Independent intermediate EVs; extended-range inputs/output if supporting HDR |
| Contrast | RGB-chart −100, −50, +50, +100 | Intermediate held-out strengths; alternative histograms to detect image dependence |
| Highlights | −50 on two surround charts, marked validation; −11 in a compound Light recipe | Both signs and full strength sweep, calibration charts, separate held-out contexts |
| Shadows | +50 on two surround charts, marked validation; +30 in a compound Light recipe | Both signs and full strength sweep, calibration charts, separate held-out contexts |
| Whites | +25/+50/+75/+100 on varied surrounds; −22 occurs only in a compound recipe | Negative standalone sweep and independent contexts; preserve old surround validation |
| Blacks | −50/+11/+50 standalone RGB chart; +11 in compound Light | Endpoints, intermediate strengths, varied surrounds and held-out contexts |
| Point Curve: master/R/G/B | Each channel independently bent up/down at midpoint in v2; earlier master, endpoint and combined RGB shapes | Off-center knots, asymmetric/S curves, endpoint lifts/clips, isolated channel endpoints, independent held-out shapes |
| Parametric Curve | All four regional controls at signed strengths; boundary moves with an active curve | Combined controls, boundary interactions and unseen held-out settings/inputs |
| White Balance | Developed-TIFF IncrementalTemperature ±50 and IncrementalTint ±50 | Temperature/tint combined and intermediate settings; decide developed-RGB semantics versus RAW Kelvin/tint |
| Vibrance | −100/−50/+50/+100 on RGB lattice | Chromatic/neutral and skin-like patches, intermediates, combined Saturation |
| Saturation | −50/+5/+50 standalone RGB lattice | ±100, intermediate sweep, out-of-gamut/extended range policy, held-out lattice |
| Color Mixer | 8 bands × H/S/L × ±50, plus several multi-band held-out recipes | Endpoints/intermediates, overlapping bands and simultaneous H/S/L; hue-boundary validation |
| Color Calibration | RGB Primary Hue/Saturation and Shadow Tint, each independently at −50/+50 on the RGB chart (14 cases + neutral in `replay--calibration`) | Endpoints/intermediates, primary-to-primary interactions, Shadow Tint on low-luminance colored/neutral ramps, interactions with WB/Mixer/Grading, held-out colors/strengths |
| Color Grading | Four wheels, luminance, balance/blending; historic held-out grading recipes | Systematic hue/strength sweep per wheel, blending/balance interactions, original training acquisition if reproducing existing binary |
| Texture | Signed strengths, RGB chart and frequency inputs at two widths | Multiple spatial scales/resolutions, independent frequencies, intermediates |
| Clarity | −100/−50/+4/+50/+100 on RGB chart | Controlled edges/ramps and surround variations, scale/resolution and held-out strengths |
| Dehaze | −100/−50/+9/+50/+100 on RGB chart | Independently varied distributions and color/haze charts, held-out strengths |
| Vignette | Post-crop amount −60/−2/+50; midpoint, roundness, feather, highlight and style changes at active −60 | All intended styles, positive/negative amount sweep, aspect ratios/crops and controlled highlight positions |
| Grain | Amount 20/50/100; Size 10/65/90 and Frequency 10/50/90 at Amount 20 | Repeated identical exports, uniform/tonal planes, resolution and multi-axis interactions; statistical rather than exact pixel match |

The retained geometry study also has lens `VignetteAmount`/`VignetteMidpoint`. Those are separate controls from post-crop Vignette and must not be merged into one reference family.

The subset does not preserve every original training chart used to build the existing `.bin`/`.lzfse` resources. A portable comparison corpus and byte-identical regeneration of every existing calibration model are different deliverables. Do not claim the latter from this import.

## Acquired 2026-11-15

`acquisition/plan.json` now defines 920 conditions over 15 synthetic sources. The 8-condition smoke capture and all 920 full conditions have been exported by Lightroom Classic 16.0, audited and registered as `gk3-smoke` and `gk3-sdr`. See `acquisition/README.md` for normalization records and `studies/gk3-sdr/target-coverage.json` for current per-target coverage. The table above describes the historical subset before this acquisition; it is retained as the basis for the new plan.

## Acquisition design

1. **Freeze a common developed-RGB SDR baseline.** Select the installed Lightroom Classic/process version explicitly, tagged 16-bit input/output, fixed ICC and all non-target controls neutral, no resize/output sharpening. Re-export a small overlap with historical references to detect version drift. Do not silently mix capture versions.
2. **Generate a reusable chart suite.** RGB lattice with dense neutral/low-chroma ramps; colored ramps; uniform planes; identical patches under dark/light surrounds; controlled histograms; edges and multiple spatial frequencies; vignette planes/highlight patterns with multiple aspect ratios. Use input generators and freeze their resulting bytes/hashes. Keep a separate held-out lattice, surrounds and frequencies.
3. **Fill the tonal gaps first.** For Highlights/Shadows/Whites/Blacks acquire standalone values −100/−75/−50/−25/0/+25/+50/+75/+100 on fitting charts. Use distinct intermediate values and inputs for validation. Add measured pair interactions (especially negative Highlights with positive Shadows), then combined Exposure/Contrast/tone cases. Avoid an exhaustive all-control Cartesian product.
4. **Sweep the other scalar and color controls.** Extend existing sparse sweeps; hold out intermediate strengths, hues and multi-control recipes. For WB on developed TIFFs use incremental controls and label their units. RAW Kelvin/tint, camera profile and demosaicing require a separate optional RAW corpus; a Kelvin label cannot be treated as an equivalent TIFF slider value.
5. **Color Calibration.** Preserve `RedHue`, `RedSaturation`, `GreenHue`, `GreenSaturation`, `BlueHue`, `BlueSaturation` and `ShadowTint` as their own parameter family, distinct from Color Mixer. Extend each standalone sweep to endpoints/intermediates, then test primary-to-primary and WB/Mixer/Grading interactions. Include dense dark neutral/colored ramps for Shadow Tint and a separate held-out lattice. Keep process version and embedded profile fixed; developed-RGB evidence does not establish RAW camera-profile equivalence.
6. **Curves and spatial effects.** Acquire master and each RGB channel separately before combined curves; regional controls with active curves while moving splits. Use spatial charts for Texture/Clarity/Dehaze, aspect ratios and bright regions for Vignette, repeated identical exports plus noise statistics/power spectra for Grain. Repeats measure export determinism rather than assuming an Adobe seed is controllable.
7. **Register and audit exports.** Keep exact input, authored XMP, actual resolved output XMP, ICC, dimensions/depth, case/parent IDs, roles/splits and SHA-256. Check all non-target controls too. Keep rejected/normalized requests as diagnostics outside fitting data. Compare the exact same decoded input, not separate Adobe and Apple RAW development.

Start with the existing corpus; new Lightroom exports should target measured gaps or residuals. The new capture completes this finite plan, not every possible control combination. RAW Kelvin/tint, HDR, photographic generalization and additional crop/scale interactions remain separate follow-up scopes. No photograph is required for this synthetic acquisition; a small optional private photo holdout can later assess real-image generalization.
