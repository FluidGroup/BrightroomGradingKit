import BrightroomParametric
import CoreImage
import Foundation

// Compile the unchanged RAW extension and recipe from the ProRAW branch.
// This local shell supplies the receiver without importing a second recipe.
public struct GradingImplementation {}

enum ColorAdjustmentMetalLibrary {
  static func data() throws -> Data {
    try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1]))
  }
}

@main
enum RawReplay {
  static let space = CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3)!
  static let context = CIContext(options: [
    .workingColorSpace: space, .workingFormat: CIFormat.RGBAf, .cacheIntermediates: false,
  ])

  static func save(_ input: CIImage, to url: URL) throws {
    let b = input.extent
    let w = Int(b.width) / 4
    let h = Int(b.height) / 4
    let resized = input.transformed(
      by: .init(scaleX: CGFloat(w) / b.width, y: CGFloat(h) / b.height),
      highQualityDownsample: true)
    var values = [SIMD4<Float>](repeating: .zero, count: w * h)
    try values.withUnsafeMutableBytes { bytes in
      let destination = CIRenderDestination(
        bitmapData: bytes.baseAddress!, width: w, height: h,
        bytesPerRow: w * 16, format: .RGBAf)
      destination.colorSpace = space
      destination.isFlipped = true
      let task = try context.startTask(
        toRender: resized, from: resized.extent, to: destination, at: .zero)
      _ = try task.waitUntilCompleted()
      guard
        bytes.bindMemory(to: SIMD4<Float>.self).allSatisfy({
          $0.x.isFinite && $0.y.isFinite && $0.z.isFinite && $0.w > 0.98
        })
      else { throw CocoaError(.coderInvalidValue) }
      try Data(bytes).write(to: url, options: .withoutOverwriting)
    }
  }

  static func main() throws {
    let args = CommandLine.arguments
    guard args.count == 4 else { throw CocoaError(.fileReadInvalidFileName) }
    let recipe = GradingImplementation()
    let directory = URL(fileURLWithPath: args[3], isDirectory: true)
    try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
    for line in try String(contentsOfFile: args[2], encoding: .utf8).split(separator: "\n") {
      try autoreleasepool {
        let fields = line.split(separator: "\t").map(String.init)
        guard fields.count == 6,
          [fields[0], fields[5]].allSatisfy({
            $0.allSatisfy { $0.isLetter || $0.isNumber || $0 == "_" }
          }),
          let h = Double(fields[2]), let s = Double(fields[3]), let ev = Float(fields[4]),
          let raw = CIRAWFilter(imageURL: URL(fileURLWithPath: fields[1]))
        else { throw CocoaError(.fileReadCorruptFile) }
        raw.scaleFactor = 1
        raw.exposure = ev
        let image = try recipe.makeRAWImage(
          from: raw,
          highlightsShadows: .init(highlights: h, shadows: s))
        let key = fields[0] + "-" + fields[5]
        try save(image, to: directory.appending(path: key + ".bin"))
        print(key)
      }
    }
  }
}
