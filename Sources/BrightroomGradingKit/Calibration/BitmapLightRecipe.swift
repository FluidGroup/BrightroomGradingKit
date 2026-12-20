import BrightroomParametric
import CoreImage
import Foundation

/// Both controls see the same developed RGB input. Only the reduced
/// luminance statistics are reused across export strips.
nonisolated enum BitmapLightRecipe {
  private static let meter = Result {
    try CIColorKernel(functionName: "bitmapLightMeter", fromMetalLibraryData: ColorAdjustmentMetalLibrary.data())
  }
  private static let response = Result {
    try CIColorKernel(functionName: "bitmapLight", fromMetalLibraryData: ColorAdjustmentMetalLibrary.data())
  }

  static func apply(to image: CIImage, highlights: Double, shadows: Double) throws -> CIImage {
    func strength(_ amount: Double) -> CGFloat {
      amount.isFinite ? min(100, max(-100, amount)) / 100 : 0
    }
    let h = strength(highlights)
    let s = strength(shadows)
    let bounds = image.extent
    guard h != 0 || s != 0, !bounds.isEmpty, !bounds.isInfinite else { return image }
    return try ColorAdjustmentKernelSpace.apply(to: image, kernelName: "bitmapLight") { input in
      let scale = min(1, 384 / max(bounds.width, bounds.height))
      let width = max(1, (bounds.width * scale).rounded())
      let height = max(1, (bounds.height * scale).rounded())
      let sx = width / bounds.width, sy = height / bounds.height
      let transform = CGAffineTransform(
        a: sx, b: 0, c: 0, d: sy, tx: -bounds.minX * sx, ty: -bounds.minY * sy)
      let extent = CGRect(x: 0, y: 0, width: width, height: height)
      let guide = input.transformed(by: transform, highQualityDownsample: true).cropped(to: extent)
      guard let moments = try meter.get().apply(extent: extent, arguments: [guide]) else {
        throw FeatureEvaluationError.imageCreationFailed("Bitmap luminance moments")
      }
      let field = try CacheScope.input(moments).insertingIntermediate(cache: true)
      func local(_ radius: CGFloat) -> CIImage {
        field.clampedToExtent()
          .applyingGaussianBlur(sigma: radius * max(width, height))
          .cropped(to: extent).insertingIntermediate(cache: true)
          .clampedToExtent().transformed(by: transform.inverted())
      }
      let mean = field.applyingFilter("CIAreaAverage", parameters: [kCIInputExtentKey: CIVector(cgRect: extent)])
        .insertingIntermediate(cache: true).clampedToExtent()
      guard let result = try response.get().apply(
        extent: bounds, arguments: [input, local(0.014), local(0.087), mean, CIVector(x: h, y: s)]
      ) else {
        throw FeatureEvaluationError.imageCreationFailed("Bitmap highlights and shadows")
      }
      return result
    }
  }
}
