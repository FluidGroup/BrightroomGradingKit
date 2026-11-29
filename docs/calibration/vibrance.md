# Global Vibrance

Install `GradingImplementation` to give `VibranceFeature(amount:)` its measured Lightroom response. To install only this control, use `setup.replace(VibranceFeature.self, with: GradingImplementation().vibrance)`. The editor, export and video renderer can share the resulting configuration. The XMP `Vibrance` value maps directly to the feature’s −100…100 amount.

## Lightroom behavior

Adobe describes Vibrance as selectively increasing the intensity of muted colors, with less change to highly saturated colors and protection against oversaturating skin. [Lightroom color controls](https://helpx.adobe.com/lightroom/web/edit-photos/apply-effects/adjust-color.html) · [Lightroom Classic color controls](https://helpx.adobe.com/ca/lightroom-classic/desktop/process-and-develop-photos/image-tone-color.html)

In the registered Lightroom Classic 16.0 exports, Vibrance at −100 still leaves color in the strongly red chart patch. Its encoded Display-P3 RGB changes from approximately (0.903, 0.129, 0.065) at neutral to (0.800, 0.437, 0.430). A middle-gray patch stays (0.516, 0.516, 0.516) to three decimal places at both extremes. The red and gray patches have lattice indices (28, 4, 2) and (16, 16, 16) respectively. These are synthetic colors. Skin appearance in real portraits, RAW/HDR processing, and interaction with simultaneous Saturation adjustments remain unmeasured here.

## Calibration and independent validation

The gk3-sdr capture uses developed 16-bit Display-P3 inputs, 16-bit ProPhoto RGB TIFF exports, Camera Raw settings version 19 and Process Version 15.4. The model uses only the rgb-fit chart and its neutral parent, sampling 32³ color patches at amounts −100, −75, −50, −25, 0, +25, +50, +75, +100. Each stored delta is the adjusted export minus the neutral export, ICC-converted into extended-linear Display-P3. Tetrahedral interpolation samples the encoded-P3 lattice, and monotone cubic interpolation connects the slider settings. The gray axis has zero delta. Outside the measured cube the input retains its extended values and receives a boundary delta. [Source cases](../../studies/gk3-sdr/cases.json) · [Capture audit](../../studies/gk3-sdr/case-audit.json)

The independent rgb-validation chart offsets all three lattice coordinates and includes additional ramps. The figures cover the entire 1024 × 256 chart. For each pixel, response error is the largest absolute RGB-channel difference between the renderer’s change from input and Lightroom’s change from its neutral export. Values below summarize those errors in linear Display-P3 (1.0 is SDR white). [Per-case outputs, absolute errors and reference hashes](vibrance-results.json)

| Held-out amount | Core Image mean | GradingKit mean | Core Image 99th percentile | GradingKit 99th percentile |
| --- | ---: | ---: | ---: | ---: |
| −37 | 0.034372 | 0.000265 | 0.159117 | 0.001676 |
| +63 | 0.030926 | 0.000425 | 0.181749 | 0.003311 |

## Reproduce

From the repository root, use Python 3.11+ with NumPy and SciPy, and Xcode with the Metal toolchain. The generator takes the registered source hashes from this checkout. The final LZFSE resource occupies 3,442,267 bytes and its SHA-256 is `85ed69b54f9373adbe450c37d2566a633c6f50f0a2511935cf284bb49ede4f5f`. The runtime identity is `org.brightroom.grading.vibrance`, version 1, calibration `gk3-sdr-vibrance-v1`.

```sh
output=$(mktemp -d)
python3 scripts/references.py verify
python3 tools/LightroomComparison/Light/build-vibrance.py . "$output/vibrance.bin"
xcrun swift tools/LightroomComparison/Light/compress.swift "$output/vibrance.bin" "$output/VibranceCalibration.lzfse"
shasum -a 256 "$output/VibranceCalibration.lzfse"
swift run grading-compare . "$output/calibration.json" calibration vibrance 0.75
swift run grading-compare . "$output/validation.json" validation vibrance 0.75
swift test --filter 'VibranceCalibrationTests|GradingSetupIntegrationTests'
```

The comparison command also takes the exposure shoulder setting, which has no effect on Vibrance.
