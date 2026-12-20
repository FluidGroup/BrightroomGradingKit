import BrightroomParametric
import CoreImage
import Foundation

/// Estimate one pivot for the entire input, then apply the same tone curve
/// independently to every tile. Both operations stay in the Core Image graph.
nonisolated enum ContrastRecipe {

  private static let meter = Result {
    try CIKernel(functionName: "gradingContrastMeter", fromMetalLibraryData: ColorAdjustmentMetalLibrary.data())
  }

  private static let response = Result {
    try CIColorKernel(functionName: "gradingContrast", fromMetalLibraryData: ColorAdjustmentMetalLibrary.data())
  }

  static func apply(to image: CIImage, strength: Double) throws -> CIImage {
    guard !image.extent.isEmpty else { return image }
    return try ColorAdjustmentKernelSpace.apply(to: image, kernelName: "gradingContrast") { input in
      let mean = try meanExponent(input)
      let value = strength > 0 ? 0.76 * strength : exp2(strength) - 1
      guard let output = try response.get().apply(
        extent: input.extent,
        arguments: [input, mean.clampedToExtent(), Float(value)]
      ) else {
        throw GradingImplementation.RenderingError.imageCreationFailed("gradingContrast")
      }
      return output
    }
  }

  private static func meanExponent(_ input: CIImage) throws -> CIImage {
    let bounds = input.extent
    guard !bounds.isInfinite, bounds.width.isFinite, bounds.height.isFinite else {
      // There is no global average for an unbounded input. Zero coverage
      // selects the same fixed pivot as an entirely transparent input.
      return CIImage(color: .clear).cropped(to: CGRect(x: 0, y: 0, width: 1, height: 1))
    }
    // Keep at least one complete sample across a very narrow image. Both
    // axes use the entire input even when the shorter size rounds down.
    let scale = min(1, 512 / max(bounds.width, bounds.height))
    let width = max(1, (bounds.width * scale).rounded())
    let height = max(1, (bounds.height * scale).rounded())
    let sx = width / bounds.width
    let sy = height / bounds.height
    let transform = CGAffineTransform(
      a: sx, b: 0, c: 0, d: sy, tx: -bounds.minX * sx, ty: -bounds.minY * sy)
    let guide = input.transformed(by: transform, highQualityDownsample: true)
      .cropped(to: CGRect(x: 0, y: 0, width: width, height: height))
    let table = PrimaryToneSamples.table
    guard let field = try meter.get().apply(
      extent: guide.extent,
      roiCallback: { index, rect in index == 0 ? rect : table.extent },
      arguments: [guide, table]
    ) else {
      throw GradingImplementation.RenderingError.imageCreationFailed("gradingContrastMeter")
    }
    let mean = field.applyingFilter("CIAreaAverage", parameters: [kCIInputExtentKey: CIVector(cgRect: field.extent)])
    // Share only the one-pixel statistic across export strips. Never retain
    // the full-resolution source or reuse another evaluation's measurement.
    return try CacheScope.input(mean).insertingIntermediate(cache: true)
  }
}
