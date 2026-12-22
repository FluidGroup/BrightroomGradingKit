# Compact tonal points

GradingImplementation() uses the formula for negative Whites and positive
Blacks by default. Positive Whites and negative Blacks retain the calibrated
response. Zero returns the input unchanged. The two features run independently
in their authored order, so masks and intervening effects keep their scope.

For edits that require the previous output, install
`GradingImplementation(tonalPoints: .calibrated)` for both preview and export.
The formula can change rendered pixels. Keep the rendering choice with saved edits.

For adjacent Whites followed by Blacks, a host can also evaluate both in
one Metal pass. This skips an intermediate color conversion and can differ
slightly from two separate passes.

```swift
@FeatureBuilder
func points(whites: Double, blacks: Double) -> some Feature {
  if let pair = CompactTonalPointsFeature(whites: whites, blacks: blacks) {
    pair
  } else {
    WhitesFeature(amount: whites)
    BlacksFeature(amount: blacks)
  }
}
```

Use validated slider values in -100...100. The compact feature accepts
Whites in -100...0 and Blacks in 0...100. Positive Whites needs an image
statistic and negative Blacks has a different toe. Never combine across
a mask, curve or another intervening feature.

The approximation fits synthetic chart responses. In linear ROMM, a
monotone rational spline maps the two inset channel endpoints. The shader
preserves the relative middle channel position. It applies the white
roll-off then the black lift in that shared domain and inverts the spline
once. The CPU evaluates slider-dependent polynomial coefficients once per
graph evaluation. A zero pair returns its input unchanged. The response
is applied as a delta to preserve out-of-range residuals.

This path avoids loading TonalPointCalibration.lzfse for the pair. The
resource remains bundled for the calibrated implementation. The reduced
analysis cache is independent of this choice and belongs to one evaluation.
Clarity, Dehaze and Highlights/Shadows still analyze their own inputs.
