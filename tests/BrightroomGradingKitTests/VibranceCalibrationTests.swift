import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Testing

struct VibranceCalibrationTests {

  @Test func minimumVibranceRetainsColorAndPreservesAlpha() throws {
    let renderer = FeatureRenderer(adjustmentRendering: makeGradingRendering())
    // The red patch at (28, 4, 2) on the 32-cubed rgb-fit lattice.
    let color = CIColor(red: 28.0 / 31, green: 4.0 / 31, blue: 2.0 / 31, alpha: 0.5,
      colorSpace: CGColorSpace(name: CGColorSpace.displayP3)!)!
    let source = CIImage(color: color).cropped(to: CGRect(x: 0, y: 0, width: 1, height: 1))
    let output = try renderer.makeImage(from: source, feature: VibranceFeature(amount: -100))
    let pixel = RenderingFixtures.pixels(of: output)
    #expect(abs(pixel[3] - 0.5) < 0.0001)
    #expect(pixel[0] - pixel[1] > 0.15)
  }

  // Five off-grid P3 colors from the gk3-sdr rgb-validation chart. The targets
  // are the Lightroom TIFF response relative to its neutral export, plus input.
  @Test func heldOutLightroomResponses() throws {
    let pixels: [SIMD4<Float>] = [
      SIMD4(0.4524451, 0.2287824, 0.1731959, 1),
      SIMD4(0.1731959, 0.2287824, 0.4524451, 1),
      SIMD4(0.7689847, 0.0175236, 0.0069571, 1),
      SIMD4(0.0069571, 0.0175236, 0.7689847, 1),
      SIMD4(0.2287824, 0.2287824, 0.2287824, 1),
    ]
    let reduced: [SIMD4<Float>] = [
      SIMD4(0.3620944, 0.2291658, 0.1961643, 1),
      SIMD4(0.2244534, 0.2583275, 0.3944911, 1),
      SIMD4(0.6968287, 0.0736976, 0.0649421, 1),
      SIMD4(0.1366026, 0.1450131, 0.7425672, 1),
      SIMD4(0.2287448, 0.2287702, 0.2287679, 1),
    ]
    let increased: [SIMD4<Float>] = [
      SIMD4(0.4830739, 0.2220753, 0.1572435, 1),
      SIMD4(0.0784638, 0.1580767, 0.4785933, 1),
      SIMD4(0.7873381, 0.0113376, 0.0004402, 1),
      SIMD4(-0.0351620, -0.0238850, 0.7792075, 1),
      SIMD4(0.2287878, 0.2287657, 0.2287833, 1),
    ]
    let source = CIImage(bitmapData: pixels.withUnsafeBytes { Data($0) },
      bytesPerRow: pixels.count * MemoryLayout<SIMD4<Float>>.stride,
      size: CGSize(width: pixels.count, height: 1), format: .RGBAf,
      colorSpace: RenderingFixtures.workingColorSpace)
    let renderer = FeatureRenderer(adjustmentRendering: makeGradingRendering())
    #expect(try renderer.makeImage(from: source, feature: VibranceFeature()) === source)
    for (amount, target) in [(-37.0, reduced), (63.0, increased)] {
      let output = try renderer.makeImage(from: source, feature: VibranceFeature(amount: amount))
      let actual = RenderingFixtures.pixels(of: output)
      for (index, pixel) in target.enumerated() {
        for channel in 0..<4 {
          #expect(abs(actual[4 * index + channel] - pixel[channel]) < 0.003)
        }
      }
    }
  }
}
