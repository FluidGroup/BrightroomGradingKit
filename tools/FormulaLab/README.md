# Formula Lab

An offline study of 19 SDR controls and the optional RAW base. The [equations](EQUATIONS.md) and [reference implementation](formula.py) describe the same pipeline. This directory is outside the SDK targets. It changes no installed feature, public API, project file, XMP Lab preset or default RAW behavior.

The strongest results are Exposure, combined color, Color Mixer and Color Grading. Energy and detail controls benefit from measuring local neighborhoods. The largest unresolved issue is identifying the global white threshold and the spatial light field from an arbitrary source. The results support a selective port. They do not support switching every implementation together.

## Try the equations

From `tools/FormulaLab` use Python with NumPy and SciPy. The recorded version set was Python 3.13.18, NumPy 2.5.5 and SciPy 1.18.1. [Tests](test_formula.py) and evaluating the formulas require no Lightroom process, calibration images, GPU or network.

```sh
python3 -m unittest -v test_formula
python3 - <<'PY'
import numpy as np
from formula import apply

# Straight float linear Display P3, no alpha. Preserve negative and extended values.
x = np.linspace(0, 1, 1024, dtype=np.float32)[None, :, None]
rgb = np.broadcast_to(x * [1.0, 0.75, 0.4], (16, 1024, 3)).astype(np.float32)
edit = {
    "Exposure2012": 0.7, "Contrast2012": 15, "Highlights2012": -35,
    "Shadows2012": 20, "Vibrance": 30, "HueAdjustmentBlue": -10,
}
y = apply(rgb, edit)
print(y.shape, y[0, 512])
PY
```

Pass changes from the registered neutral as a mapping. The runner expects only controls the experiment models. It does not parse arbitrary XMP or infer defaults for a camera profile, Auto, masks, HDR, lenses, geometry, sharpening or noise reduction. [Field coverage](results/fields.csv) counts 81 distinct keys, including selectors and arrays, observed on both sides of the split. Appearance depends on the order. The chosen composition in [formula.py](formula.py) is

1. Incremental white balance and RGB calibration. With no intervening light edits the matrix can stay in the color pass.
2. Meter contrast, solve Highlights and Shadows together, then apply exposure, Whites, Blacks and contrast.
3. Texture, Clarity, Dehaze and the parametric curve.
4. Saturation, mixer luminance, Vibrance, mixer saturation and hue.
5. Master and channel point curves, color grading, post-crop vignette and grain.

These are experimentally chosen operations for comparison. A host is still free to repeat and order features. A combined pass cannot move effects through an intervening feature without changing their meaning. A production port would need explicit decisions on metering, image-space radii, cache lifetime and preview scaling.

## Measurement

The baseline is GradingKit `8fe81f3` and its pinned Brightroom `8094165`. [Render.swift](Render.swift) runs `GradingImplementation(bitmapLight: .joint)` through `FeatureRenderer`. Its authored order is primaries, EV, contrast, light, endpoints, Vibrance, Saturation, curves, mixer, wheels and spatial effects as applicable. Both the pixels and the order of a composite can change in this study. There is no claim that the two implementations have the same internal decomposition.

For one setting, let $I$ be the input, $M$ the candidate, $N$ the Lightroom neutral for that input and $R$ its Lightroom edit. [score.py](score.py) measures

$$
e=\frac{1}{|I|}\sum_{p\in I}\max_{c\in RGB}\left|(M-I)_{pc}-(R-N)_{pc}\right|.
$$

The unit is extended-linear Display P3 with white at 1. Lower is better. This difference of responses removes the neutral offset. The **absolute** column still includes it. **Parent** compares the incremental difference when a registered parent is an edit. **Response99** averages within-frame 99th percentiles. **WorstCase** is the largest mean frame error in the group. L* and CIE76 are diagnostics against the absolute reference. [report.py](report.py) uses equal weight per setting and also reports equal weight per unique input, averaging settings within each first.

| Population | Units | Current | Formula | Reduction |
|---|---:|---:|---:|---:|
| Comparable edits | 1,012 settings | 0.016580 | 0.009764 | 41.1% |
| Same edits, weighted by image | 112 inputs | 0.023921 | 0.021219 | 11.3% |
| Color controls and their combinations | 188 settings | 0.003274 | 0.000062 | 98.1% |
| Same color edits, weighted by image | 15 inputs | 0.003415 | 0.000134 | 96.1% |
| Existing repository studies alone | 391 settings | 0.006230 | 0.006148 | 1.3% |
| One previously captured developed photo | 40 settings | 0.016481 | 0.008524 | 48.3% |
| That photo without four EV plus light settings | 36 settings | 0.006455 | 0.006474 | −0.3% |

In the 1,012 comparable edits 769 improved, 239 worsened and 4 were identical. This is an intentionally uneven design with repeated settings on a few images. The input-weighted result is important. Comparison against the older corpus alone shows much less improvement and a regression for the combined light sliders. The [family comparisons](results/pairs.csv), [per-study results](results/validation.csv) and [repository-only comparison](results/main-pairs.csv) make this visible. Mean response and worst-case error need separate review.

### Per-control findings

| Control | Validation settings | Current | Formula | Observation |
|---|---:|---:|---:|---|
| Exposure | 41 | 0.021269 | 0.000243 | All 41 improved including shoulder cases |
| Contrast | 80 | 0.001211 | 0.000208 | Depends on global pivot |
| Highlights | 83 | 0.022991 | 0.012937 | Regression on the photo |
| Shadows | 83 | 0.010974 | 0.004325 | Regression on the photo |
| Whites | 160 | 0.034694 | 0.031385 | Split by sign before judging |
| Blacks | 26 | 0.002552 | 0.000804 | Negative extreme remains approximate |
| Parametric Curve | 47 | 0.000045 | 0.000045 | Existing math is already close |
| Point Curve | 19 | 0.000061 | 0.000061 | Natural cubic and refinement |
| Bitmap White Balance | 55 | — | 0.000949 | Incremental temperature and tint only |
| RGB Calibration | 39 | 0.000036 | 0.000050 | Slight regression. Shadow Tint measured separately |
| Saturation | 2 | 0.001553 | 0.000069 | Only one isolated test image |
| Vibrance | 2 | 0.000345 | 0.000050 | Same small isolated split |
| Color Mixer | 63 | 0.001318 | 0.000035 | 61 improved |
| Color Grading | 36 | 0.004564 | 0.000028 | 34 improved |
| Clarity | 45 | 0.018122 | 0.010786 | Separate softening and enhancement |
| Texture | 40 | 0.003360 | 0.001919 | Four covariance bands |
| Dehaze | 50 | 0.039895 | 0.005580 | All 50 improved. Cost remains unmeasured on device |
| Post-crop Vignette | 49 | — | 0.000034 | Two test images. Styles 1 and 2 share one model |
| Grain | 12 | 0.035737 | 0.003924 | **Different metric**, lag-correlation error |

Highlights and Shadows together went from 0.026746 to 0.018997 across 112 cases. Saturation plus Vibrance went from 0.015389 to 0.000054 across 15 cases. A light and color stack went from 0.025561 to 0.014039 across 12 cases. Primary plus parametric curve went from 0.000067 to 0.000082 across three cases. Shadow Tint was essentially inert across four bitmap settings.

Positive Whites still have a worst mean frame error of **0.458884** on a sparse target. Negative Whites went from 0.000963 to 0.000037. On an independent earlier [eight-case white-surround sweep](results/surrounds.csv), response worsened from 0.001273 to 0.034325. In a separate [diagnostic](results/inversion.csv), inferring the white threshold from another edit of the very same calibration chart reduces the positive Whites error from 0.004227 to 0.000073 on 141 settings. Supplying an inferred field likewise reduces joint light error from 0.011573 to 0.002795. Those diagnostics use information unavailable to an editor and are excluded from validation.

[Photo results](results/photo.csv) summarize a previously measured 6000×4000 developed image. The input pixel data and ICC profile were checked for equality across settings. The neutral repeat was verified. The four combined EV and light edits account for essentially the whole net gain. Joint light alone went from 0.020540 to 0.028870 on three edits. Clarity and Blacks also worsened slightly. One input is insufficient to establish photographic generalization.

## Provenance and exclusions

All charts use Lightroom Classic 16.0 or 16.1 on macOS, Process Version 15.4, 16-bit TIFF. [Study counts](results/studies.csv) include the SHA-256 of the corresponding normalized manifest. The five registered studies are `gk3-sdr`, `gk4-curves-primaries`, `gk5-contrast`, `gk5-contrast-meter` and `gk6-light` (2,194 rows). A separate local acquisition added 3,453 rows across six synthetic studies, plus eight excluded smoke rows. Every acquisition was prepared and registered using the repository's acquisition and audit functions. No photographs, catalogs, private paths or supplemental TIFFs are embedded in this directory.

| Accounting across 5,647 registrations | Count |
|---|---:|
| Calibration | 3,826 |
| Neutral controls | 661 |
| Inactive vignette requests excluded | 3 |
| Validation before checking for common inputs | 1,157 |
| Removed due to input SHA-256 present in calibration | 2 |
| Validation after removal | 1,155 |
| Incremental WB, including four primary combinations, without a matching current path | 59 |
| Post-crop controls compared only against an amount-only proxy | 49 |
| Grain with different noise seeds | 35 |
| Comparable edits after the three special groups are set aside | 1,012 |

Calibration and final validation have 507 and 117 unique source file hashes respectively. The duplicate gray input affected two contrast settings. There are also eight calibration sources with 32 positive Whites edits in `previous--packs--white-surrounds`, checked separately because the historical pack lacks the full audit. Its two validation sources and eight edits stay separate. Source hashes do not imply independent scene content. The fits select only calibration rows. Existing GradingKit samples and prior formula experiments informed the hypotheses. Validation results were inspected during development, including while checking exposure continuity and WB behavior. These are development results, not a blind estimate of accuracy in the field.

For relative WB, no `current` result is reported. The vignette proxy cannot represent the six controls. For grain, [score_grain.py](score_grain.py) uses a separate set of 12 noise and checker conditions with three held-out dimensions and size/roughness pairs. [Grain statistics](results/grain-statistics.csv) show mean error in the standard deviation falling from 0.006336 to 0.000052 and in detail retention from 0.047960 to 0.005046. Seed-specific RGB error is retained for auditing only.

## Reproduction

### Existing repository data

On macOS, with Xcode, Metal Toolchain and the Python dependencies above, run from this folder. The build uses GradingKit's own SwiftPM executable target. Start with a new absolute destination with space for uncompressed Float32 buffers (about 12 GiB for the existing data alone).

```sh
bash replay.sh /absolute/path/to/new-run
```

The default verifies the repository assets, renders the two baselines, evaluates the formulas, checks CPU and GPU agreement and produces `results/` under the destination. Expect 449 retained validation rows of which 391 are comparable. The [corresponding paired scores](results/main-pairs.csv) are included so this comparison can be reproduced without a new acquisition. Numerical differences across OS, Core Image and GPU versions are possible.

### Optional additional probes

A full run needs the registered local studies. Use a new root `$PROBES` and follow the [catalog and plug-in instructions](../../acquisition/README.md) in a separate research catalog. Each row below is an independent acquisition. Run the command with `prepare`, append `--catalog "$CATALOG"`, perform the prepared export in Lightroom and then use `register` in place of `prepare` without the catalog flag. The generated plug-in's menu item is labeled with the edition. Do not edit or import into any existing personal collection. The initial eight smoke edits are optional and never scored.

| Script and arguments for preparation | Edition | Rows |
|---|---|---:|
| `python3 challenge.py prepare "$PROBES/extra"` | formula | 583 |
| `python3 challenge.py prepare "$PROBES/extra" --fields` | formula-fields | 324 |
| `python3 challenge.py prepare "$PROBES/extra" --balance` | formula-balance | 234 |
| `python3 scenes.py prepare "$PROBES/extension"` | formula-scenes | 1,090 |
| `python3 ranges.py prepare "$PROBES/ranges"` | formula-ranges | 581 |
| `python3 metering.py prepare "$PROBES/meter"` | formula-meter | 641 |

```sh
bash replay.sh "$NEW_RUN" "$PROBES"
export LAB="$NEW_RUN/data"
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
python3 refit.py "$NEW_RUN/refit"
```

The supplemental directories are independent of the repository's canonical catalog. `$NEW_RUN` must be a new absolute directory. Allow roughly 45 GiB for scratch buffers in a full replay. Re-exporting with a different Lightroom version can change metadata, registration digests and measured behavior. [refit.py](refit.py) writes a fresh coefficient directory and compares all ten SDR sets against the checked-in values. Run this entry point to avoid overwriting the frozen coefficients. Single `fit_*.py` entry points are for model development and write into the active coefficients directory.

### Metal comparison

[Metal](Metal/) contains experimental Core Image programs, compiled separately from the SDK. The five-control color feature and the Whites/Blacks feature derive their per-edit constants in Swift. Positive Whites still needs one estimated headroom scalar per input. For exposure, WB, contrast, parametric curve and vignette, [prepared.py](prepared.py) supplies a small set of uniform vectors. It reads only the settings and, for exposure and contrast, the source image. There is no per-image reference texture. CPU evaluation of the remaining spatial controls is a reference for the equations, and provides no evidence about mobile execution cost.

[Parity](results/parity.csv) compares GPU against CPU on applicable validation inputs including the two overlapping contrast settings. This tests arithmetic independently of the Lightroom measurements. The vector stress test covers 113 settings with transparent, premultiplied, near-gray, saturated and extended pixels. The largest difference was 0.0000432. Both macOS and iOS 17 shaders compiled. Runtime measurements were made on the Mac.

[Export measurements](results/export.csv) use only the five-control color edit in [Run.swift](Metal/Run.swift), two 12 MP Apple ProRAW inputs, and 2× interpolation in each dimension for the larger test. Release, M5 Pro, 64 GB, Xcode 27.2. A fresh process for each input, scale, material and variant rotates all six orders. Each process measures the first and six subsequent calls. These 1,008 samples compare a lazy RAW graph and a materialized half-float input. The timed operation includes effect construction and the standard `ExportRenderer` CGImage output. The initial RAW object creation, cached input preparation and JPEG encoding are outside the timer. Process peak footprint from `/usr/bin/time -l` includes preparation. RSS is reported separately. Fusion changes execution order and math together.

| Input | First ms, current → formula | Warm ms | Process peak MiB |
|---|---:|---:|---:|
| RAW graph, native 12 MP | 126.68 → 101.32 | 43.17 → 35.88 | 1309.7 → 1082.1 |
| RAW graph, enlarged 48 MP | 177.91 → 130.48 | 92.82 → 62.86 | 1522.2 → 1316.3 |
| Cached, native 12 MP | 70.72 → 35.97 | 11.32 → 8.20 | 1172.9 → 1172.7 |
| Cached, enlarged 48 MP | 140.69 → 88.34 | 52.49 → 35.92 | 1593.9 → 1593.5 |

```sh
python3 Metal/benchmark.py results/export.csv
python3 Metal/benchmark.py "$NEW_RUN/export.csv" \
  --library "$NEW_RUN/metal/Color.metallib" --sources "$DNG1" "$DNG2"
```

### RAW

[raw_base.py](raw_base.py) and [Raw/emit.py](Raw/emit.py) study a separate checkout of GradingKit at `9af83ff` (ProRAW draft #10). They approximate the profile curves in the existing unboosted linear RAW recipe. In the render trial no custom `linearSpaceFilter` was supplied. The configured decoder, embedded-profile policy, exposure and joint RAW light regression are unchanged. The [model description](EQUATIONS.md#existing-joint-raw-response) includes this regression and the 12×27 field it still constructs. Decoding, image-specific WB and sensor highlight reconstruction remain outside this model.

[RAW results](results/raw.csv) cover one Leica DNG and two Apple ProRAW files. A 60-job replay includes three verified repeats. All 60 control renders with the table matched the prior baseline pixel-for-pixel. Develop at full resolution, then downsize each dimension to one quarter for comparison. The averages below each include three base EV states and 16 edited states. Differences are in L*. One Apple file contributed to the original calibration and both show the same scene. These scores test fidelity to #10, with limited evidence of generalization.

| Input | #10 vs Lightroom | Formula vs Lightroom | Formula vs #10 |
|---|---:|---:|---:|
| Leica DNG | 1.547656 | 1.548484 | 0.008664 |
| Apple 1 | 1.342277 | 1.340715 | 0.023510 |
| Apple 2 | 1.397671 | 1.397925 | 0.022666 |

For the curve fit alone set `GK` to a local checkout of #10. For a complete replay `REPLAY` also needs the original private DNGs, six-column `cases.tsv` (camera, source path, Highlights, Shadows, exposure, key) and aligned float references in `pixels/<camera>-<key>-{A,R}.bin`. The DNGs and private references are intentionally absent here. Run the release build in the bitmap replay first.

```sh
export GK=/absolute/path/to/proraw-checkout
export RAWLAB="$NEW_RUN/raw"
python3 refit.py "$NEW_RUN/refit-all" --raw-source "$GK/Sources/BrightroomGradingKit/Kernels/RAWLightKernels.metal"
bash Raw/build.sh
for variant in table analytic; do
  "$RAWLAB/raw-replay" "$RAWLAB/$variant.metallib" "$REPLAY/cases.tsv" "$RAWLAB/$variant"
done
python3 Raw/score.py "$REPLAY" "$RAWLAB"
```

The refit command uses the same full supplemental chart input and environment as above. The original Metal source is read only. Both compiled libraries and the temporary replacement source go under `RAWLAB`.
