import Foundation
import Samples
import Testing

struct CaptureTests {

  @Test func captureFrozenBaseline() throws {
    let output = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("CalibratedFeatureBaseline-iOS.json")
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.sortedKeys]
    try encoder.encode(captureSamples()).write(to: output, options: .atomic)
    print("BASELINE_OUTPUT=" + output.path)
  }

}
