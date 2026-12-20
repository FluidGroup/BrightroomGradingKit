// Copyright (c) 2026 Hiroshi Kimura (Muukii)

import BrightroomParametric
import CoreImage
import os

/// Give Core Image one distinct cache key per evaluation. A context shared
/// across short-lived RAW graphs can otherwise reuse a previous decoder's
/// pixels, even with cacheIntermediates disabled on the context. Every strip
/// of this graph still sees the same key. No pixels are held here.
nonisolated enum CacheScope {
  private static let counter = OSAllocatedUnfairLock(initialState: UInt64(0))

  private static let kernel: Result<CIColorKernel, FeatureEvaluationError> = {
    do {
      return .success(try CIColorKernel(
        functionName: "brightroomCacheScope", fromMetalLibraryData: ColorAdjustmentMetalLibrary.data()))
    } catch {
      return .failure(.kernelUnavailable(name: "brightroomCacheScope", reason: String(describing: error)))
    }
  }()

  static func input(_ image: CIImage) throws -> CIImage {
    let id = counter.withLock { value in
      value &+= 1
      return value
    }
    // All four components are exactly representable as Metal floats.
    let key = CIVector(x: CGFloat(id & 0xffff), y: CGFloat((id >> 16) & 0xffff),
      z: CGFloat((id >> 32) & 0xffff), w: CGFloat(id >> 48))
    guard let result = try kernel.get().apply(extent: image.extent, arguments: [image, key]) else {
      throw FeatureEvaluationError.imageCreationFailed("Scope cached input")
    }
    return result
  }
}
