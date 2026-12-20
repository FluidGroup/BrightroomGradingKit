import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation
import Testing

/// Public API only. The ramp and the surrounding field must be rendered
/// together because both contribute to the measured pivot.
@Suite(.serialized)
struct ContrastCalibrationTests {

  private let renderer = FeatureRenderer(adjustmentRendering: makeGradingRendering())

  private func image(_ values: [SIMD4<Float>], width: Int) -> CIImage {
    CIImage(bitmapData: values.withUnsafeBytes { Data($0) },
      bytesPerRow: width * MemoryLayout<SIMD4<Float>>.stride,
      size: CGSize(width: width, height: values.count / width), format: .RGBAf,
      colorSpace: RenderingFixtures.workingColorSpace)
  }

  private func wedge(field: SIMD3<Float>, alpha: Float = 1) -> CIImage {
    let pixels = (0..<8192).map { index -> SIMD4<Float> in
      if index >= 512 { return SIMD4(field * alpha, alpha) }
      let x = (Double(index) / 511 * 65535).rounded() / 65535
      let y = x <= 0.04045 ? x / 12.92 : pow((x + 0.055) / 1.055, 2.4)
      return SIMD4(SIMD3(repeating: Float(y) * alpha), alpha)
    }
    return image(pixels, width: 128)
  }

  private func render(_ input: CIImage, _ amount: Double) throws -> CIImage {
    try renderer.makeImage(from: input, feature: ContrastFeature(lightroomAmount: amount))
  }

  @Test func measuredRampChangesWithItsSurround() throws {
    // gk5-contrast, gray-5 and gray-95. Each target is the original green
    // channel plus the measured response relative to its own neutral export.
    func check(_ field: Float, _ amount: Double, _ expected: [Float]) throws {
      let input = wedge(field: SIMD3(repeating: field))
      let output = try render(input, amount)
      let values = RenderingFixtures.pixels(of: output)
      #expect(output.extent == input.extent)
      for (index, target) in zip([100, 216, 350, 450], expected) {
        #expect(abs(values[index * 4 + 1] - target) < 0.001)
      }
    }
    try check(0.003936, 100, [0.0132089, 0.1838124, 0.6205644, 0.9015649])
    try check(0.889997, 100, [0.0109805, 0.0691116, 0.3422720, 0.8253312])
    try check(0.003936, -100, [0.0550934, 0.1281741, 0.2925018, 0.6011062])
    try check(0.889997, -100, [0.0537828, 0.2264468, 0.4900543, 0.6863225])
  }

  @Test func colorAndOpacityMatchTheMeteredField() throws {
    // gk5-color-3-e2702f1e0e47. The cyan response extends beyond Display P3.
    let expected = SIMD3<Float>(-0.1626521, 0.9924444, 1.0001857)
    for alpha: Float in [1, 0.5, 0] {
      let output = try render(wedge(field: SIMD3(0, 1, 1), alpha: alpha), 100)
      let pixel = RenderingFixtures.pixels(of: output).suffix(4)
      for (sample, target) in zip(pixel, [expected.x, expected.y, expected.z, 1]) {
        #expect(abs(sample - target * alpha) < 0.001)
      }
    }
  }

  @Test func everyTileUsesTheSamePivotAndTransparentPaddingHasNoWeight() throws {
    let input = wedge(field: SIMD3(repeating: 0.003936))
    let padded = input.composited(over: CIImage(color: .clear)
      .cropped(to: CGRect(x: 0, y: 0, width: 128, height: 128)))
    let output = try render(input, 75)
    let expected = RenderingFixtures.pixels(of: output)
    // The first four bitmap rows are at the top of the Core Image extent.
    let roi = CGRect(x: 0, y: input.extent.maxY - 4, width: 128, height: 4)
    let count = Int(roi.width * roi.height) * 4
    for image in [output, try render(padded, 75)] {
      let tile = RenderingFixtures.pixels(of: image.cropped(to: roi))
      let error = RenderingFixtures.maximumDifference(tile, Array(expected.prefix(count)))
      #expect(error < 0.0002)
    }
  }

  @Test func downsamplingKeepsTheMeterOnTranslatedOnePixelStrips() throws {
    let color = SIMD4<Float>(0.12, 0.25, 0.6, 1)
    let sample = image([color], width: 1)
    let expected = RenderingFixtures.pixels(of: try render(sample, 80))
    let strip = Array(repeating: color, count: 2_048)
    for width in [1, strip.count] {
      let input = image(strip, width: width)
        .transformed(by: CGAffineTransform(translationX: -853, y: 41))
      let output = try render(input, 80)
      // FeatureRenderer moves the source to zero origin at chain entry.
      try #require(output.extent == CGRect(origin: .zero, size: input.extent.size))
      let center = CGRect(x: floor(output.extent.midX), y: floor(output.extent.midY), width: 1, height: 1)
      let pixel = RenderingFixtures.pixels(of: output.cropped(to: center))
      #expect(RenderingFixtures.maximumDifference(expected, pixel) < 0.0002)
    }
  }

  @Test func unitsNeutralClampingAndExtendedRange() throws {
    let input = wedge(field: SIMD3(0.3, 0.2, 0.4))
    #expect(ContrastFeature(lightroomAmount: -8).value == -0.08)
    #expect(try render(input, 0) === input)
    #expect(try render(input, .nan) === input)
    #expect(try render(input, .infinity) === input)
    for amount in [-100.0, 100] {
      RenderingFixtures.expectPixelsMatch(try render(input, amount), try render(input, amount * 2))
    }
    let extended = image([SIMD4(-0.25, -0.25, -0.25, 1), SIMD4(1.5, 1.5, 1.5, 1)], width: 2)
    RenderingFixtures.expectPixelsMatch(extended, try render(extended, 60))
  }
}
