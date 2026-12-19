import BrightroomParametric
import CoreImage
import Foundation

nonisolated enum ParametricCurveRecipe {

  private static let name = "gradingParametricCurve"
  private static let kernel = Result {
    try CIColorKernel(functionName: name, fromMetalLibraryData: ColorAdjustmentMetalLibrary.data())
  }

  static func apply(to image: CIImage, curve: ParametricCurveFeature) throws -> CIImage {
    // The upper region of each interval is the reflection of the lower one.
    let shadows = coefficients(curve.shadows)
    let darks = coefficients(curve.darks)
    let lights = coefficients(-curve.lights)
    let highlights = coefficients(-curve.highlights)
    let first = CIVector(x: shadows.x, y: darks.x, z: -lights.x, w: -highlights.x)
    let second = CIVector(x: shadows.y, y: darks.y, z: -lights.y, w: -highlights.y)
    let split = CIVector(
      x: linearPosition(curve.splits.shadow),
      y: linearPosition(curve.splits.midtone),
      z: linearPosition(curve.splits.highlight))
    return try ColorAdjustmentKernelSpace.apply(to: image, kernelName: name) { input in
      guard let output = try kernel.get().apply(
        extent: input.extent, arguments: [input, first, second, split]
      ) else {
        throw GradingImplementation.RenderingError.imageCreationFailed(name)
      }
      return output.cropped(to: image.extent)
    }
  }

  /// Endpoint slope changes of two successive cubics. Only a strong inward
  /// move needs the second one. Both curves are the identity at zero.
  private static func coefficients(_ amount: Double) -> SIMD2<Double> {
    let t = amount / 100
    if t >= 0 { return SIMD2(t * (1.5 + 0.5 * t), 0) }
    if t >= -0.5 { return SIMD2(t * (2.7 + 1.62 * t), 0) }
    let u = -t - 0.5
    return SIMD2(-0.945 - u * (0.12 - 0.02 * u), -u * (3 - 2 * u))
  }

  private static func linearPosition(_ percent: Double) -> Double {
    let x = percent / 100
    return x <= 0.04045 ? x / 12.92 : pow((x + 0.055) / 1.055, 2.4)
  }
}
