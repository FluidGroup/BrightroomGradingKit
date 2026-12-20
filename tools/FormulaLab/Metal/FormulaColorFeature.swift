import BrightroomParametric
import CoreImage
import Foundation

/// Experimental five-control pass. No reference image or calibration texture
/// is needed at runtime. The slider values and wheel uniforms are immutable.
struct FormulaColorFeature: ImageEffect, Equatable {
  typealias Triple = SIMD3<Double>
  typealias Vector = SIMD4<Double>

  private let uniforms: [Vector]
  private let library: URL

  enum Fault: Error {
    case unsupported(String)
    case invalidValue(String)
  }

  init(values: [String: Double], library: URL) throws {
    let wheelHues: Set<String> = [
      "ColorGradeMidtoneHue", "ColorGradeGlobalHue", "SplitToningShadowHue",
      "SplitToningHighlightHue",
    ]
    let positive: Set<String> = [
      "ColorGradeMidtoneSat", "ColorGradeGlobalSat", "SplitToningShadowSaturation",
      "SplitToningHighlightSaturation", "ColorGradeBlending",
    ]
    for (name, value) in values {
      let range =
        wheelHues.contains(name) ? 0.0...360 : (positive.contains(name) ? 0.0...100 : -100.0...100)
      guard value.isFinite, range.contains(value) else { throw Fault.invalidValue(name) }
    }
    self.library = library
    var consumed: Set<String> = []
    func n(_ key: String, _ fallback: Double = 0) -> Double {
      consumed.insert(key)
      return values[key] ?? fallback
    }
    func primary(_ name: String) -> Triple {
      Triple(n("Red" + name), n("Green" + name), n("Blue" + name))
    }
    let hue = Vector(primary("Hue") * 0.0033, n("Saturation") / 100)
    let purity = Vector(primary("Saturation") * 0.004, n("Vibrance") / 100)
    _ = n("ShadowTint")  // Inert in this developed-RGB experiment.

    let names = ["Red", "Orange", "Yellow", "Green", "Aqua", "Blue", "Purple", "Magenta"]
    let centers = [0.0, 30, 55, 95, 160, 230, 275, 330, 360].map { $0 / 60 }
    let gaps = (0..<8).map { centers[$0 + 1] - centers[$0] }
    var bands = [Triple]()
    for (i, name) in names.enumerated() {
      let turn = n("HueAdjustment" + name) / 100
      let gap = turn > 0 ? gaps[i] : gaps[(i + 7) % 8]
      bands.append(
        Triple(
          turn * max(0.5, 0.9 * gap),
          n("SaturationAdjustment" + name) / 100,
          n("LuminanceAdjustment" + name) / 100))
    }
    let slopes = (0..<8).map { i -> Vector in
      let left = (i + 7) % 8
      let right = (i + 1) % 8
      let a = bands[i] - bands[left]
      let b = bands[right] - bands[i]
      var tangent = Triple.zero
      for k in 0..<3 where a[k] * b[k] > 0 {
        let cap = 3 * min(abs(a[k] / gaps[left]), abs(b[k] / gaps[i]))
        let s = 1.5 * (a[k] + b[k]) / (gaps[left] + gaps[i])
        tangent[k] = min(max(s, -cap), cap)
      }
      return Vector(tangent, gaps[i])
    }

    let blending = n("ColorGradeBlending", 50) / 100
    let balance = n("SplitToningBalance") / 100
    let pivot = pow((0.555 - 0.4 * balance) / 1.055, 2.4)
    let wide = 3 * blending / (7 - 4 * blending)
    func wheel(_ zone: String) -> Vector {
      let shadow = zone == "Shadow"
      let split = shadow || zone == "Highlight"
      let prefix = (split ? "SplitToning" : "ColorGrade") + zone
      let h = (n(prefix + "Hue") / 60).truncatingRemainder(dividingBy: 6)
      let amount = n(prefix + (split ? "Saturation" : "Sat")) / 100
      var lum = n("ColorGrade" + zone + "Lum") / 100
      func unit(_ x: Double) -> Double { min(1, max(0, x)) }
      let rgb = Triple(unit(abs(h - 3) - 1), unit(2 - abs(h - 2)), unit(2 - abs(h - 4)))
      guard split else { return Vector(0.28 * amount * (2 * rgb - 1), lum) }
      if shadow && lum > 0 { lum *= 1 - 0.85 * max(0, balance) }
      if !shadow && lum < 0 { lum *= 1 + 0.85 * min(0, balance) }
      let low = shadow ? -0.95 : -0.8
      let weight = 0.9 + 0.2 * max(0, blending - 0.5)
      let y = (rgb * Triple(0.2880402, 0.7118741, 0.0000857)).sum()
      let scale = amount * weight * (1.5 - low) * (shadow ? 1 : -1)
      let tint = (rgb - y) * scale
      let offset = max(0, low - tint.min()) + min(0, 1.5 - tint.max())
      return Vector(tint + offset, lum)
    }
    let wheels = ["Shadow", "Midtone", "Highlight", "Global"].map(wheel)
    if let unknown = values.keys.first(where: { !consumed.contains($0) }) {
      throw Fault.unsupported(unknown)
    }
    let mix = bands.contains { $0 != .zero }
    let scene = hue != .zero || purity != .zero || mix
    let grade = wheels.contains { $0 != .zero }
    guard scene || grade else {
      uniforms = []
      return
    }
    var strength = 0.0
    for (name, value) in values
    where !name.hasPrefix("ColorGrade") && !name.hasPrefix("SplitToning") && name != "ShadowTint" {
      strength = max(strength, abs(value))
    }
    let options = Vector(scene ? 1 : 0, mix ? 1 : 0, grade ? 1 : 0, min(1, strength))
    var all = [hue, purity, options]
    for i in bands.indices { all.append(Vector(bands[i], centers[i])) }
    all += slopes
    all += wheels
    all.append(Vector(pivot, wide, 0, 0))
    uniforms = all
  }

  func apply(to image: CIImage, context: FeatureEvaluationContext) throws -> CIImage {
    try FormulaProgram.color.evaluate(image, uniforms: uniforms, library: library)
  }
}
