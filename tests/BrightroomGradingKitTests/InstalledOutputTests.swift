import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation
import Testing

private let outputDirectory = ProcessInfo.processInfo.environment["GRADINGKIT_OUTPUT_DIRECTORY"].map {
  URL(fileURLWithPath: $0, isDirectory: true)
}

/// Public API only: writes what each installed calculation renders over the
/// rendering source into the directory `GRADINGKIT_OUTPUT_DIRECTORY` names, as
/// raw RGBA floats, one file per calculation. The Tuist host
/// (`tools/TuistHost`) builds this file too, and `scripts/test-tuist-host.py`
/// compares the two builds' files. Skipped without the variable.
@Suite(.enabled(if: outputDirectory != nil, "GRADINGKIT_OUTPUT_DIRECTORY is not set"))
struct InstalledOutputTests {

  @Test(arguments: GradingSetupIntegrationTests.Adjustment.all)
  func writeInstalledOutput(adjustment: GradingSetupIntegrationTests.Adjustment) throws {
    let directory = try #require(outputDirectory)
    let image = try RenderingFixtures.renderer.makeImage(
      from: RenderingFixtures.makeSource(), feature: adjustment.feature)
    let pixels = RenderingFixtures.pixels(of: image)
    #expect(pixels.allSatisfy { $0.isFinite })

    let name = adjustment.testDescription.replacingOccurrences(of: "/", with: "-")
    try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
    try pixels.withUnsafeBytes { Data($0) }.write(to: directory.appending(path: "\(name).f32"))
  }
}
