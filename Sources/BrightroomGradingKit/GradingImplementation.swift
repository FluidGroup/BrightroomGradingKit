import BrightroomParametric
import CoreImage
import Foundation

extension ContrastFeature {

  /// Converts Contrast2012 units to the common offset. Install the grading
  /// implementation to select the image-dependent response.
  public init(lightroomAmount amount: Double) {
    self.init(value: amount / 100)
  }
}

extension SaturationFeature {

  /// Converts XMP units only; install GradingImplementation to select its calibrated response.
  public init(lightroomAmount amount: Double) {
    self.init(value: amount / 100)
  }
}

extension HighlightsFeature {

  /// Converts XMP highlight strength to the common recovery value, without selecting an implementation.
  public init(lightroomAmount amount: Double) {
    self.init(value: -amount / 100)
  }
}

extension ShadowsFeature {

  /// Converts XMP shadow strength to the common lift value, without selecting an implementation.
  public init(lightroomAmount amount: Double) {
    self.init(value: amount / 100)
  }
}

/// Supplies calibrated Feature calculations. Brightroom owns evaluation and rendering.
public struct GradingImplementation: Sendable {

  /// Select the calibrated response for developed RGB images. The original
  /// model remains available for edits authored with earlier releases.
  public enum BitmapLight: Sendable {
    case legacy
    case joint
  }

  /// Use calibrated tables for exact replay of edits from earlier releases.
  public enum TonalPoints: Sendable {
    case automatic
    case calibrated
  }

  private let tonalPoints: TonalPoints
  private let bitmapLight: BitmapLight
  private let exposureShoulder: Double

  public init(
    exposureShoulder: Double = 0.75,
    bitmapLight: BitmapLight = .legacy,
    tonalPoints: TonalPoints = .automatic
  ) {
    self.tonalPoints = tonalPoints
    self.bitmapLight = bitmapLight
    if exposureShoulder.isFinite {
      self.exposureShoulder = min(1, max(0, exposureShoulder))
    } else {
      self.exposureShoulder = 0.75
    }
  }

  public func install(into setup: inout AdjustmentRendering.Setup) {
    setup.replace(ExposureFeature.self, with: exposure)
    setup.replace(ContrastFeature.self, with: contrast)
    setup.replace(SaturationFeature.self, with: saturation)
    setup.replace(VibranceFeature.self, with: vibrance)
    setup.replace(ParametricCurveFeature.self, with: parametricCurve)
    setup.replace(ColorCalibrationFeature.self, with: colorCalibration)
    setup.replace(HighlightsFeature.self, with: highlights)
    setup.replace(ShadowsFeature.self, with: shadows)
    setup.replace(HighlightsShadowsFeature.self, with: highlightsShadows)
    setup.replace(WhitesFeature.self, with: whites)
    setup.replace(BlacksFeature.self, with: blacks)
    setup.replace(ColorMixerFeature.self, with: colorMixer)
    setup.replace(ColorGradingFeature.self, with: colorGrading)
    setup.replace(ClarityFeature.self, with: clarity)
    setup.replace(TextureFeature.self, with: texture)
    setup.replace(DehazeFeature.self, with: dehaze)
    setup.replace(GrainFeature.CameraRaw.self, with: cameraRawGrain)
  }

  /// A positive-EV SDR fit with a ROMM RGB shoulder; negative EV retains linear gain.
  public var exposure: AdjustmentRendering.Implementation<ExposureFeature> {
    Self.implementation(
      "exposure", version: "3", calibration: "gk3-sdr-positive-exposure-v1",
      configuration: "shoulder=\(exposureShoulder)"
    ) { feature, image, _ in
      try ColorAdjustmentKernelSpace.apply(to: image, kernelName: "gradingExposure") { input in
        guard let output = try Self.exposureKernel.get().apply(
          extent: input.extent,
          arguments: [input, Float(feature.ev), Float(exposureShoulder)]
        ) else {
          throw RenderingError.imageCreationFailed("gradingExposure")
        }
        return output.cropped(to: image.extent)
      }
    }
  }

  /// SDR contrast with a pivot measured over the feature's input.
  public var contrast: AdjustmentRendering.Implementation<ContrastFeature> {
    Self.implementation("contrast", version: "1", calibration: "gk5-contrast-v1") { feature, image, _ in
      guard feature.value.isFinite, feature.value != 0 else { return image }
      return try ContrastRecipe.apply(to: image, strength: min(1, max(-1, feature.value)))
    }
  }

  public var saturation: AdjustmentRendering.Implementation<SaturationFeature> {
    Self.implementation("saturation") { feature, image, _ in
      guard feature.value.isFinite, feature.value != 0 else { return image }
      return try ColorIntensityRecipe.apply(to: image, control: .saturation, strength: min(max(feature.value, -1), 1))
    }
  }

  public var vibrance: AdjustmentRendering.Implementation<VibranceFeature> {
    Self.implementation("vibrance", version: "1", calibration: "gk3-sdr-vibrance-v1") { feature, image, _ in
      try ColorIntensityRecipe.apply(to: image, control: .vibrance, strength: feature.amount / 100)
    }
  }

  /// Four overlapping tonal regions with independently movable splits.
  public var parametricCurve: AdjustmentRendering.Implementation<ParametricCurveFeature> {
    Self.implementation("parametric-curve", version: "1", calibration: "gk4-curves-primaries-curve-v1") {
      feature, image, _ in
      try ParametricCurveRecipe.apply(to: image, curve: feature)
    }
  }

  /// Primary hue and saturation after RGB development. The SDR fit treats
  /// Shadow Tint as neutral and makes no prediction for RAW development.
  public var colorCalibration: AdjustmentRendering.Implementation<ColorCalibrationFeature> {
    Self.implementation("color-calibration", version: "1", calibration: "gk4-curves-primaries-color-v1") {
      feature, image, _ in
      try ColorCalibrationRecipe.apply(to: image, calibration: feature)
    }
  }

  public var highlights: AdjustmentRendering.Implementation<HighlightsFeature> {
    if bitmapLight == .joint {
      return Self.implementation("highlights", version: "3", calibration: "gk6-light-v1") { feature, image, _ in
        try BitmapLightRecipe.apply(to: image, highlights: -100 * feature.value, shadows: 0)
      }
    }
    return Self.implementation("highlights") { feature, image, _ in
      try HighlightShadowRecipe.apply(to: image, highlights: true, value: feature.value)
    }
  }

  public var shadows: AdjustmentRendering.Implementation<ShadowsFeature> {
    if bitmapLight == .joint {
      return Self.implementation("shadows", version: "3", calibration: "gk6-light-v1") { feature, image, _ in
        try BitmapLightRecipe.apply(to: image, highlights: 0, shadows: 100 * feature.value)
      }
    }
    return Self.implementation("shadows") { feature, image, _ in
      try HighlightShadowRecipe.apply(to: image, highlights: false, value: feature.value)
    }
  }

  public var highlightsShadows: AdjustmentRendering.Implementation<HighlightsShadowsFeature> {
    if bitmapLight == .joint {
      return Self.implementation("highlights-shadows", version: "3", calibration: "gk6-light-v1") { feature, image, _ in
        try BitmapLightRecipe.apply(to: image, highlights: feature.highlights, shadows: feature.shadows)
      }
    }
    return Self.implementation("highlights-shadows") { feature, image, _ in
      let h = feature.highlights.isFinite ? min(100, max(-100, feature.highlights)) : 0
      let s = feature.shadows.isFinite ? min(100, max(-100, feature.shadows)) : 0
      let compressesRange = h < 0 && s > 0
      let shadowAmount = compressesRange
        ? Self.effectiveMagnitude(s, anchor: 42, opposing: -h, attenuation: 0.004924) : s
      let highlightAmount = compressesRange
        ? -Self.effectiveMagnitude(-h, anchor: 35, opposing: s, attenuation: 0.029549) : h
      let lifted = try HighlightShadowRecipe.apply(to: image, highlights: false, value: shadowAmount / 100)
      return try HighlightShadowRecipe.apply(to: lifted, highlights: true, value: -highlightAmount / 100)
    }
  }

  public var whites: AdjustmentRendering.Implementation<WhitesFeature> {
    Self.implementation("whites", version: tonalPoints == .automatic ? "3" : "2") { feature, image, context in
      if tonalPoints == .automatic,
        let points = CompactTonalPointsFeature(whites: feature.amount, blacks: 0) {
        return try points.apply(to: image, context: context)
      }
      return try TonalPointRecipe.apply(to: image, control: .whites, amount: feature.amount)
    }
  }

  public var blacks: AdjustmentRendering.Implementation<BlacksFeature> {
    Self.implementation("blacks", version: tonalPoints == .automatic ? "3" : "2") { feature, image, context in
      if tonalPoints == .automatic,
        let points = CompactTonalPointsFeature(whites: 0, blacks: feature.amount) {
        return try points.apply(to: image, context: context)
      }
      return try TonalPointRecipe.apply(to: image, control: .blacks, amount: feature.amount)
    }
  }

  public var colorMixer: AdjustmentRendering.Implementation<ColorMixerFeature> {
    Self.implementation("color-mixer") { feature, image, _ in
      let plan = ColorMixerCalibrationRecipe.Plan(bands: feature.bands)
      return try ColorAdjustmentKernelSpace.apply(to: image, kernelName: ColorMixerCalibrationRecipe.name) { input in
        try ColorMixerCalibrationRecipe.applyKernel(to: input, plan: plan)
      }
    }
  }

  public var colorGrading: AdjustmentRendering.Implementation<ColorGradingFeature> {
    Self.implementation("color-grading") { feature, image, _ in
      try ColorGradingRecipe.apply(to: image, grading: feature)
    }
  }

  public var clarity: AdjustmentRendering.Implementation<ClarityFeature> {
    Self.implementation("clarity") { feature, image, _ in
      try ClarityRecipe.apply(to: image, amount: feature.amount)
    }
  }

  public var texture: AdjustmentRendering.Implementation<TextureFeature> {
    Self.implementation("texture") { feature, image, context in
      try TextureRecipe.apply(to: image, amount: feature.amount, context: context)
    }
  }

  public var dehaze: AdjustmentRendering.Implementation<DehazeFeature> {
    Self.implementation("dehaze") { feature, image, _ in
      try DehazeRecipe.apply(to: image, amount: feature.amount)
    }
  }

  public var cameraRawGrain: AdjustmentRendering.Implementation<GrainFeature.CameraRaw> {
    Self.implementation("camera-raw-grain") { feature, image, context in
      try CameraRawGrainRecipe.apply(feature, to: image, context: context)
    }
  }

  public enum RenderingError: Error {

    case missingLibrary(String)
    case kernelUnavailable(String)
    case imageCreationFailed(String)
  }

  private static let exposureKernel: Result<CIColorKernel, any Error> = Result {
    try CIColorKernel(functionName: "gradingExposure", fromMetalLibraryData: ColorAdjustmentMetalLibrary.data())
  }

  private static func implementation<F: ImageEffect>(
    _ name: String,
    version: String = "2",
    calibration: String = "b92ea6b110b9e920e90109974d54f20b4b06f50d",
    configuration: String = "",
    apply: @escaping @Sendable (F, CIImage, FeatureEvaluationContext) throws -> CIImage
  ) -> AdjustmentRendering.Implementation<F> {
    .init(
      identity: .init(
        implementation: "org.brightroom.grading." + name,
        version: version,
        configuration: "calibration=\(calibration);" + configuration
      ),
      apply: apply
    )
  }

  private static func effectiveMagnitude(_ amount: Double, anchor: Double, opposing: Double, attenuation: Double) -> Double {
    let fraction = min(1, amount / anchor)
    guard fraction > 0 else { return 0 }
    return amount * (fraction / (fraction + attenuation * opposing))
  }
}
