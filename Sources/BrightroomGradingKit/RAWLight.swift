// Copyright (c) 2026 Hiroshi Kimura (Muukii)

import BrightroomParametric
import CoreImage

extension GradingImplementation {

  /// Experimental RAW development with joint exposure, highlights and shadows.
  ///
  /// Configure the decoder version, orientation, scale, white balance and relative
  /// exposure on a fresh filter. This method works on a copy. It replaces the
  /// decoder's boost, shadow bias, gamut mapping and dynamic-range settings to
  /// preserve headroom until the measured SDR tone curve is applied.
  ///
  /// Pass the result to Brightroom as the input of the remaining features. Omit
  /// the exposure and highlight/shadow edits already applied here. Installing
  /// the ordinary feature implementations does not select this development.
  /// The SDR exposureShoulder option has no effect on this curve.
  public func makeRAWImage(
    from filter: CIRAWFilter,
    highlightsShadows: HighlightsShadowsFeature = .init(highlights: 0, shadows: 0)
  ) throws -> CIImage {
    guard !filter.decoderVersion.rawValue.isEmpty else {
      throw FeatureEvaluationError.imageCreationFailed("Unsupported RAW decoder")
    }
    guard let decoder = filter.copy() as? CIRAWFilter, decoder !== filter else {
      throw FeatureEvaluationError.imageCreationFailed("Copy RAW decoder")
    }
    let ev = decoder.exposure
    decoder.exposure = 0
    decoder.boostAmount = 0
    decoder.shadowBias = 0
    decoder.isGamutMappingEnabled = false
    decoder.extendedDynamicRangeAmount = 1
    guard let scene = decoder.outputImage else {
      throw FeatureEvaluationError.imageCreationFailed("Develop RAW source")
    }
    return try RAWLightRecipe.apply(to: scene, exposure: ev, highlightsShadows: highlightsShadows)
  }
}
