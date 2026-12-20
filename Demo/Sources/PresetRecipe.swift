import BrightroomGradingKit
import BrightroomParametric
import Foundation

/// Maps supported top-level XMP fields to developed-image adjustments.
struct PresetRecipe {

  struct Setting: Identifiable, Sendable {

    enum Status: String, Sendable {
      case approximate = "Approximate"
      case notApplied = "Not applied"
      case metadata = "Metadata"
    }

    let id: String
    let value: String
    let status: Status

  }

  let effects: [AnyImageEffect]
  let settings: [Setting]

  init(preset: XMPPreset) {
    var effects: [AnyImageEffect] = []
    var applied: Set<String> = []

    func number(_ key: String, range: ClosedRange<Double>) -> Double? {
      guard let values = preset.settings[key], values.count == 1,
        let value = Double(values[0]), value.isFinite, range.contains(value)
      else {
        return nil
      }
      applied.insert(key)
      return value
    }

    func primary(_ channel: String) -> ColorCalibrationFeature.Primary {
      .init(hue: number(channel + "Hue", range: -100...100) ?? 0,
        saturation: number(channel + "Saturation", range: -100...100) ?? 0)
    }

    // Shadow Tint stays in the disclosure as not applied for developed RGB.
    let calibration = ColorCalibrationFeature(
      red: primary("Red"), green: primary("Green"), blue: primary("Blue"))
    if calibration != ColorCalibrationFeature() {
      effects.append(.init(calibration))
    }

    if let value = number("Exposure2012", range: -5...5), value != 0 {
      effects.append(.init(ExposureFeature(ev: value)))
    }
    if let value = number("Contrast2012", range: -100...100), value != 0 {
      effects.append(.init(ContrastFeature(lightroomAmount: value)))
    }
    let highlights = number("Highlights2012", range: -100...100) ?? 0
    let shadows = number("Shadows2012", range: -100...100) ?? 0
    if highlights != 0 && shadows != 0 {
      effects.append(.init(HighlightsShadowsFeature(highlights: highlights, shadows: shadows)))
    } else if highlights != 0 {
      effects.append(.init(HighlightsFeature(lightroomAmount: highlights)))
    } else if shadows != 0 {
      effects.append(.init(ShadowsFeature(lightroomAmount: shadows)))
    }
    if let value = number("Vibrance", range: -100...100), value != 0 {
      effects.append(.init(VibranceFeature(amount: value)))
    }
    if let value = number("Saturation", range: -100...100), value != 0 {
      effects.append(.init(SaturationFeature(value: value / 100)))
    }

    // The regions share split positions. Accept all supplied curve fields
    // together so invalid positions never silently produce a different curve.
    if let curve = Self.parametricCurve(preset, applied: &applied),
      curve.shadows != 0 || curve.darks != 0 || curve.lights != 0 || curve.highlights != 0 {
      effects.append(.init(curve))
    }

    var curves = ToneCurveFeature.Curves.neutral
    for (key, channel) in [
      ("ToneCurvePV2012", ToneCurveFeature.Channel.y),
      ("ToneCurvePV2012Red", .red),
      ("ToneCurvePV2012Green", .green),
      ("ToneCurvePV2012Blue", .blue),
    ] {
      guard let values = preset.settings[key] else {
        continue
      }
      let points = values.compactMap { value -> ToneCurve.Point? in
        let pair = value.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }
        guard pair.count == 2, let x = Double(pair[0]), let y = Double(pair[1]) else {
          return nil
        }
        return .init(input: x / 255, output: y / 255)
      }
      if points.count == values.count, let curve = ToneCurve(validating: points) {
        curves[channel] = curve
        applied.insert(key)
      }
    }
    if !curves.isDefault {
      effects.append(.init(ToneCurveFeature(curves: curves)))
    }

    var bands = ColorMixerFeature.Bands.neutral
    for (name, band) in [
      ("Red", ColorMixerFeature.Band.red), ("Orange", .orange),
      ("Yellow", .yellow), ("Green", .green), ("Aqua", .aqua),
      ("Blue", .blue), ("Purple", .purple), ("Magenta", .magenta),
    ] {
      bands[band] = .init(
        hue: number("HueAdjustment\(name)", range: -100...100) ?? 0,
        saturation: number("SaturationAdjustment\(name)", range: -100...100) ?? 0,
        luminance: number("LuminanceAdjustment\(name)", range: -100...100) ?? 0
      )
    }
    if !bands.isIdentity {
      effects.append(.init(ColorMixerFeature(bands: bands)))
    }

    let metadata: Set<String> = [
      "Name", "ShortName", "Description", "Group", "UUID", "Version", "ProcessVersion",
      "PresetType", "Cluster", "Copyright", "ContactInfo", "SupportsAmount",
      "SupportsColor", "SupportsMonochrome", "SupportsHighDynamicRange",
      "SupportsNormalDynamicRange", "SupportsSceneReferred", "SupportsOutputReferred",
      "CameraModelRestriction", "HasSettings", "AlreadyApplied",
    ]
    self.effects = effects
    self.settings = preset.settings.keys.sorted().map { key in
      let status: Setting.Status
      if applied.contains(key) {
        status = .approximate
      } else if metadata.contains(key) {
        status = .metadata
      } else {
        status = .notApplied
      }
      return .init(id: key, value: preset.settings[key, default: []].joined(separator: "; "), status: status)
    }
  }

  private static func parametricCurve(_ preset: XMPPreset, applied: inout Set<String>) -> ParametricCurveFeature? {
    var fields: Set<String> = []
    func value(_ key: String, default fallback: Double = 0) -> Double {
      guard let values = preset.settings[key] else { return fallback }
      fields.insert(key)
      guard values.count == 1, let amount = Double(values[0]) else { return .nan }
      return amount
    }
    guard let splits = ParametricCurveFeature.Splits(
      shadow: value("ParametricShadowSplit", default: 25),
      midtone: value("ParametricMidtoneSplit", default: 50),
      highlight: value("ParametricHighlightSplit", default: 75)),
      let curve = ParametricCurveFeature(
        validatingShadows: value("ParametricShadows"), darks: value("ParametricDarks"),
        lights: value("ParametricLights"), highlights: value("ParametricHighlights"), splits: splits)
    else { return nil }
    applied.formUnion(fields)
    return curve
  }

}
