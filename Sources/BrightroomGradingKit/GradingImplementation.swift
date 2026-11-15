import BrightroomParametric
import CoreImage
import Foundation

/// A small, experimental SDR response, not a Lightroom-compatible renderer.
/// All other Brightroom adjustments explicitly retain their standard recipes.
public struct GradingImplementation: AdjustmentImplementation {

  private let exposureShoulder: Double

  public init(exposureShoulder: Double = 0.75) {
    self.exposureShoulder = exposureShoulder.isFinite ? min(1, max(0, exposureShoulder)) : 0.75
  }

  public var renderingIdentity: AdjustmentRendering.Identity {
    .init(
      implementation: "org.brightroom.grading.experimental-sdr",
      version: "1",
      configuration: "exposureShoulder=\(exposureShoulder);jointTone=1;neighborhood=0.02diagonal"
    )
  }

  public func apply(
    _ feature: ExposureFeature,
    to image: CIImage,
    context: FeatureEvaluationContext
  ) throws -> CIImage? {
    guard abs(feature.ev) > 0.0001 else { return image }
    return try Self.inKernelSpace(image) { input in
      guard let output = try Self.kernels.get().exposure.apply(
        extent: input.extent,
        arguments: [input, Float(feature.ev), Float(exposureShoulder)]
      ) else {
        throw RenderingError.imageCreationFailed("gradingExposure")
      }
      return output
    }
  }

  public func apply(
    _ feature: HighlightsShadowsFeature,
    to image: CIImage,
    context: FeatureEvaluationContext
  ) throws -> CIImage? {
    let h = feature.highlights.isFinite ? min(100, max(-100, feature.highlights)) / 100 : 0
    let s = feature.shadows.isFinite ? min(100, max(-100, feature.shadows)) / 100 : 0
    guard h != 0 || s != 0 else { return image }
    let extent = context.chainEntryExtent(for: image)
    let radius = hypot(extent.width, extent.height) * 0.02
    return try Self.inKernelSpace(image) { input in
      let guide = input.clampedToExtent()
        .applyingFilter("CIGaussianBlur", parameters: [kCIInputRadiusKey: radius])
        .cropped(to: input.extent)
      guard let output = try Self.kernels.get().jointTone.apply(
        extent: input.extent,
        arguments: [input, guide, Float(h), Float(s)]
      ) else {
        throw RenderingError.imageCreationFailed("gradingHighlightsShadows")
      }
      return output
    }
  }

  public enum RenderingError: Error {

    case missingLibrary(String)
    case kernelUnavailable(String)
    case imageCreationFailed(String)
  }

  private struct Kernels: Sendable {

    let exposure: CIColorKernel
    let jointTone: CIColorKernel
  }

  private static let kernels: Result<Kernels, any Error> = Result {
    #if targetEnvironment(macCatalyst)
    let platform = "catalyst"
    #elseif targetEnvironment(simulator)
    let platform = "simulator"
    #elseif os(iOS)
    let platform = "ios"
    #else
    let platform = "macos"
    #endif
    let name = "GradingKernels-\(platform)"
    guard let url = Bundle.module.url(forResource: name, withExtension: "metallib") else {
      throw RenderingError.missingLibrary(name)
    }
    let data = try Data(contentsOf: url)
    return try Kernels(
      exposure: CIColorKernel(functionName: "gradingExposure", fromMetalLibraryData: data),
      jointTone: CIColorKernel(functionName: "gradingHighlightsShadows", fromMetalLibraryData: data)
    )
  }

  private static func inKernelSpace(
    _ image: CIImage,
    operation: (CIImage) throws -> CIImage
  ) throws -> CIImage {
    guard let space = CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3),
          let input = image.matchedFromWorkingSpace(to: space) else {
      throw RenderingError.imageCreationFailed("extended-linear Display-P3 input")
    }
    let result = try operation(input)
    guard let output = result.matchedToWorkingSpace(from: space) else {
      throw RenderingError.imageCreationFailed("working-space output")
    }
    return output.cropped(to: image.extent)
  }
}
