import BrightroomParametric
import CoreImage
import Foundation

nonisolated enum CameraRawGrainRecipe {

  /// Two independent standard normal fields anchored to full-resolution pixel centers.
  private static func noise(seed: UInt32) throws -> CIImage {
    // Two 16-bit words preserve all seed bits through Core Image's float ABI.
    let words = CIVector(x: CGFloat(seed & 0xffff), y: CGFloat(seed >> 16))
    guard let field = try kernels.get().noise.apply(
      extent: .infinite, roiCallback: { _, rect in rect }, arguments: [words]
    ) else { throw FeatureEvaluationError.imageCreationFailed("brightroomGrainNoise") }
    return field
  }

  /// Filters the whole-resolution field before sampling it at preview resolution.
  private static func sampledField(_ field: CIImage, extent: CGRect, scale: CGFloat) -> CIImage {
    guard scale != 1 else { return field.cropped(to: extent) }
    let bounds = extent.applying(.init(scaleX: 1 / scale, y: 1 / scale))
      .insetBy(dx: -4 / scale, dy: -4 / scale)
    return field.cropped(to: bounds).applyingFilter("CILanczosScaleTransform", parameters: [
      kCIInputScaleKey: scale, "inputAspectRatio": 1,
    ]).cropped(to: extent)
  }


  static func apply(_ feature: GrainFeature.CameraRaw, to image: CIImage, context: FeatureEvaluationContext) throws -> CIImage {
    let amount = feature.amount
    let size = feature.size
    let roughness = feature.roughness
    let seed = feature.seed
    guard amount > 0, !image.extent.isEmpty else { return image }
    let extent = context.chainEntryExtent(for: image)
    let scale = context.renderScale
    let sourceScale = sqrt(extent.width / 6000) * sqrt(extent.height / 4000) / scale
    guard !extent.isInfinite, sourceScale.isFinite else {
      throw FeatureEvaluationError.imageCreationFailed("Camera Raw grain requires a finite source extent")
    }
    // The two measured grain widths include a pixel-sized component. Area
    // supplies the rotation-invariant scale between the two source sizes.
    let sigma = hypot(0.21, 1.125 * sourceScale * size / 42)
    let deviation = 0.0648 * (amount / 100) / pow(sigma, 0.53)
    let detailSigma = 0.5 * sourceScale * max(0, size - 25) / 17 * sqrt(amount / 20) * scale
    let kernels = try Self.kernels.get()
    let noise = try noise(seed: seed).applyingGaussianBlur(sigma: sigma)

    // At the measured roughness the residual is Gaussian. Vary its tails
    // while preserving unit variance, before filtering the field for previews.
    let exponent = (roughness + 70) / 140
    let moment = pow(2, exponent) * tgamma(exponent + 0.5) / sqrt(.pi)
    guard let texture = kernels.shape.apply(extent: .infinite, arguments: [
      noise, 1 / Self.gaussianNoiseDeviation(sigma: sigma), exponent, deviation / sqrt(moment),
    ]) else { throw FeatureEvaluationError.imageCreationFailed("Camera Raw grain texture") }
    let sampled = sampledField(texture, extent: image.extent, scale: scale)

    return try ColorAdjustmentKernelSpace.apply(to: image, kernelName: "Camera Raw grain") { input in
      guard let encoded = kernels.encode.apply(extent: input.extent, arguments: [input]) else {
        throw FeatureEvaluationError.imageCreationFailed("Camera Raw grain encoding")
      }
      let softened = detailSigma > 0
        ? encoded.clampedToExtent().applyingGaussianBlur(sigma: detailSigma).cropped(to: input.extent)
        : encoded
      guard let output = kernels.blend.apply(extent: input.extent, arguments: [input, softened, sampled])
      else { throw FeatureEvaluationError.imageCreationFailed("Camera Raw grain blend") }
      return output
    }
  }

  /// RMS of unit white noise after a separable, pixel-integrated Gaussian.
  /// Each dimension contributes the same sum of squared weights.
  private static func gaussianNoiseDeviation(sigma: Double) -> Double {
    if sigma >= 3 { return 1 / (2 * sqrt(.pi) * sigma) }
    let denominator = sqrt(2.0) * sigma
    let radius = Int(ceil(4 * sigma))
    var energy = 0.0
    for i in -radius...radius {
      let weight = (erf((Double(i) + 0.5) / denominator) - erf((Double(i) - 0.5) / denominator)) / 2
      energy += weight * weight
    }
    return energy
  }

  private static let kernels: Result<(noise: CIKernel, encode: CIColorKernel, shape: CIColorKernel, blend: CIColorKernel), FeatureEvaluationError> = {
    do {
      let data = try ColorAdjustmentMetalLibrary.data()
      return .success((
        try CIKernel(functionName: "brightroomGrainNoise", fromMetalLibraryData: data),
        try CIColorKernel(functionName: "brightroomGrainEncodeROMM", fromMetalLibraryData: data),
        try CIColorKernel(functionName: "brightroomGrainShape", fromMetalLibraryData: data),
        try CIColorKernel(functionName: "brightroomGrainBlendROMM", fromMetalLibraryData: data)
      ))
    } catch {
      return .failure(.kernelUnavailable(name: "Camera Raw grain", reason: String(describing: error)))
    }
  }()
}
