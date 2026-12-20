import BrightroomParametric
import CoreImage
import Foundation

nonisolated enum ColorCalibrationRecipe {

  private static let name = "gradingColorCalibration"
  private static let kernel = Result {
    try CIKernel(functionName: name, fromMetalLibraryData: ColorAdjustmentMetalLibrary.data())
  }

  static func apply(to image: CIImage, calibration: ColorCalibrationFeature) throws -> CIImage {
    // On the measured developed-RGB charts even extreme Shadow Tint produced
    // less than two linear 16-bit levels of change. Keep the authored value
    // and approximate its response by zero, including alongside primaries.
    let red = calibration.red
    let green = calibration.green
    let blue = calibration.blue
    guard red != .init() || green != .init() || blue != .init() else { return image }

    let hue = CIVector(x: red.hue * 0.0033, y: green.hue * 0.0033, z: blue.hue * 0.0033)
    let saturation = CIVector(x: red.saturation * 0.004, y: green.saturation * 0.004, z: blue.saturation * 0.004)
    let table = PrimaryToneSamples.table
    return try ColorAdjustmentKernelSpace.apply(to: image, kernelName: name) { input in
      guard let output = try kernel.get().apply(
        extent: input.extent,
        roiCallback: { index, rect in index == 0 ? rect : table.extent },
        arguments: [input, table, hue, saturation]
      ) else {
        throw GradingImplementation.RenderingError.imageCreationFailed(name)
      }
      return output.cropped(to: image.extent)
    }
  }

}

extension PrimaryToneSamples {

  /// Expand the fitted knots once into a linearly sampled, colorless strip.
  /// Store displacements so half-float contexts retain small corrections.
  static let table: CIImage = {
    let inverse = PrimaryToneSamples.inverse
    let domain = inverse.indices.map { (1 - cos(.pi * Double($0) / Double(inverse.count - 1))) / 2 }
    let width = 4096
    func samples(from xs: [Double], to ys: [Double]) -> [Float] {
      var hi = 1
      return (0..<width).map { index in
        let x = Double(index) / Double(width - 1)
        while hi < xs.count - 1 && xs[hi] < x { hi += 1 }
        let t = (x - xs[hi - 1]) / (xs[hi] - xs[hi - 1])
        return Float(ys[hi - 1] + t * (ys[hi] - ys[hi - 1]) - x)
      }
    }
    let toScene = samples(from: domain, to: inverse)
    let fromScene = samples(from: inverse, to: domain)
    let values = zip(toScene, fromScene).map { SIMD2($0, $1) }
    return CIImage(bitmapData: values.withUnsafeBytes { Data($0) },
      bytesPerRow: width * MemoryLayout<SIMD2<Float>>.stride,
      size: CGSize(width: width, height: 1), format: .RGf, colorSpace: nil).samplingLinear()
  }()
}
