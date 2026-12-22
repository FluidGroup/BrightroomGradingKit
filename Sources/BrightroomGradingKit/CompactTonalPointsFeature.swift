// Copyright (c) 2026 Hiroshi Kimura (Muukii)

import BrightroomParametric
import CoreImage
import Foundation

/// Approximate Whites followed by Blacks in one pass without the measured cubes.
/// For exact replay, use separate features with GradingImplementation(tonalPoints: .calibrated).
public struct CompactTonalPointsFeature: ImageEffect, Equatable {
  public let whites: Double
  public let blacks: Double

  public init?(whites: Double, blacks: Double) {
    guard (-100...0).contains(whites), (0...100).contains(blacks) else { return nil }
    self.whites = whites
    self.blacks = blacks
  }

  public func apply(to image: CIImage, context: FeatureEvaluationContext) throws -> CIImage {
    guard whites != 0 || blacks != 0 else { return image }
    let kernel = try Self.kernel.get()
    // Evaluate the fitted slider polynomials once, outside the pixel loop.
    let x = -whites / 50 - 1
    let y = blacks / 100
    let lift = Self.lift.reversed().reduce(0) { $0 * y + $1 }
    let roll = (0..<6).map { i in Self.roll.reversed().reduce(0.0) { $0 * x + $1[i] } }
    let params = CIVector(x: whites / 100, y: y, z: lift, w: min(1, max(-whites, blacks)))
    let head = CIVector(x: roll[0], y: roll[1], z: roll[2], w: roll[3])
    let tail = CIVector(x: roll[4], y: roll[5], z: 0, w: 0)
    return try ColorAdjustmentKernelSpace.apply(to: image, kernelName: Self.name) { input in
      guard let output = kernel.apply(extent: input.extent, arguments: [input, params, head, tail]) else {
        throw FeatureEvaluationError.imageCreationFailed(Self.name)
      }
      return output.cropped(to: input.extent)
    }
  }

  private static let name = "brightroomCompactPoints"
  private static let kernel: Result<CIColorKernel, FeatureEvaluationError> = {
    do {
      return .success(try CIColorKernel(functionName: name,
        fromMetalLibraryData: ColorAdjustmentMetalLibrary.data()))
    } catch {
      return .failure(.kernelUnavailable(name: name, reason: String(describing: error)))
    }
  }()

  private static let lift = [1.6225799266333356, -0.5616162222643736, 0.06376718010410964]
  private static let roll = [[0.4707123604259325, 0.8294407209978826, 0.384090441033077, 0.05931234804200548, 0.005241733840355535, -0.056574434531465156],
    [-0.16118003983702792, 0.10105475708501142, 0.11793397060460693, -0.15643663300035235, 0.010334024989602153, 0.03193373351167554],
    [-0.014559886602076202, -0.03583800317482267, 0.1338803644566505, -0.06124389233764547, -0.029073314157226113, 0.11520267715710207],
    [0.0060611920561931334, -0.0345017361116202, 0.005653760291196691, -0.01328462797768288, -0.038538699791081044, 0.09234004905524518],
    [0.005858882499732907, -0.006724170472304388, -0.01989527109787911, 0.058699106119711, -0.07245488501754463, -0.1413833919804922],
    [0.0012029895637623589, -0.0068906046282183, 0.02791874315858992, 0.14344187444309864, -0.07453313029579356, -0.27376802255046784]]
}
