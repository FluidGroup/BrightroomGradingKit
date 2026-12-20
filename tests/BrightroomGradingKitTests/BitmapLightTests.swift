import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation
import Testing

/// Public API only. Exercise the opt-in calculations without changing
/// the historical comparison fixtures.
@Suite(.serialized)
struct BitmapLightTests {
  private let grading = GradingImplementation(bitmapLight: .joint)

  private var renderer: FeatureRenderer {
    var setup = AdjustmentRendering.Setup()
    grading.install(into: &setup)
    return FeatureRenderer(adjustmentRendering: setup.makeRendering())
  }

  private func ramp(width: Int, height: Int, alpha: Float = 1) -> CIImage {
    let values = (0..<width).map { i in
      SIMD4<Float>(SIMD3(repeating: Float(i) / Float(width - 1) * alpha), alpha)
    }
    let row = values.withUnsafeBytes { Data($0) }
    return CIImage(bitmapData: Array(repeating: row, count: height).reduce(into: Data()) { $0.append($1) },
      bytesPerRow: row.count, size: CGSize(width: width, height: height),
      format: .RGBAf, colorSpace: RenderingFixtures.workingColorSpace)
  }

  @Test func individualAndPairedAmountsUseTheSameSignedResponse() throws {
    let source = ramp(width: 128, height: 80)
    let neutral = HighlightsShadowsFeature(highlights: 0, shadows: 0)
    #expect(try renderer.makeImage(from: source, feature: neutral) === source)
    let original = RenderingFixtures.pixels(of: source)
    for amount: Double in [-50, 50] {
      for h in [true, false] {
        let single = h ? AnyImageEffect(HighlightsFeature(lightroomAmount: amount))
          : AnyImageEffect(ShadowsFeature(lightroomAmount: amount))
        let pair = HighlightsShadowsFeature(highlights: h ? amount : 0, shadows: h ? 0 : amount)
        let individual = RenderingFixtures.pixels(of: try renderer.makeImage(from: source, feature: single))
        let joint = RenderingFixtures.pixels(of: try renderer.makeImage(from: source, feature: pair))
        #expect(individual == joint)
        let index = (h ? 84 : 16) * 4
        #expect((joint[index] - original[index]) * Float(amount) > 0)
      }
    }
    #expect(grading.highlights.identity != GradingImplementation().highlights.identity)
  }

  @Test func alphaAndTileBoundariesPreserveTheJointResponse() throws {
    let feature = HighlightsShadowsFeature(highlights: -71, shadows: 64)
    func result(_ alpha: Float) throws -> CIImage {
      try renderer.makeImage(from: ramp(width: 512, height: 128, alpha: alpha), feature: feature)
    }
    let opaque = try result(1)
    let pixels = RenderingFixtures.pixels(of: opaque)
    let translucent = RenderingFixtures.pixels(of: try result(0.5))
    #expect(zip(pixels, translucent).allSatisfy { abs($0 * 0.5 - $1) < 0.001 })
    #expect(try RenderingFixtures.pixels(of: result(0)).allSatisfy { $0 == 0 })
    let tile = opaque.cropped(to: CGRect(x: 0, y: 32, width: 512, height: 32))
    let strip = RenderingFixtures.pixels(of: tile)
    #expect(zip(strip, pixels.dropFirst(32 * 512 * 4)).allSatisfy { abs($0 - $1) < 0.0001 })
  }

  @Test func uniformFieldsRemainNeutral() throws {
    for level: CGFloat in [0.02, 0.18, 0.9] {
      let source = CIImage(color: .init(red: level, green: level, blue: level))
        .cropped(to: CGRect(x: 0, y: 0, width: 32, height: 16))
      let rendered = try renderer.makeImage(from: source,
        feature: HighlightsShadowsFeature(highlights: -50, shadows: 50))
      let pixels = RenderingFixtures.pixels(of: rendered)
      #expect(zip(pixels, RenderingFixtures.pixels(of: source)).allSatisfy { abs($0 - $1) < 0.0001 })
    }
  }

  @Test func guideScalesWithThePreview() throws {
    let feature = HighlightsShadowsFeature(highlights: -37, shadows: 17)
    func render(_ width: Int) throws -> [Float] {
      let input = ramp(width: width, height: width / 2)
      return RenderingFixtures.pixels(of: try renderer.makeImage(from: input, feature: feature))
    }
    let small = try render(192)
    let large = try render(768)
    for x in stride(from: 8, through: 184, by: 8) {
      #expect(abs(small[x * 4] - large[(x * 4 + 2) * 4]) < 0.015)
    }
  }
}
