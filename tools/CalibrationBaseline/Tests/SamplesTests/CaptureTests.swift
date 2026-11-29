import Foundation
import Samples
import Testing

struct CaptureTests {

  @Test func captureFrozenBaseline() throws {
    let output = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("CalibratedFeatureBaseline-iOS.json")
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.sortedKeys]
    let data = try encoder.encode(captureSamples())
    try data.write(to: output, options: .atomic)
    print("BASELINE_OUTPUT=" + output.path)
    print("BASELINE_BYTES=\(data.count)")
    for offset in stride(from: 0, to: data.count, by: 3072) {
      let end = min(offset + 3072, data.count)
      print("BASELINE_CHUNK=\(offset):\(data.subdata(in: offset..<end).base64EncodedString())")
    }
  }

}
