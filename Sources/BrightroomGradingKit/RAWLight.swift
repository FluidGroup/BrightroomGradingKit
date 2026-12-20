// Copyright (c) 2026 Hiroshi Kimura (Muukii)

import BrightroomParametric
import CoreImage
import ImageIO

extension GradingImplementation {

  /// Experimental RAW development with joint exposure, highlights and shadows.
  ///
  /// Configure the decoder version, orientation, scale, white balance and relative
  /// exposure on a fresh filter. This method works on a copy. It replaces the
  /// decoder's boost, shadow bias, gamut mapping and dynamic-range settings to
  /// match the measured SDR tone curve. Apple Embedded Color Profile DNGs
  /// also bypass local tone mapping on supported decoders.
  ///
  /// Pass the result to Brightroom as the input of the remaining features. Omit
  /// the exposure and highlight/shadow edits already applied here. Installing
  /// the ordinary feature implementations does not select this development.
  /// The SDR exposureShoulder option has no effect on this curve.
  ///
  /// Supply a linear-space operation to work inside the decoder, before
  /// orientation and GradingKit metering. It receives decoder-native pixels.
  /// Preserve the extent, headroom and channel layout. Do not apply the same
  /// exposure here and on the decoder. An existing linearSpaceFilter and a
  /// second operation are mutually exclusive.
  public func makeRAWImage(
    from filter: CIRAWFilter,
    highlightsShadows: HighlightsShadowsFeature = .init(highlights: 0, shadows: 0),
    linearSpaceFilter: ((CIImage) throws -> CIImage)? = nil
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

    let dng = decoder.properties[kCGImagePropertyDNGDictionary as String] as? [String: Any]
    // CIRAWFilter on macOS returns "ProfileName", while the ImageIO
    // constant spells the same DNG tag "DNGProfileName".
    let profile = dng?[kCGImagePropertyDNGProfileName as String] as? String
      ?? dng?[kCGImagePropertyProfileName as String] as? String
    let appleEmbedded = profile == "Apple Embedded Color Profile"

    // Keep the file's baseline exposure. The embedded profile has a
    // different scene scale and already carries highlight headroom.
    decoder.extendedDynamicRangeAmount = appleEmbedded ? 0 : 1
    if appleEmbedded && decoder.isLocalToneMapSupported {
      decoder.localToneMapAmount = 0
    }

    let customFilter = linearSpaceFilter.map(LinearSpaceFilter.init)
    if let customFilter {
      guard filter.linearSpaceFilter == nil else {
        throw FeatureEvaluationError.imageCreationFailed("RAW linear filter already configured")
      }
      decoder.linearSpaceFilter = customFilter
    }
    let output = decoder.outputImage
    // CIRAWFilter may fall back to unfiltered pixels when a filter fails.
    if let customFilter {
      try customFilter.verify()
    }
    guard let scene = output else {
      throw FeatureEvaluationError.imageCreationFailed("Develop RAW source")
    }
    return try RAWLightRecipe.apply(
      to: scene, exposure: ev, highlightsShadows: highlightsShadows, appleEmbedded: appleEmbedded)
  }
}

/// The decoder sets inputImage while assembling its lazy graph. Only the
/// graph escapes the call, so any filter error can be propagated synchronously.
private final class LinearSpaceFilter: CIFilter {
  @objc dynamic var inputImage: CIImage?
  private let operation: (CIImage) throws -> CIImage
  private var result: Result<Void, Error>?

  init(_ operation: @escaping (CIImage) throws -> CIImage) {
    self.operation = operation
    super.init()
  }

  required init?(coder: NSCoder) { nil }

  override var outputImage: CIImage? {
    guard let inputImage else { return nil }
    do {
      let output = try operation(inputImage)
      guard output.extent == inputImage.extent else {
        throw FeatureEvaluationError.imageCreationFailed("RAW linear filter changed the extent")
      }
      result = .success(())
      return output
    } catch {
      result = .failure(error)
      return nil
    }
  }

  func verify() throws {
    guard let result else {
      throw FeatureEvaluationError.imageCreationFailed("RAW decoder skipped the linear filter")
    }
    try result.get()
  }
}
