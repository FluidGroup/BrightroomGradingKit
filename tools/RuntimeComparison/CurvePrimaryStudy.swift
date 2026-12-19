import BrightroomGradingKit
import BrightroomParametric

/// Admit only exact control families. A cross-control case is measured as
/// one edit, and tint-only diagnostics stay out of primary accuracy scores.
enum CurvePrimaryStudy: String {
  case curve = "parametric-curve"
  case primaries = "color-calibration"
  case tint = "shadow-tint"
  case combined = "primaries-and-curve"

  private static let curveKeys: Set<String> = [
    "ParametricShadows", "ParametricDarks", "ParametricLights", "ParametricHighlights",
    "ParametricShadowSplit", "ParametricMidtoneSplit", "ParametricHighlightSplit",
  ]
  private static let primaryKeys: Set<String> = [
    "RedHue", "GreenHue", "BlueHue", "RedSaturation", "GreenSaturation", "BlueSaturation", "ShadowTint",
  ]

  func includes(_ keys: Set<String>) -> Bool {
    guard !keys.isEmpty else { return false }
    switch self {
    case .curve: return keys.isSubset(of: Self.curveKeys)
    case .primaries: return keys != ["ShadowTint"] && keys.isSubset(of: Self.primaryKeys)
    case .tint: return keys == ["ShadowTint"]
    case .combined:
      return keys.isSubset(of: Self.primaryKeys.union(Self.curveKeys))
        && !keys.isDisjoint(with: Self.curveKeys) && !keys.isDisjoint(with: Self.primaryKeys)
    }
  }

  func identity(_ grading: GradingImplementation, installed: AdjustmentRendering) -> AdjustmentRendering.Identity {
    switch self {
    case .curve: grading.parametricCurve.identity
    case .primaries, .tint: grading.colorCalibration.identity
    case .combined: installed.identity
    }
  }

  func feature(_ p: [String: Double]) throws -> AnyImageEffect {
    guard let splits = ParametricCurveFeature.Splits(
      shadow: p["ParametricShadowSplit"] ?? 25, midtone: p["ParametricMidtoneSplit"] ?? 50,
      highlight: p["ParametricHighlightSplit"] ?? 75),
      let curve = ParametricCurveFeature(
        validatingShadows: p["ParametricShadows"] ?? 0, darks: p["ParametricDarks"] ?? 0,
        lights: p["ParametricLights"] ?? 0, highlights: p["ParametricHighlights"] ?? 0, splits: splits)
    else { throw ComparisonError.invalidParameters }
    func primary(_ channel: String) -> ColorCalibrationFeature.Primary? {
      .init(validatingHue: p[channel + "Hue"] ?? 0, saturation: p[channel + "Saturation"] ?? 0)
    }
    guard let red = primary("Red"), let green = primary("Green"), let blue = primary("Blue"),
      let calibration = ColorCalibrationFeature(
        validatingRed: red, green: green, blue: blue, shadowTint: p["ShadowTint"] ?? 0)
    else { throw ComparisonError.invalidParameters }

    switch self {
    case .curve: return AnyImageEffect(curve)
    case .primaries, .tint: return AnyImageEffect(calibration)
    case .combined: return AnyImageEffect(CombinedFeature(calibration: calibration, curve: curve))
    }
  }

  private struct CombinedFeature: ImageEffect, Equatable {
    let calibration: ColorCalibrationFeature
    let curve: ParametricCurveFeature

    var body: some ImageEffect {
      calibration
      curve
    }
  }
}
