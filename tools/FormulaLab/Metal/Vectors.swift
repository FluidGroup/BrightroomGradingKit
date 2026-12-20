import BrightroomParametric
import CoreImage
import Foundation

extension FormulaMetal {
  struct VectorSet: Decodable {
    let width, height: Int
    let values: [[String: Double]]
    let headroom: Double
    let passes: [PreparedFeature.Pass?]
  }

  static func vectors(directory: URL, library: URL) throws {
    for invalid in [
      ["Vibrance": Double.nan], ["BlueHue": .infinity], ["Saturation": -101.0],
      ["ColorGradeMidtoneHue": 361.0], ["SplitToningShadowSaturation": -1.0],
      ["ColorGradeBlending": 100.5], ["Exposure2012": 0.5],
    ] {
      guard (try? FormulaColorFeature(values: invalid, library: library)) == nil else {
        throw CocoaError(.coderInvalidValue)
      }
    }
    guard
      (try? FormulaPointsFeature(values: ["Whites2012": 100], whiteStops: nil, library: library))
        == nil,
      (try? FormulaPointsFeature(values: ["Blacks2012": 0], whiteStops: nil, library: library))
        != nil
    else { throw CocoaError(.coderInvalidValue) }
    let request = try JSONDecoder().decode(
      VectorSet.self,
      from: Data(contentsOf: directory.appending(path: "params.json")))
    let width = request.width
    let height = request.height
    let stride = width * 16
    let data = try Data(contentsOf: directory.appending(path: "input.f32"))
    precondition(data.count == stride * height)
    let source = CIImage(
      bitmapData: data, bytesPerRow: stride,
      size: .init(width: width, height: height), format: .RGBAf, colorSpace: space)
    let context = CIContext(options: [
      .workingColorSpace: space, .workingFormat: CIFormat.RGBAf,
      .cacheIntermediates: false,
    ])
    let renderer = FeatureRenderer()
    for (i, p) in request.values.enumerated() {
      let feature: AnyImageEffect
      if let pass = request.passes[i] {
        feature = AnyImageEffect(PreparedFeature(pass: pass, library: library))
      } else {
        feature = try self.feature(p, whiteStops: request.headroom, library: library)
      }
      let output = try renderer.makeImage(from: source, feature: feature)
      precondition(output.extent == source.extent)
      var buffer = [SIMD4<Float>](repeating: .zero, count: width * height)
      context.render(
        output, toBitmap: &buffer, rowBytes: stride, bounds: output.extent,
        format: .RGBAf, colorSpace: space)
      try buffer.withUnsafeBytes {
        try Data($0).write(to: directory.appending(path: "\(i).f32"), options: .withoutOverwriting)
      }
    }
  }
}
