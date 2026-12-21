# Compact tonal points

For adjacent Whites followed by Blacks, a host can explicitly trade exact
calibration for a single Metal pass. Keep the existing feature pair whenever
exact replay is required. Store the selected implementation with the edit
in the host and use the same choice for preview and export.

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
