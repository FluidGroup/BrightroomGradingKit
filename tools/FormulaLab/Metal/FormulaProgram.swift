import CoreImage
import Foundation

/// A comparison process has one precompiled library.
/// The lock protects both the cached URL and the matching immutable kernel.
final class FormulaProgram: @unchecked Sendable {
  static let color = FormulaProgram("formulaColor")
  static let points = FormulaProgram("formulaPoints")
  static let exposure = FormulaProgram("formulaExposure")
  static let balance = FormulaProgram("formulaBalance")
  static let contrast = FormulaProgram("formulaContrast")
  static let parametric = FormulaProgram("formulaParametric")
  static let vignette = FormulaProgram("formulaVignette")
  private let function: String
  private let lock = NSLock()
  private var cached: (URL, CIColorKernel)?

  private init(_ function: String) {
    self.function = function
  }

  private func load(_ url: URL) throws -> CIColorKernel {
    try lock.withLock {
      if let (source, kernel) = cached, source == url { return kernel }
      let kernel = try CIColorKernel(
        functionName: function, fromMetalLibraryData: Data(contentsOf: url))
      cached = (url, kernel)
      return kernel
    }
  }

  func evaluate(_ image: CIImage, uniforms: [SIMD4<Double>], library: URL) throws -> CIImage {
    guard !uniforms.isEmpty else { return image }
    let kernel = try load(library)
    let params = uniforms.map { CIVector(x: $0.x, y: $0.y, z: $0.z, w: $0.w) }
    guard let p3 = CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3),
      let input = image.matchedFromWorkingSpace(to: p3),
      let output = kernel.apply(extent: input.extent, arguments: [input] + (params as [Any])),
      let converted = output.matchedToWorkingSpace(from: p3)
    else { throw CocoaError(.coderInvalidValue) }
    return converted.cropped(to: image.extent)
  }
}
