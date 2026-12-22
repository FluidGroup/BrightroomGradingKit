// Copyright (c) 2026 Hiroshi Kimura (Muukii)

import CoreImage
import Foundation

/// Shares the small analysis images of one lazy recipe across output tiles.
/// The only state is the input size. Core Image owns the cached pixels.
nonisolated enum GuideCache {
  case local
  case inputAndGuide
  case guideOnly

  init(input: CIImage) {
    let extent = input.extent
    let pixels = extent.width * extent.height
    guard !extent.isInfinite, pixels > 2048 * 2048 else {
      // Keep previews on their original local path.
      self = .local
      return
    }
    // Sharing an upstream edit saves repeated RAW work on 12 MP photos.
    // Limit that extra cache to inputs of at most 128 MiB at RGBAh.
    self = pixels <= 4096 * 4096 ? .inputAndGuide : .guideOnly
  }

  func reuse(_ field: CIImage) -> CIImage {
    self == .local ? field : field.insertingIntermediate(cache: true)
  }

  func sharedInput(_ input: CIImage) throws -> CIImage {
    guard self == .inputAndGuide else { return input }
    return try CacheScope.input(input).insertingIntermediate(cache: true)
  }

  /// Call after reducing the input and before any neighborhood filter or
  /// reduction. Requesting even a tiny output tile can otherwise force a
  /// full-resolution temporary for every upstream analysis branch.
  func reduced(_ field: CIImage) throws -> CIImage {
    // Place the scope immediately before the first cache. This avoids an
    // extra full-resolution pass when we share only the reduced guide.
    let guide = self == .guideOnly ? try CacheScope.input(field) : field
    let extent = guide.extent
    // Bound the source region of each reduction. Two bands for a 1024-pixel
    // guide still exceeded Core Image's budget at 48 MP. Caching just the
    // final guide is too late for the first render plan.
    let count = self == .guideOnly && max(extent.width, extent.height) > 512 ? 4 : 2
    guard self != .local, extent.height >= CGFloat(count),
      !extent.isInfinite, !extent.isEmpty else { return reuse(guide) }

    // Crop the *result* of sampling, never its source. This preserves the
    // Lanczos support on both sides of every join. Disjoint, pixel-aligned
    // bands also preserve the guide's opacity weights and fractional extent.
    func boundary(_ position: Int) -> CGFloat {
      if position == 0 { return extent.minY }
      if position == count { return extent.maxY }
      return (extent.minY + extent.height * CGFloat(position) / CGFloat(count)).rounded()
    }
    func band(_ index: Int) -> CIImage {
      let y = boundary(index)
      let rect = CGRect(x: extent.minX, y: y, width: extent.width, height: boundary(index + 1) - y)
      return guide.cropped(to: rect).insertingIntermediate(cache: true)
    }
    var result = band(0)
    for index in 1..<count {
      result = result.composited(over: band(index))
    }
    return result.cropped(to: extent).insertingIntermediate(cache: true)
  }
}
