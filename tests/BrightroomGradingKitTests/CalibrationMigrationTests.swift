import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation
import Testing

struct CalibrationMigrationTests {

  @Test func installedCalculationsMatchFrozenCalibratedBrightroom() throws {
    let space = CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3)!
    let bounds = CGRect(x: 0, y: 0, width: 32, height: 32)
    var input = [Float]()
    for y in 0..<32 {
      for x in 0..<32 {
        let alpha: Float = x < 4 ? 0.4 : 1
        input += [Float(x) / 31 * alpha, Float(y) / 31 * alpha, Float((x * 7 + y * 3) % 32) / 31 * alpha, alpha]
      }
    }
    let image = CIImage(bitmapData: input.withUnsafeBytes { Data($0) }, bytesPerRow: 32 * 16, size: bounds.size, format: .RGBAf, colorSpace: space)
    let context = CIContext(options: [.workingFormat: CIFormat.RGBAf, .workingColorSpace: space])
    var cases: [(String, AnyImageEffect)] = []
    for amount in [-75.0, -25, 25, 75] {
      cases += [
        ("whites-\(amount)", AnyImageEffect(WhitesFeature(amount: amount))),
        ("blacks-\(amount)", AnyImageEffect(BlacksFeature(amount: amount))),
        ("saturation-\(amount)", AnyImageEffect(SaturationFeature(value: amount / 100))),
        ("highlights-\(amount)", AnyImageEffect(HighlightsFeature(value: -amount / 100))),
        ("shadows-\(amount)", AnyImageEffect(ShadowsFeature(value: amount / 100))),
        ("joint-\(amount)", AnyImageEffect(HighlightsShadowsFeature(highlights: amount, shadows: -amount))),
        ("clarity-\(amount)", AnyImageEffect(ClarityFeature(amount: amount))),
        ("texture-\(amount)", AnyImageEffect(TextureFeature(amount: amount))),
        ("dehaze-\(amount)", AnyImageEffect(DehazeFeature(amount: amount))),
      ]
      var bands = ColorMixerFeature.Bands()
      bands[.red] = .init(hue: amount, saturation: -amount / 2, luminance: amount / 3)
      bands[.blue] = .init(hue: -amount / 2, saturation: amount / 3, luminance: -amount / 4)
      cases.append(("mixer-\(amount)", AnyImageEffect(ColorMixerFeature(bands: bands))))
      let grading = ColorGradingFeature(shadows: .init(hue: 220, saturation: abs(amount), luminance: amount),
        midtones: .init(hue: 90, saturation: abs(amount) / 2, luminance: -amount / 3),
        highlights: .init(hue: 35, saturation: abs(amount) / 3, luminance: -amount / 2),
        global: .init(hue: 140, saturation: 5, luminance: amount / 4), blending: 60, balance: amount / 2)
      cases.append(("grading-\(amount)", AnyImageEffect(grading)))
    }
    cases.append(("camera-raw-grain", AnyImageEffect(GrainFeature.CameraRaw(amount: 30, size: 42, roughness: 70, seed: 123))))
    #if os(iOS)
    let baselineName = "CalibratedFeatureBaseline-iOS"
    #else
    let baselineName = "CalibratedFeatureBaseline"
    #endif
    let url = try #require(Bundle.module.url(forResource: baselineName, withExtension: "json"))
    let baseline = try JSONDecoder().decode([String: [Float]].self, from: Data(contentsOf: url))
    #expect(Set(cases.map(\.0)) == Set(baseline.keys))
    var setup = AdjustmentRendering.Setup()
    GradingImplementation(tonalPoints: .calibrated).install(into: &setup)
    let renderer = FeatureRenderer(adjustmentRendering: setup.makeRendering())
    for (name, feature) in cases {
      let graph = try renderer.makeImage(from: image, feature: feature)
      var output = [Float](repeating: 0, count: 32 * 32 * 4)
      context.render(graph, toBitmap: &output, rowBytes: 32 * 16, bounds: bounds, format: .RGBAf, colorSpace: space)
      let expected = try #require(baseline[name])
      #expect(output.count == expected.count)
      #expect(output.allSatisfy { $0.isFinite })
      let maximumError = zip(output, expected).map { abs($0 - $1) }.max() ?? .infinity
      #expect(maximumError < 0.00001, "\(name): maximum error \(maximumError)")
    }
  }
}
