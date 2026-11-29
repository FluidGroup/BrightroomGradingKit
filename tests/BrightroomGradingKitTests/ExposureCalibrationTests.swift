import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation
import Testing

/// Public API only; expected pixels are decoded from fixed Lightroom exports, not GradingKit.
@Suite(.serialized)
struct ExposureCalibrationTests {

  private struct Reference: Decodable {

    struct Sample: Decodable {
      let id: String
      let role: String
      let parameters: [String: Double]
      let input: [[Float]]
      let target: [[Float]]
      let neutral: [[Float]]
    }

    let cases: [Sample]
  }

  private let space = CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3)!

  private func image(_ rgb: [[Float]]) -> CIImage {
    let rgba: [Float] = rgb.flatMap { $0 + [1] }
    return rgba.withUnsafeBytes {
      CIImage(bitmapData: Data($0), bytesPerRow: rgb.count * 16,
        size: CGSize(width: rgb.count, height: 1), format: .RGBAf, colorSpace: space)
    }
  }

  private func pixels(_ image: CIImage) -> [[Float]] {
    let count = Int(image.extent.width)
    var values = [Float](repeating: 0, count: count * 4)
    let context = CIContext(options: [.workingColorSpace: space, .workingFormat: CIFormat.RGBAf])
    context.render(image, toBitmap: &values, rowBytes: count * 16,
      bounds: image.extent, format: .RGBAf, colorSpace: space)
    return stride(from: 0, to: values.count, by: 4).map { Array(values[$0..<$0 + 3]) }
  }

  @Test func positiveResponseImprovesAgainstFrozenLightroomSamples() throws {
    let url = try #require(Bundle.module.url(forResource: "ExposureReferenceSamples", withExtension: "json"))
    let reference = try JSONDecoder().decode(Reference.self, from: Data(contentsOf: url))
    #expect(reference.cases.count == 5)
    let renderer = FeatureRenderer(adjustmentRendering: makeGradingRendering())
    for sample in reference.cases {
      #expect(sample.role == "calibration")
      #expect(sample.input.count == 256)
      let ev = try #require(sample.parameters["Exposure2012"])
      let actual = pixels(try renderer.makeImage(from: image(sample.input), feature: ExposureFeature(ev: ev)))
      let gain = Float(pow(2, ev))
      var absolute: Float = 0
      var response: Float = 0
      var oldAbsolute: Float = 0
      var oldResponse: Float = 0
      for index in sample.input.indices {
        let input = sample.input[index]
        let old = input.map { $0 * gain / (1 + 0.75 * (gain - 1) * max($0, 0)) }
        let target = sample.target[index]
        let neutral = sample.neutral[index]
        absolute += (0..<3).map { abs(actual[index][$0] - target[$0]) }.max()!
        response += (0..<3).map { abs(actual[index][$0] - target[$0] - (input[$0] - neutral[$0])) }.max()!
        oldAbsolute += (0..<3).map { abs(old[$0] - target[$0]) }.max()!
        oldResponse += (0..<3).map { abs(old[$0] - target[$0] - (input[$0] - neutral[$0])) }.max()!
      }
      #expect(absolute / Float(sample.input.count) < 0.06, "\(sample.id)")
      #expect(response / Float(sample.input.count) < 0.06, "\(sample.id)")
      #expect(absolute < oldAbsolute * 0.6, "\(sample.id)")
      #expect(response < oldResponse * 0.6, "\(sample.id)")
    }
  }

  @Test func negativeExposureRetainsLinearGain() throws {
    let source = image([[-0.05, 0.2, 1.4], [0, 0.5, 1], [2, 0.25, 0.01]])
    for ev in [-4.0, -2, -1.3, -0.5] {
      let feature = ExposureFeature(ev: ev)
      let standard = pixels(try FeatureRenderer().makeImage(from: source, feature: feature))
      let graded = pixels(try FeatureRenderer(adjustmentRendering: makeGradingRendering())
        .makeImage(from: source, feature: feature))
      #expect(zip(standard.flatMap { $0 }, graded.flatMap { $0 }).allSatisfy { abs($0 - $1) < 0.000001 })
    }
  }

  @Test func neutralRampIsMonotoneAndKeepsExtendedRange() throws {
    let ramp = (0...256).map { index in [Float](repeating: Float(index) / 128 - 0.5, count: 3) }
    let renderer = FeatureRenderer(adjustmentRendering: makeGradingRendering())
    for ev in [0.001, 0.5, 1, 2, 4] {
      let result = pixels(try renderer.makeImage(from: image(ramp), feature: ExposureFeature(ev: ev)))
      #expect(result.flatMap { $0 }.allSatisfy { $0.isFinite })
      #expect(result.first![0] < 0)
      #expect(result.last![0] > 1)
      #expect(zip(result, result.dropFirst()).allSatisfy { $0[0] <= $1[0] })
      #expect(result.allSatisfy { abs($0[0] - $0[1]) < 0.00001 && abs($0[1] - $0[2]) < 0.00001 })
    }
  }

  @Test func exposureIdentityTracksTheNewCalibration() {
    let grading = GradingImplementation()
    #expect(grading.exposure.identity.version == "3")
    #expect(grading.exposure.identity.configuration.contains("gk3-sdr-positive-exposure-v1"))
    #expect(grading.highlightsShadows.identity.version == "2")
  }
}
