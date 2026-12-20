# Relocated calibration

The [Lightroom Classic 16.1 study](docs/calibration/curves-and-primaries.md)
adds an analytic parametric curve and a fitted primary correction. The latter
uses 257 [compiled samples](Sources/BrightroomGradingKit/Calibration/PrimaryToneSamples.swift)
from [36 primary pairs](scripts/fit_primary_tone.py). Both calculations ship
in the Swift and Metal sources and leave the existing binary resources unchanged.

Positive Exposure now has a separate version-3 analytical calibration from
`gk3-sdr`; see [its study and sample provenance](docs/calibration/exposure.md).
It adds no runtime model. The seven relocated resources and both 45-case
migration fixtures below retain their original bytes and contracts.

These are the original Brightroom model bytes from
[`b92ea6b110b9e920e90109974d54f20b4b06f50d`](https://github.com/FluidGroup/Brightroom/commit/b92ea6b110b9e920e90109974d54f20b4b06f50d),
not newly fitted products of this repository's 920-condition acquisition.
Readers, interpolation/math and dedicated Metal moved with them. No model was
recompressed or regenerated during this migration.

| Resource | Bytes | SHA-256 |
| --- | ---: | --- |
| ColorMixerCalibration.lzfse | 2,178,574 | bf345bfc86318aad842b8ef74d88d17e92ca25ffa86bf17ba1fbf2a7b06f8470 |
| StrongWhitesCalibration.lzfse | 5,166,721 | 5728de997aa3a59903c74a285dd1d057cc5920e4421160f586cebdd407aae190 |
| TonalPointCalibration.lzfse | 5,424,365 | 4f4690a8ddb7541624dcaf62538fb05836a7632a54be1bbed30395cbb72874d2 |
| SaturationCalibration.lzfse | 3,551,889 | a28f3c2e77859e37ebf6b4a55ea9e2cff657e5ed88b4826cfe684975010fc52e |
| ColorGradingCalibration.bin | 603,958 | 78397e01759fecd8949a8aba0da80b8877670fcf63483609519544213ea1acc3 |
| HighlightStrength.bin | 8,580 | b1e8a0d40dc3635f979980373be4d9fc346c18b8ff041c5a2a50d80e7be212b1 |
| HighlightShadowCalibration.json | 50,535 | 07a53bff7b3b7a5f6eae71dee3b874dfc69975186db4fcbd423e41614bf7ca85 |

The seven migrated models total **16,984,622 bytes**. The later [Vibrance calibration](docs/calibration/vibrance.md) adds a 3,442,267-byte runtime atlas derived from this repository’s SDR acquisition. The historical research/generator scripts and model-study
notes live in [tools/LightroomComparison](tools/LightroomComparison) and
[docs/calibration](docs/calibration). They were relocated from Brightroom
[`7e470e9`](https://github.com/FluidGroup/Brightroom/commit/7e470e9f7a297e4eb1e17d7ceeb9c715944140e6):
all 135 tracked tool/asset files and eight research documents. Frozen JSON and
ZIP bytes are unchanged; path resolution, instructions and CI ownership changed.
Their source photographs and capture
workspaces are not added to this repository. This relocation preserves bytes;
it does not establish that every original acquisition/generator input is
available or that the current synthetic corpus can reproduce these models.

## Frozen migration fixture

`tests/BrightroomGradingKitTests/Resources/CalibratedFeatureBaseline.json` is a
test-only output fixture, not a Lightroom reference or application resource.
SHA-256: `04af720d03685f6df08da88b1d1e044828aaf4f3ead2fd005785084b3be3d69f`.

It contains 45 named cases: four signed strengths across Whites, Blacks,
Saturation, Highlights, Shadows, their compound, Clarity, Texture, Dehaze,
Color Mixer and Color Grading, plus one seeded Camera Raw Grain case. Exposure
is deliberately excluded: its external shoulder was not the old standard
calculation. The generated 32×32 synthetic source has a color ramp/pattern
and partially transparent pixels. Both input and recorded output use
premultiplied Float32 RGBA in extended-linear Display-P3, with a float CIContext.

The fixture was captured independently against the pinned pre-migration
Brightroom package on macOS 26.6.2 / Xcode 26.6 (17F113). The production
GradingKit implementation was not used to generate expected values. Its
regression compares each component with maximum error <1e-5. This proves
relocation parity for those cases, not Lightroom equivalence or arbitrary
cross-platform identity.

The corresponding iOS 26.5 arm64 Simulator capture is
`tests/BrightroomGradingKitTests/Resources/CalibratedFeatureBaseline-iOS.json`,
SHA-256 `36545b6fea88082f3d45bbea9643db77d8017c56f6b9aba9686a73a070871b4e`.
It was independently generated with the same old dependency, source and Xcode
26.6 on an iPhone 17 Simulator. Core Image differs between macOS and iOS;
each platform compares its 45 cases against its own pre-migration capture,
at the same unchanged <1e-5 threshold. Neither fixture uses GradingKit output.

These committed fixtures describe their capture environment, not a portable
GPU/SDK numerical specification. CI regenerates its expected files using the
same independently pinned old producer on the actual worker, before building
the current tests. This avoids attributing worker/SDK differences to migration.
Only CI's working copies of the two expected files are replaced; the captured
files and iOS producer log are retained as CI artifacts. The <1e-5 comparison
and old producer dependency remain unchanged. Never capture expectations using
the implementation under test.

The standalone producer intentionally retains old API calls and its old remote
dependency; it is not a dependency of the current runtime or test target:

```sh
swift run --package-path tools/CalibrationBaseline Capture /path/to/new-baseline.json
```

For iOS, run from `tools/CalibrationBaseline`:

```sh
xcodebuild -scheme CalibrationBaseline test \
  -destination 'platform=iOS Simulator,name=iPhone 17,OS=26.5' \
  -only-testing:SamplesTests/CaptureTests -parallel-testing-enabled NO \
  -collect-test-diagnostics never -skipMacroValidation -skipPackagePluginValidation
```

The test prints `BASELINE_OUTPUT=` with the generated Simulator temporary-file
path, plus byte-counted Base64 chunks for hosts that discard the Simulator
filesystem when tests exit. CI decodes those chunks and validates their order,
size and case count. The native executable and Simulator test share one capture
implementation.

It refuses to overwrite the destination. Do not repin this producer or replace
the fixture with current output to make a regression pass. Record platform/SDK
differences separately. The original data and scripts' historical calibration
roles remain historical roles, not proof of independent validation for the
current relocated model.
