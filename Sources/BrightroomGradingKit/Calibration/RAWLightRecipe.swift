// Copyright (c) 2026 Hiroshi Kimura (Muukii)

import BrightroomParametric
import CoreImage

/// The input is the opaque, unboosted image from the RAW decoder.
nonisolated enum RAWLightRecipe {

  private struct Kernels {
    let base: CIColorKernel
    let guide: CIColorKernel
    let localBand: CIColorKernel
    let stops: CIKernel
    let light: CIKernel
  }

  private static let kernels: Result<Kernels, FeatureEvaluationError> = {
    do {
      let data = try ColorAdjustmentMetalLibrary.data()
      return .success(Kernels(
        base: try CIColorKernel(functionName: "brightroomRAWBase", fromMetalLibraryData: data),
        guide: try CIColorKernel(functionName: "brightroomRAWGuide", fromMetalLibraryData: data),
        localBand: try CIColorKernel(functionName: "brightroomRAWLocalBand", fromMetalLibraryData: data),
        stops: try CIKernel(functionName: "brightroomRAWStops", fromMetalLibraryData: data),
        light: try CIKernel(functionName: "brightroomRAWLight", fromMetalLibraryData: data)))
    } catch {
      return .failure(.kernelUnavailable(name: "brightroomRAWLight", reason: String(describing: error)))
    }
  }()

  static func apply(
    to scene: CIImage, exposure: Float, highlightsShadows: HighlightsShadowsFeature,
    appleEmbedded: Bool
  ) throws -> CIImage {
    let bounds = scene.extent
    guard exposure.isFinite, !bounds.isInfinite, !bounds.isEmpty,
      bounds.width.isFinite, bounds.height.isFinite
    else {
      throw FeatureEvaluationError.imageCreationFailed("RAW light requires a finite exposure and image")
    }

    func strength(_ amount: Double) -> Double {
      amount.isFinite ? min(100, max(-100, amount)) / 100 : 0
    }
    let h = strength(highlightsShadows.highlights)
    let s = strength(highlightsShadows.shadows)
    let kernels = try kernels.get()
    let profile: Float = appleEmbedded ? 1 : 0
    return try ColorAdjustmentKernelSpace.apply(to: scene, kernelName: "brightroomRAWLight") { image in
      if h == 0 && s == 0 {
        guard let result = kernels.base.apply(extent: bounds, arguments: [image, exposure, profile]) else {
          throw FeatureEvaluationError.imageCreationFailed("RAW tone curve")
        }
        return result
      }

      // Statistics describe the entire source even when the consumer asks
      // for one export strip. Only the reduced guides and response are cached.
      let origin = bounds.origin
      let longEdge = max(bounds.width, bounds.height)
      let scale = min(1, 384 / longEdge)
      let guide = try makeGuide(image, scale: scale, kernels: kernels)
      func blur(_ field: CIImage, radius: CGFloat) -> CIImage {
        field.clampedToExtent().applyingFilter("CIGaussianBlur",
          parameters: [kCIInputRadiusKey: longEdge * scale * radius / 768])
          .cropped(to: guide.extent)
      }
      // The bilateral filter uses six overlapping luminance bands. Blur
      // their weights and weighted samples in pairs, then combine the
      // results at each source pixel's original luminance.
      func bands(startingAt first: Float) throws -> CIImage {
        guard let field = kernels.localBand.apply(extent: guide.extent, arguments: [guide, first]) else {
          throw FeatureEvaluationError.imageCreationFailed("RAW local light")
        }
        return blur(field, radius: 40).insertingIntermediate(cache: true).clampedToExtent()
      }
      let dark = try bands(startingAt: 0)
      let mid = try bands(startingAt: 2)
      let bright = try bands(startingAt: 4)
      let surround = blur(guide, radius: 120).insertingIntermediate(cache: true)
      // Simultaneous recovery and lift partially cancel at the same input level.
      let overlap = max(0, min(-h, s))
      let amount = CIVector(x: h + 0.15 * overlap, y: s - 0.085 * overlap)
      let stops = try response(for: guide, amount: amount, kernels: kernels)

      let geometry = CIVector(x: origin.x, y: origin.y, z: scale)
      guard let result = kernels.light.apply(extent: bounds, roiCallback: { index, rect in
        if index == 0 { return rect }
        if index == 5 { return stops.extent }
        return rect.offsetBy(dx: -origin.x, dy: -origin.y)
          .applying(.init(scaleX: scale, y: scale)).insetBy(dx: -1, dy: -1)
      }, arguments: [image, dark, mid, bright, surround.clampedToExtent(),
        stops.samplingLinear(), geometry, exposure, profile]) else {
        throw FeatureEvaluationError.imageCreationFailed("RAW light")
      }
      return result
    }
  }

  private static func makeGuide(_ image: CIImage, scale: CGFloat, kernels: Kernels) throws -> CIImage {
    let origin = image.extent.origin
    let local = image.transformed(by: .init(translationX: -origin.x, y: -origin.y))
    guard let field = kernels.guide.apply(extent: local.extent, arguments: [local]) else {
      throw FeatureEvaluationError.imageCreationFailed("RAW log luminance")
    }
    let extent = local.extent.applying(.init(scaleX: scale, y: scale))
    let guide = field.clampedToExtent().applyingFilter("CILanczosScaleTransform",
      parameters: [kCIInputScaleKey: scale, kCIInputAspectRatioKey: 1]).cropped(to: extent)
    return try CacheScope.input(guide).insertingIntermediate(cache: true)
  }

  private static func response(for guide: CIImage, amount: CIVector, kernels: Kernels) throws -> CIImage {
    let histogram = guide.applyingFilter("CIAreaHistogram", parameters: [
      kCIInputExtentKey: CIVector(cgRect: guide.extent), "inputCount": 128, "inputScale": 1,
    ]).insertingIntermediate(cache: true)
    guard let table = kernels.stops.apply(extent: CGRect(x: 0, y: 0, width: 12, height: 27),
      roiCallback: { _, _ in histogram.extent }, arguments: [histogram, amount])
    else {
      throw FeatureEvaluationError.imageCreationFailed("RAW highlight and shadow response")
    }
    return table.insertingIntermediate(cache: true)
  }
}
