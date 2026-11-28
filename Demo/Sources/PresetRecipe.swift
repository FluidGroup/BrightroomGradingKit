import BrightroomParametric
import Foundation

/// An exploratory mapping to Brightroom's algorithms, not an Adobe rendering recipe.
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

    if let value = number("Exposure2012", range: -5...5), value != 0 {
      effects.append(.init(ExposureFeature(ev: value)))
    }
    if let value = number("Contrast2012", range: -100...100), value != 0 {
      effects.append(.init(ContrastFeature(value: value / 100)))
    }
    if let value = number("Highlights2012", range: -100...100), value != 0 {
      effects.append(.init(HighlightsFeature(value: -value / 100)))
    }
    if let value = number("Shadows2012", range: -100...100), value != 0 {
      effects.append(.init(ShadowsFeature(value: value / 100)))
    }
    if let value = number("Saturation", range: -100...100), value != 0 {
      effects.append(.init(SaturationFeature(value: value / 100)))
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

}
