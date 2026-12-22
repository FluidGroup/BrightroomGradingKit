# Feature implementations

`GradingImplementation` is a passive set of per-Feature calculations. The host
installs them into Brightroom's setup; Brightroom continues to own all editing,
composition, preview, export and video execution.

```swift
var setup = AdjustmentRendering.Setup()
GradingImplementation().install(into: &setup)
let rendering = setup.makeRendering()

let image = try FeatureRenderer(adjustmentRendering: rendering)
  .makeImage(from: source, feature: ExposureFeature(ev: 1))
```

For partial installation, use a typed property such as
`setup.replace(ExposureFeature.self, with: grading.exposure)`.
`Examples/EditorHost/GradingEditor.swift` uses one configuration for both the
existing editor and document export. Its toggle changes no Feature value or
undo history.

## RAW input

Use [`makeRAWImage(from:highlightsShadows:linearSpaceFilter:)`](docs/calibration/raw-light.md)
on a configured `CIRAWFilter` to evaluate exposure, highlights and shadows
together before the SDR tone curve. Pass the resulting lazy image to
Brightroom with the remaining features. The host chooses this development
explicitly for preview and export. Installing the feature implementations
leaves the document's standard RAW development unchanged.

## Installed calculations

| Feature | Calculation |
| --- | --- |
| Exposure | Calibrated positive-EV curve in linear ROMM RGB, preserving the middle channel's position between extrema; default shoulder 0.75. Negative EV retains gain. |
| Contrast | Image-dependent pivot and separate positive and negative curves. [Measurements, cost and limitations](docs/calibration/contrast.md). |
| Saturation | Measured RGB response atlas |
| Vibrance | Independent Lightroom Classic SDR response at nine amounts, including zero. [Capture, validation and reproduction](docs/calibration/vibrance.md). |
| ParametricCurve | Four overlapping regions with three movable splits. [Measured tone model](docs/calibration/curves-and-primaries.md). |
| ColorCalibration | Six RGB primary hue and saturation controls in a fitted linear domain. Shadow Tint is preserved as a parameter and has zero response in this developed-RGB approximation. |
| Highlights, Shadows | Original spatial model by default. XMP Lab selects [bitmapLight .joint](docs/calibration/bitmap-light.md) |
| HighlightsShadows | The legacy model applies Shadows then Highlights. The joint model evaluates both controls on the same input |
| Whites, Blacks | [Formula](docs/compact-tonal-points.md) for negative Whites and positive Blacks by default, calibrated response otherwise |
| ColorMixer | Original measured eight-band response |
| ColorGrading | Original measured channel curves and global response |
| Clarity, Texture, Dehaze | Original calibrated spatial/detail/scene calculations |
| Grain.CameraRaw | Original measured size/roughness/amount mapping with the authored seed and context scale |

The installer does not replace ordinary `GrainFeature`. Its slot remains
available to hosts. Other Brightroom types retain their standard recipes.
Put Color Calibration before Parametric Curve to match the measured order.
The four `lightroomAmount:` convenience initializers convert units. The
host's setup selects the implementation. For example, use
`ContrastFeature(lightroomAmount: -8)` for an XMP `Contrast2012` of −8.
To install only this calculation, call
`setup.replace(ContrastFeature.self, with: grading.contrast)`.

The old backend-wide protocol and per-Feature algorithm selectors are gone.
See Brightroom's `docs/adjustment-rendering.md` for the typed setup, coverage,
API migration and preview/export/video/cache routes. Brightroom's standard
calculations are now lightweight, not calibrated substitutes.

## Resources, errors and identity

The seven original models, their readers and specialized Swift/Metal moved here without
changing model bytes. They total **16,984,622 bytes / 16.20 MiB**, plus compiled
kernels. The additional Vibrance atlas occupies 3,442,267 bytes. The primary
model uses 257 compiled samples expanded to a shared 32 KiB table on first use.
Contrast reuses this table and reduces a guide of up to 512 pixels on its
long side to a single cached statistic. Nonzero contrast reads the entire
feature input even when rendering a tile. Zero bypasses the measurement.
Parametric Curve is analytic. [Provenance and hashes](calibration-provenance.md) distinguish migration
parity from Lightroom fidelity.

Only `Sources/BrightroomGradingKit` and its compiled kernels (plugin-generated
metallibs, or a Tuist host's `default.metallib`) belong to the runtime product.
The example, comparison executable, frozen test output and
`tools/LightroomComparison/`, `docs/calibration/` and the
`assets/`, `studies/`, `acquisition/` research corpus are excluded. SwiftPM
still fetches the repository, including the 2.55 GiB research corpus.

Installed operations return lazy `CIImage` graphs and preserve extent,
premultiplied alpha and float/wide-gamut behavior. They do not add input
decoding, UIKit rendering or an 8-bit intermediate. Spatial calculations retain
their original scale/coordinate behavior. Neutral bypass occurs before any
implementation lookup; resources are loaded only when a calculation needs them.
For example, global-only Color Grading does not read the local-range atlas.

Missing required data/metallib, malformed data and failed image construction
throw. They never become identity or a standard fallback. Immutable models and
kernels may be shared; per-frame image/time/scale/Feature state is not shared.
Per-Feature identity includes implementation version and calibration revision:
Exposure is version 3 (`gk3-sdr-positive-exposure-v1`) and includes its shoulder.
Contrast uses version 1 (`gk5-contrast-v1`).
Vibrance, Parametric Curve and Color Calibration use version 1 with
`gk3-sdr-vibrance-v1`, `gk4-curves-primaries-curve-v1` and
`gk4-curves-primaries-color-v1`, respectively. The twelve other migrated
implementations retain version 2. The snapshot identity includes the final
installed choices. Update identity whenever math, model bytes or settings
change output.

## Tuist external packages

SwiftPM and native Xcode package integration need no settings: the
`BuildGradingKernels` build-tool plugin compiles the kernels into
`GradingKernels-<platform>.metallib`. Tuist's `Tuist/Package.swift` plus
`.external(name:)` integration converts the package into Xcode targets and does
not run build-tool plugins. Configure the targets in `PackageSettings` instead:

```swift
let packageSettings = PackageSettings(
  productTypes: [
    "BrightroomParametric": .framework,
    "BrightroomGradingKit": .framework,
  ],
  targetSettings: [
    // Brightroom's kernel target, as Brightroom's docs/color-adjustment-kernels.md describes.
    "BrightroomColorAdjustmentKernels": .settings(base: [
      "MTL_COMPILER_FLAGS": "$(inherited) -fcikernel -fmetal-math-mode=fast -fmetal-math-fp32-functions=fast",
      "MTLLINKER_FLAGS": "$(inherited) -fcikernel",
      "SWIFT_ACTIVE_COMPILATION_CONDITIONS": "$(inherited) BRIGHTROOM_COLOR_ADJUSTMENTS_DEFAULT_LIBRARY",
    ]),
    "BrightroomGradingKit": .settings(base: [
      "MTL_COMPILER_FLAGS": "$(inherited) -fcikernel -fmetal-math-mode=fast -fmetal-math-fp32-functions=fast",
      "MTLLINKER_FLAGS": "$(inherited) -fcikernel",
      "SWIFT_ACTIVE_COMPILATION_CONDITIONS": "$(inherited) BRIGHTROOM_GRADINGKIT_DEFAULT_LIBRARY",
    ]),
  ]
)
```

Xcode then compiles the same sources with the plugin's flags into the
framework's `default.metallib`, and `BRIGHTROOM_GRADINGKIT_DEFAULT_LIBRARY`
makes the loader read it. Keep these flags equal to the plugin's.

Both targets that hold kernels must be dynamic frameworks. For a static target,
Tuist moves the `.metal` sources into a generated resource bundle that receives
none of the target's settings, so the kernels compile without `-fcikernel`.
`BrightroomColorAdjustmentKernels` is not a product and takes
`BrightroomParametric`'s product type.

The condition, not the presence of a default library, selects it. A native
build also has a `default.metallib`: SwiftPM's ordinary Metal pass compiles the
sources without `-fcikernel`, and their `__METAL_CIKERNEL__` guards leave it
empty. Missing settings fail closed. Without the condition, the loader throws
`GradingImplementation.RenderingError.missingLibrary("GradingKernels-<platform>")`:
Exposure rethrows it, and the other calculations throw Brightroom's
`FeatureEvaluationError.kernelUnavailable` with it as the reason. Without the
Metal flags, Core Image reports "Function does not exist in library data"
because the library holds no kernels.

The `tuist-external-package` CI job checks this with
`scripts/test-tuist-host.py`. `tools/TuistHost` consumes the package through
`.external(name:)` with the settings above, verbatim (the script compares
them), and runs `GradingSetupIntegrationTests` on macOS and the iOS Simulator.
Each build's default library must hold the plugin library's kernels, and on
macOS every installed calculation must render exactly the pixels of a native
build (`InstalledOutputTests`, which writes them only when
`GRADINGKIT_OUTPUT_DIRECTORY` is set). Run it locally with mise.toml's Tuist:

```sh
mise exec -- \
  python3 scripts/test-tuist-host.py 'platform=iOS Simulator,name=iPhone 18 Pro,OS=27.2'
```

## Verification and replay

CI uses Xcode 27.2 with Swift 6.4 and the iOS 27.2 simulator. For the
command-line tests, use Swift Build (the SwiftPM 6.4 default) so the
Brightroom mask shaders are compiled into the package resource bundle.

The independent `brightroom-integration` CI job runs `GradingSetupIntegrationTests`,
`GradingRenderingTests`, `ExposureCalibrationTests`, `CurvePrimaryCalibrationTests`,
`ContrastCalibrationTests` and `ColorAdjustmentContextTests` on macOS and iOS. All seventeen installed Features
are compared with explicit individual registration through graph, export and
video-frame rendering. Selective installation, immutable configuration identity
and the editor document's Undo/Redo are checked through public APIs. These are
integration checks, not Lightroom accuracy claims; the full numerical suites
and missing-resource checks remain in `external-package`.

```sh
swift test --filter 'GradingSetupIntegrationTests|GradingRenderingTests'
```

```sh
python3 scripts/references.py verify  # Python 3.11+
swift test
python3 scripts/test-runtime-resources.py  # after building tests
swift run grading-compare "$PWD" /path/to/new-calibration.json calibration exposure 0.75
swift run grading-compare "$PWD" /path/to/new-validation.json validation exposure 0.75
swift run grading-compare "$PWD" /path/to/new-joint-calibration.json calibration joint 0.75
swift run grading-compare "$PWD" /path/to/new-joint-validation.json validation joint 0.75
xcodebuild -scheme BrightroomGradingKit-Package test \
  -destination 'platform=iOS Simulator,name=iPhone 18 Pro,OS=27.2' \
  -parallel-testing-enabled NO -test-timeouts-enabled YES \
  -default-test-execution-time-allowance 180 -collect-test-diagnostics never \
  -skipMacroValidation -skipPackagePluginValidation
```

The migration fixture covers 45 synthetic cases across twelve moved Feature
calculations. Its pre-migration producer is pinned independently; the expected
pixels are not generated using the implementation under test. The migrated
accuracy/spatial suites retain their original numerical thresholds.

macOS and iOS 26.5 each have an independently captured pre-migration fixture;
both compare all 45 cases at <1e-5. See `calibration-provenance.md` for hashes
and reproducible capture commands. CI captures the fixed old implementation
on its own worker before comparing, since committed pixels are not a portable
GPU/SDK contract. Its expected captures are retained as artifacts; it never
generates them with the current implementation. The optional-package CI owns the
original eight light-context and four grading-wheel chart replays, explicitly
installing these calculations. Brightroom's public CI runs its standard build
and test jobs without access to this private repo; it has no Lightroom replay
or dedicated calibration-resource audit workflow.

Two macOS assertions also fail against the independent pre-migration revision
`b92ea6b110b9e920e90109974d54f20b4b06f50d`, with identical values:
ordinary Grain partial rendering (4.377961e-05 versus <1e-5) and negative
Highlights' green-region sample (0.0011996403 versus <0.0009). They are retained,
not skipped or loosened. This migration is not a fix for those existing limits.

On iOS 26.5, the independent old revision also reproduces ordinary Grain
partial-render error 0.00034168363 versus <1e-5 and the limited-range negative
Highlights loss error 0.0131860926 versus <0.013. The corresponding assertions
remain failures in the migrated suite; they are not replaced with looser tests.

Comparison outputs use fresh paths and refuse overwrites. Only exact
Exposure-only and two-control H/S cases in `gk3-sdr` are selected; unsupported
parameter dictionaries are excluded, not silently ignored. The 31 selected
cases have confirmed authored-target audits, PV15.4, and 16-bit ProPhoto RGB
TIFF references from Lightroom Classic 16.0. Output records retain the original
roles, input/reference/neutral hashes and parent identity.

Comparisons decode embedded ICC and render RGBA32-float in **extended-linear
Display-P3**. Pixel error is max absolute RGB-component difference; MAE is its
image mean and P99 its 99th percentile, not Delta-E or display-code error.
Response error subtracts the neutral input/reference difference. Aggregates
are unweighted means of per-case MAEs. Historical role labels and repeated
chart assets do not establish that the relocated models have unseen holdouts.

## Version-3 Exposure accuracy improvement

The [calibration study](docs/calibration/exposure.md) records selection, rejected
experiments, reproduction and limits. [Full per-case measurements](docs/calibration/exposure-v3-results.json)
retain before/after absolute and response MAE/P99, identities, reference hashes,
ICC/XMP provenance and the calibration grid. Both versions use the same fixed
31-case selection, color space and units described above.

| Family / split / count | Version-2 absolute / response MAE | Current absolute / response MAE |
| --- | --- | --- |
| Exposure calibration / 9 | 0.104388 / 0.104380 | 0.026906 / 0.026887 |
| Exposure validation / 2 | 0.055007 / 0.054997 | 0.029284 / 0.029262 |
| Joint H/S calibration / 10 | 0.115835 / 0.115834 | 0.115835 / 0.115834 |
| Joint H/S validation / 10 | 0.039136 / 0.039141 | 0.039136 / 0.039141 |

Exposure response MAE drops **74.2% / 46.8%** on calibration / validation.
All six positive-EV registrations improve; all five negative-EV registrations
and all twenty H/S cases are unchanged. No selected case worsens in MAE or P99.
The largest positive calibration residual remains +4 EV: response MAE 0.038238
and P99 0.476636 (previously 0.371036 / 0.890599). Negative-EV response error is
not fixed. These are aggregate synthetic chart improvements, not uniform pixel
accuracy or photographic/RAW/HDR equivalence.

The 45-case migration contract and old producer remain **unchanged**: Exposure
was never part of that fixture. The new contract separately checks fixed
Lightroom-derived samples on both platforms and full-image replay in `charts`.
No expected pixels are generated using GradingKit, and no old test is removed
or loosened. The two pre-existing full-suite failures described above remain.

## Historical version-2 comparison replay

The same frozen 31 cases were replayed after relocation, without fitting any
parameters. These version-2 results use lightweight Brightroom as the standard
comparison, not the calibrated pre-split standard:

| Family / split / count | Lightweight standard absolute / response MAE | Installed GradingKit absolute / response MAE |
| --- | --- | --- |
| Exposure calibration / 9 | 0.919067 / 0.919068 | 0.104388 / 0.104380 |
| Exposure validation / 2 | 0.100043 / 0.100039 | 0.055007 / 0.054997 |
| Joint H/S calibration / 10 | 0.089032 / 0.089045 | 0.115835 / 0.115834 |
| Joint H/S validation / 10 | 0.070263 / 0.070267 | 0.039136 / 0.039141 |

The relocated joint response reproduces the old calibrated standard's scores.
It is better than the lightweight standard on this validation group and worse
on the calibration group. This is a migration/replay result, not a newly
established unseen holdout or a general quality ranking.

## Accuracy limits and superseded experiment

Installing this package does **not** establish Lightroom equivalence. These
are developed-RGB, primarily SDR approximations; this is not Adobe RAW
development, camera-profile processing, a complete preset renderer, or a
photographic/HDR quality claim.

The earlier version-1 joint heuristic was worse than the then-calibrated
Brightroom standard. It is no longer installed: version 2 uses the relocated
calibrated coupling and spatial recipes instead. Retain that failed experiment
as history, not as measurements of the current implementation:

| Version-1 family / split / count | Pre-split Brightroom absolute / response MAE | Old GradingKit absolute / response MAE |
| --- | --- | --- |
| Exposure calibration / 9 | 0.919067 / 0.919068 | 0.104388 / 0.104380 |
| Exposure validation / 2 | 0.100043 / 0.100039 | 0.055007 / 0.054997 |
| Joint H/S calibration / 10 | 0.115835 / 0.115834 | 0.166232 / 0.166243 |
| Joint H/S validation / 10 | 0.039136 / 0.039141 | 0.109332 / 0.109341 |

The Exposure shoulder sweep used calibration values 0.25, 0.5, 0.75 and 1;
0.75 was frozen before validation. Large positive EV remains unbounded in
float while reference TIFFs are bounded, contributing to absolute error.
Negative EV is not improved by the shoulder. No new parameter fitting was
performed during the ownership migration; the later version-3 fit is separate
and documented above.
