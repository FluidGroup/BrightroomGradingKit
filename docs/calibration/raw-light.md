# RAW exposure, highlights and shadows

Use `makeRAWImage(from:highlightsShadows:linearSpaceFilter:)` when the host still has the
RAW original. It returns a lazy, SDR-targeted image with a measured tone
curve. This is an experimental development option. Installing the regular
feature calculations leaves Brightroom's default RAW development intact.

```swift
import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation

func develop(_ url: URL, relativeEV: Float) throws -> CIImage {
  guard let decoder = CIRAWFilter(imageURL: url) else {
    throw CocoaError(.fileReadCorruptFile)
  }
  decoder.exposure += relativeEV
  return try GradingImplementation().makeRAWImage(
    from: decoder, highlightsShadows: .init(highlights: -70, shadows: 35))
}
```

Select the decoder version, orientation, scale and white balance on a fresh
filter before calling. Keep the URL accessible through evaluation. Pass the
result to `ExportRenderer` with the remaining features. Omit the exposure and
highlight/shadow edits already supplied here. Apply the same development
when preparing a preview. A document rendered by Brightroom's own
`render()` still uses its usual RAW development.

## Optional processing inside the decoder

The trailing closure runs through `CIRAWFilter.linearSpaceFilter` on the
copy. For example, a host can supply a sensor exposure correction, separate
from the creative EV adjustment. The closure returns a lazy Core Image graph.

```swift
let developed = try GradingImplementation().makeRAWImage(
  from: decoder, highlightsShadows: .init(highlights: -37, shadows: 17)
) { linear in
  linear.applyingFilter("CIExposureAdjust", parameters: [kCIInputEVKey: -0.25])
}
```

Use the same operation for preview and export. Keep the input extent and
avoid clamping channels. The hook can run before orientation. Its pixels
carry no guaranteed Display P3 interpretation. A second hook, a changed
extent, or a skipped operation throws. Errors from the closure propagate
to the caller. The default path installs no additional filter.

In a one-third scale macOS probe before the Apple profile adjustment,
with boost and shadow bias disabled, a +1 EV linear hook produced the same sampled green values as doubling
the decoder output on one mosaiced DNG. The same comparison on two Apple
ProRAW files gave mean absolute differences of 0.356 and 0.356 in extended
linear P3 (128 × 96 samples). This rules out moving calibrated exposure or
the whole spatial response into the hook unconditionally. The calibration
below uses no hook.

## Development settings

The method copies the decoder. It keeps baseline exposure, reads the
relative exposure, and evaluates with relative exposure, boost and shadow
bias at zero and gamut mapping off. Extended dynamic range is one except
for the Apple profile described below. The result can retain values above
display white. Decoder support, camera profiles and the sensor's own saturation limit how much detail is available.
Even with both controls at zero the tone curve changes, so this is a
separate development choice. The ordinary SDR `exposureShoulder` option
does not affect it.

## Apple Embedded Color Profile

When the DNG profile name is exactly `Apple Embedded Color Profile`,
disable local tone mapping where supported, set extended dynamic range
to zero and use a separate final curve. Both the neutral and spatial paths
use that curve. Other or missing profiles retain the original settings.
The decoder's baseline exposure and the caller's white balance survive.
The decoder can still deliver samples above one before the final curve.

On two 12 MP ProRAW frames, the previous curve calibrated on a Bayer
chart lifted midtones too far. With local tone mapping and extended
dynamic range both at zero, the original curve still had mean absolute
lightness errors of 22.60 and 22.48 L*. With the new curve alone and
the previous decoder settings, errors were 5.82 and 6.86 L*.
Changing all three reduced them to 0.58 and 0.59 L*.

The comparison used Lightroom Classic 16.1, process version 15.4,
as-shot white balance and full-size 16-bit ProPhoto RGB TIFFs. Render at
native size and reduce each dimension to one quarter in extended linear
Display P3. Measure D50 lightness at corresponding pixels.

For the first frame at −2, 0 and +2 EV with both controls zero, bin
log2 decoder luminance plus relative EV within 0.027 stops of each
quarter-stop knot. Use the median reference L* for bins with more than
40 pixels, then take the median across available exposures. Round to
hundredths. Samples below −8 EV extend to black. Above +1.75 EV, extend
the shoulder smoothly to 100 at +2.5 EV. The second frame checks the
curve on a different exposure of the same scene and camera. Other cameras,
lighting and 48 MP capture remain untested.

Keep highlights and shadows on the decoder output, before the final curve.
Across 32 edits, mean absolute error in the change from the matching
exposure was 1.3363 L*. Moving the same stop gain into the linear hook
gave 1.3327. Simply splitting gain and tone mapping into separate operations
after decoding gave 1.3328. This comparison provides little evidence for
moving the gain into the decoder. The Bayer response coefficients remain
unchanged. A separate Leica DNG retained the same results.

## What the graph computes

* For zero highlights and shadows, apply relative exposure and the neutral
  curve in one color kernel. The 59 curve samples span −12 to +2.5 EV in
  quarter stops. Tone the extrema of linear ROMM RGB and preserve the middle
  channel's relative position between them.
* For active controls, measure D50 log luminance before relative exposure.
  Limit the analysis range to −12 through +1 EV. Limit the guide to 384
  pixels on its long edge. The full-resolution input still feeds the final
  kernel. A 128-bin histogram supplies moments, four smooth population
  counts and five percentile-band means.
* Approximate an edge-preserving local average with six overlapping
  luminance bands spaced 2.6 stops apart. Blur weights and weighted values in
  pairs at a radius of 40 per 768 pixels on the long edge. At the original
  pixel, use a range width of 1.6 stops, an isolated-pixel weight of 0.03
  and a residual multiplier of 1.2. Compare to a broader surround at radius
  120 on the same scale.
* Build a 12 × 27 table of exposure offsets from the histogram and controls.
  Its axes are input level and local contrast. Reserve slope for the
  surround term to limit tonal reversals. At each pixel, look up an offset
  and combine it with relative exposure before applying the curve. Cache
  only reduced intermediates and scope their keys to one evaluation.

## Bayer chart calibration

The references are 16-bit ProPhoto RGB TIFF exports from Lightroom Classic
16.1, process version 15.4, using the embedded profile and as-shot white
balance of procedural Bayer DNGs. Sharpening and noise reduction were off.
Neutral steps at −2, 0 and +2 EV set the curve. For the active controls,
sample an 8-pixel grid starting four pixels from each edge of the 768 × 512
image. Fit the −100 highlight and +100 shadow responses in stops with
weighted least squares, a ridge penalty and a second-difference penalty.
Each luminance knot has an intercept, twelve distribution terms and one
local contrast term for each endpoint. The opposite signs use the same
magnitudes. For normalized amounts `h` and `s`, the overlap
`max(0, min(-h, s))` adds 0.15 times that fraction to `h` and subtracts
0.085 times it from `s`.

The fit used 117 layouts. A further 34 layouts were used to select the
model, including a swapped-layout control. Selection included local
contrast over bright and dark regions, edge error and average lightness.
Earlier iterations exposed a loss of local contrast that motivated the
revised model. The following regression comparisons did not supply the
coefficients. They are repeated development checks, with limited coverage
of camera-specific rendering.

| Synthetic DNGs | Settings | Brightroom | Installed GradingKit | Joint RAW | Joint RAW, half | Lower error than installed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 12 luminance fields | 204 | 6.249 | 6.650 | 1.314 | 1.314 | 194 / 204 |
| 4 other layouts | 48 | 4.017 | 4.824 | 1.154 | 1.146 | 47 / 48 |

Entries are mean absolute CIE L* error against the exports in D50 Lab.
[The results](raw-light-results.json) include the settings, CIE76 distances,
changes relative to each path's neutral image, and input fingerprints.
Run `swift test --filter RAWLightTests` with the Metal toolchain to check
tone, relative exposure, decoder isolation, signed controls, switching
sources, strip consistency and a rotated 16-bit file export. Tests make
their own DNG data in memory.

This fit describes observed output. It cannot establish the order of
Adobe's internal processing. Its limits include strong positive exposures,
small adjustments, different camera profiles, and local contrast in
unusual scenes. Camera calibration shadow tint, HDR output and reconstruction
of clipped sensor channels are outside this model. Evaluate target cameras
and preview scales before enabling it by default.
