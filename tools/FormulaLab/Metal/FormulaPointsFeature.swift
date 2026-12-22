import BrightroomParametric
import CoreImage
import Foundation

/// For positive Whites the study supplies one scalar computed by meter.py
/// from the entire input image, before evaluating any region of interest.
struct FormulaPointsFeature: ImageEffect, Equatable {
  private typealias Vector = SIMD4<Double>
  private let uniforms: [Vector]
  private let library: URL

  init(values: [String: Double], whiteStops: Double?, library: URL) throws {
    for (k, v) in values {
      guard ["Whites2012", "Blacks2012"].contains(k), v.isFinite, abs(v) <= 100 else {
        throw CocoaError(.coderInvalidValue)
      }
    }
    self.library = library
    let white = (values["Whites2012"] ?? 0) / 100
    let black = (values["Blacks2012"] ?? 0) / 100
    guard white != 0 || black != 0 else {
      uniforms = []
      return
    }
    func polynomial(_ x: Double, _ values: [Double]) -> Double {
      values.reversed().reduce(0) { $0 * x + $1 }
    }
    func row(_ x: Double, _ matrix: [[Double]]) -> [Double] {
      matrix[0].indices.map { j in polynomial(x, matrix.map { $0[j] }) }
    }
    // Evaluate all polynomials in the slider once per frame.
    let w: Double
    if white > 0 {
      guard let whiteStops, whiteStops.isFinite, (0...12).contains(whiteStops) else {
        throw CocoaError(.coderInvalidValue)
      }
      w = exp2(2 * whiteStops * pow(white, sqrt(2.0))) - 1
    } else {
      w = white
    }
    let roll = row(2 * max(0, -white) - 1, EndpointPolynomials.roll)
    let toe = row(2 * max(0, -black) - 1, EndpointPolynomials.toe)
    let u = max(0, (-black - 0.25) / 0.75)
    let depth = 0.02 * (-black) + u * u * polynomial(u, EndpointPolynomials.black)
    let lift = polynomial(black, EndpointPolynomials.lift)
    uniforms = [
      Vector(w, black, black > 0 ? lift : depth, min(1, max(abs(white), abs(black)) * 100)),
      Vector(roll[0], roll[1], roll[2], roll[3]),
      Vector(roll[4], roll[5], toe[4], 0),
      Vector(toe[0], toe[1], toe[2], toe[3]),
    ]
  }

  func apply(to image: CIImage, context: FeatureEvaluationContext) throws -> CIImage {
    try FormulaProgram.points.evaluate(image, uniforms: uniforms, library: library)
  }
}
