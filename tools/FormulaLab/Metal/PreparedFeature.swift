import BrightroomParametric
import CoreImage
import Foundation

/// The fixture compiler supplies just the per-edit constants. Every pixel
/// is evaluated in Metal by a regular Core Image graph.
struct PreparedFeature: ImageEffect, Equatable {
  struct Pass: Decodable, Equatable, Sendable {
    enum Name: String, Decodable, Sendable {
      case exposure, balance, contrast, parametric, vignette
    }
    let name: Name
    let parameters: [SIMD4<Double>]
  }
  let pass: Pass
  let library: URL

  func apply(to image: CIImage, context: FeatureEvaluationContext) throws -> CIImage {
    var uniforms = pass.parameters
    let program: FormulaProgram
    switch (pass.name, uniforms.count) {
    case (.exposure, 5): program = .exposure
    case (.balance, 8):
      guard Set([uniforms[3].x, uniforms[3].y, uniforms[3].z]) == [0, 1, 2] else {
        throw CocoaError(.coderInvalidValue)
      }
      program = .balance
    case (.contrast, 1): program = .contrast
    case (.parametric, 3): program = .parametric
    case (.vignette, 2):
      let frame = image.extent
      uniforms.append(.init(frame.minX, frame.minY, frame.width, frame.height))
      program = .vignette
    default: throw CocoaError(.coderInvalidValue)
    }
    return try program.evaluate(image, uniforms: uniforms, library: library)
  }
}
