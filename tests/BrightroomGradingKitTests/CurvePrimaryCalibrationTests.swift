import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation
import Testing

/// Public API only. Expected pixels are Lightroom Classic 16.1 response
/// differences added to the original linear P3 colors, never model outputs.
@Suite(.serialized)
struct CurvePrimaryCalibrationTests {

  private let renderer = FeatureRenderer(adjustmentRendering: makeGradingRendering())

  // Compact validation lattice nodes, with R moving fastest: (1,1,1),
  // (12,3,1), (2,9,14), (8,6,5), (3,9,5), (14,13,3), (14,14,14).
  private let patches: [SIMD3<Float>] = [
    SIMD3(0.0090803, 0.0090803, 0.0090803),
    SIMD3(0.5725278, 0.0392515, 0.0090803),
    SIMD3(0.0210726, 0.3112933, 0.7998339),
    SIMD3(0.2441070, 0.1372952, 0.0968031),
    SIMD3(0.0392515, 0.3112933, 0.0968031),
    SIMD3(0.7998339, 0.6806512, 0.0392515),
    SIMD3(0.7998339, 0.7998339, 0.7998339),
  ]

  private func image(_ pixels: [SIMD3<Float>], alpha: Float) -> CIImage {
    let values = pixels.map { SIMD4($0 * alpha, alpha) }
    return CIImage(bitmapData: values.withUnsafeBytes { Data($0) },
      bytesPerRow: values.count * MemoryLayout<SIMD4<Float>>.stride,
      size: CGSize(width: values.count, height: 1), format: .RGBAf,
      colorSpace: RenderingFixtures.workingColorSpace)
  }

  private func compare(_ feature: some ImageEffect, target: [SIMD3<Float>]) throws {
    for alpha: Float in [1, 0.5, 0] {
      let input = image(patches, alpha: alpha)
      let result = try renderer.makeImage(from: input, feature: feature)
      let expected = image(target, alpha: alpha)
      #expect(result.extent == input.extent)
      let error = RenderingFixtures.maximumDifference(result, expected)
      #expect(error < 0.002, "Maximum linear P3 or alpha error \(error) at alpha \(alpha)")
      let roi = CGRect(x: 2, y: 0, width: 3, height: 1)
      #expect(RenderingFixtures.maximumDifference(
        result.cropped(to: roi), expected.cropped(to: roi)) < 0.002)
    }
  }

  @Test func displacedSplitsAndStrongOpposingMoves() throws {
    // gk4-compact-validation-d12042faeb4d
    let splits = try #require(ParametricCurveFeature.Splits(shadow: 37, midtone: 53, highlight: 68))
    try compare(ParametricCurveFeature(shadows: 78, darks: -83, lights: 66, highlights: -75, splits: splits), target: [
      SIMD3(0.0014334, 0.0014334, 0.0014334),
      SIMD3(0.5735365, 0.0066483, 0.0004036),
      SIMD3(-0.0544485, 0.2792315, 0.8792592),
      SIMD3(0.1851547, 0.1027491, 0.0717061),
      SIMD3(0.0068377, 0.2997548, 0.0686506),
      SIMD3(0.8465583, 0.7173359, 0.0122860),
      SIMD3(0.8770813, 0.8770743, 0.8770772),
    ])
  }

  @Test func allThreePrimariesInteract() throws {
    // gk4-compact-validation-6a89bf871e10
    let primaries = ColorCalibrationFeature(red: .init(hue: 81, saturation: 76),
      green: .init(hue: -89, saturation: -76), blue: .init(hue: 53, saturation: -42))
    try compare(primaries, target: [
      SIMD3(0.0090803, 0.0090803, 0.0090803),
      SIMD3(0.1850337, 0.1026506, -0.0052465),
      SIMD3(0.3644517, 0.3409523, 0.9128697),
      SIMD3(0.1668860, 0.1495256, 0.0597843),
      SIMD3(0.1614365, 0.2787390, 0.0803061),
      SIMD3(0.5651690, 0.7180943, -0.0376462),
      SIMD3(0.7997527, 0.7998415, 0.7998334),
    ])
  }

  @Test func primaryCorrectionBeforeCurve() throws {
    // gk4-compact-validation-eeb4a028a006
    let splits = try #require(ParametricCurveFeature.Splits(shadow: 19, midtone: 48, highlight: 81))
    let calibration = ColorCalibrationFeature(red: .init(hue: 12, saturation: -8),
      green: .init(hue: 27, saturation: 9), blue: .init(hue: -32, saturation: 34))
    let curve = ParametricCurveFeature(shadows: -21, darks: 19, lights: 33, highlights: -24, splits: splits)
    let edit = FilterFeature(name: "Combined", id: "combined", effects: [.init(calibration), .init(curve)])
    try compare(edit, target: [
      SIMD3(0.0077433, 0.0077433, 0.0077433),
      SIMD3(1.0502689, 0.0479650, 0.0093756),
      SIMD3(-0.3591985, 0.3528315, 0.9806444),
      SIMD3(0.4545767, 0.1978900, 0.1359086),
      SIMD3(-0.0152482, 0.4479558, 0.1499109),
      SIMD3(1.1313443, 0.7525504, 0.1211974),
      SIMD3(0.8995244, 0.8995965, 0.8995358),
    ])
  }

  @Test func movedSplitsAndDevelopedRGBShadowTintHaveNoStandaloneEffect() throws {
    let source = image(patches, alpha: 1)
    let positions = try #require(ParametricCurveFeature.Splits(shadow: 5, midtone: 37, highlight: 88))
    #expect(try renderer.makeImage(from: source, feature: ParametricCurveFeature(splits: positions)) === source)
    for tint in [-100.0, 0, 100] {
      let calibration = ColorCalibrationFeature(shadowTint: tint)
      #expect(try renderer.makeImage(from: source, feature: calibration) === source)
      #expect(calibration.shadowTint == tint)
    }
  }
}
