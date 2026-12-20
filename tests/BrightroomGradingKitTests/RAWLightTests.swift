// Copyright (c) 2026 Hiroshi Kimura (Muukii)

import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation
import Testing

/// Public API only. The reference values are measured 16-bit ProPhoto RGB
/// exports of SyntheticRAW's chart, converted to D50 L* using the embedded ICC.
@Suite(.serialized)
struct RAWLightTests {

  private let grading = GradingImplementation()

  private func decoder(profileName: String? = nil) throws -> CIRAWFilter {
    let filter = try #require(CIRAWFilter(
      imageData: SyntheticRAW.stepChart(profileName: profileName), identifierHint: "com.adobe.raw-image"))
    #expect(filter.nativeSize == CGSize(width: 768, height: 512))
    return filter
  }

  private func pixels(
    _ image: CIImage, region: CGRect? = nil,
    context: CIContext = RenderingFixtures.context
  ) throws -> [SIMD4<Float>] {
    let rect = region ?? image.extent
    let width = Int(rect.width), height = Int(rect.height)
    var values = [SIMD4<Float>](repeating: .zero, count: width * height)
    try values.withUnsafeMutableBytes { buffer in
      let destination = CIRenderDestination(
        bitmapData: try #require(buffer.baseAddress),
        width: width, height: height, bytesPerRow: width * 16, format: .RGBAf)
      destination.colorSpace = RenderingFixtures.workingColorSpace
      destination.isFlipped = true
      let task = try context.startTask(toRender: image, from: rect, to: destination, at: .zero)
      _ = try task.waitUntilCompleted()
    }
    #expect(values.allSatisfy { $0.x.isFinite && $0.y.isFinite && $0.z.isFinite && $0.w > 0.99 })
    return values
  }

  private func equal(_ a: [SIMD4<Float>], _ b: [SIMD4<Float>]) -> Bool {
    a == b
  }

  private func steps(_ image: CIImage) throws -> [Double] {
    let rgb = try pixels(image)
    return (0..<64).map { i in
      let p = rgb[32 * 768 + i * 12 + 6]
      let y = Double(p.x * 0.241182 + p.y * 0.692236 + p.z * 0.066581)
      return y > 0.00885645 ? 116 * cbrt(y) - 16 : 903.2963 * y
    }
  }

  @Test func linearAdjustmentRunsBeforeToneMappingAndLeavesDecoderUntouched() throws {
    let filter = try decoder()
    let normal = try steps(grading.makeRAWImage(from: filter))
    let linear = try steps(grading.makeRAWImage(from: filter) { input in
      input.applyingFilter("CIExposureAdjust", parameters: [kCIInputEVKey: 1])
    })
    #expect(filter.linearSpaceFilter == nil)
    #expect(filter.exposure == 0)
    #expect(linear[40] > normal[40] + 8)
    #expect(linear[56] < 100.1)
    filter.exposure = 1
    let once = try steps(grading.makeRAWImage(from: filter))
    #expect(abs(linear[40] - once[40]) < 1)
  }

  @Test func linearHookSeesTheScaledSensorBeforeOrientation() throws {
    let filter = try decoder()
    filter.scaleFactor = 0.5
    filter.orientation = .right
    let pair = HighlightsShadowsFeature(highlights: -37, shadows: 17)
    let reference = try grading.makeRAWImage(from: filter, highlightsShadows: pair)
    var observed: CGRect?
    let developed = try grading.makeRAWImage(from: filter, highlightsShadows: pair) { input in
      observed = input.extent
      return input
    }
    let extent = try #require(observed)
    #expect(extent.width > extent.height)
    #expect(developed.extent.width < developed.extent.height)
    #expect(developed.extent == reference.extent)
    #expect(try equal(pixels(developed), pixels(reference)))
  }

  @Test func linearFilterErrorsAreVisibleToTheCaller() throws {
    enum Failure: Error { case rejected }
    let filter = try decoder()
    #expect(throws: Failure.rejected) {
      _ = try grading.makeRAWImage(from: filter) { _ in throw Failure.rejected }
    }
    #expect(throws: FeatureEvaluationError.self) {
      _ = try grading.makeRAWImage(from: filter) { $0.cropped(to: .zero) }
    }
    filter.linearSpaceFilter = CIFilter(name: "CIExposureAdjust")
    #expect(throws: FeatureEvaluationError.self) {
      _ = try grading.makeRAWImage(from: filter) { $0 }
    }
  }

  // Identical Bayer samples isolate profile selection and relative EV.
  // Photographic accuracy is measured separately on actual ProRAW files.
  @Test func appleEmbeddedProfileSelectsItsOwnCurve() throws {
    let filter = try decoder(profileName: "Apple Embedded Color Profile")
    let baseline = filter.baselineExposure
    let local = filter.localToneMapAmount
    let regular = try steps(grading.makeRAWImage(from: decoder()))
    let other = try steps(grading.makeRAWImage(from: decoder(profileName: "Other Color Profile")))
    let neutral = try steps(grading.makeRAWImage(from: filter))
    let active = try steps(grading.makeRAWImage(
      from: filter, highlightsShadows: .init(highlights: -0.01, shadows: 0.01)))
    #expect(abs(regular[40] - other[40]) < 0.1)
    #expect(regular[40] - neutral[40] > 10)
    #expect(abs(active[40] - neutral[40]) < 0.5)
    #expect(filter.baselineExposure == baseline)
    #expect(filter.localToneMapAmount == local)
    filter.exposure = 2
    let raised = try steps(grading.makeRAWImage(from: filter))
    // Nine steps of the chart span two stops.
    #expect(abs(raised[36] - neutral[45]) < 1)
    #expect(raised[36] > neutral[36] + 20)
    #expect(filter.exposure == 2)
  }

  @Test func neutralToneCurveAppliesRelativeExposureOnce() throws {
    let filter = try decoder()
    let base = try steps(grading.makeRAWImage(from: filter))
    filter.exposure = 2
    let high = try steps(grading.makeRAWImage(from: filter))
    // Midtones and the shoulder. Allow 3 L* for decoder and curve differences.
    for (index, neutral, raised) in [
      (32, 12.266, 39.522), (40, 35.687, 74.982), (48, 70.837, 95.444), (56, 94.587, 99.663),
    ] {
      #expect(abs(base[index] - neutral) < 3)
      #expect(abs(high[index] - raised) < 3)
    }
    #expect(base[0] < 0.5)
    #expect(high[60] > 98)
  }

  @Test func brightAndDarkStepsRespondBeforeTheShoulder() throws {
    let filter = try decoder()
    filter.exposure = 2
    let high = try steps(grading.makeRAWImage(from: filter))
    let recovered = try steps(grading.makeRAWImage(
      from: filter, highlightsShadows: .init(highlights: -100, shadows: 0)))
    // Lightroom separates steps 44 and 56 by 8.7 L* with recovery.
    #expect(recovered[56] - recovered[44] > 3)
    #expect(recovered[56] < high[56] - 8)
    #expect(abs(recovered[48] - 76.190) < 8)
    filter.exposure = -2
    let under = try steps(grading.makeRAWImage(from: filter))
    let lifted = try steps(grading.makeRAWImage(
      from: filter, highlightsShadows: .init(highlights: 0, shadows: 100)))
    #expect(lifted[22] > under[22] + 3)
    #expect(abs(lifted[32] - 12.534) < 5)
  }

  @Test func decoderAndLazyResultAreIndependent() throws {
    let filter = try decoder()
    filter.orientation = .right
    filter.scaleFactor = 0.5
    filter.exposure = 1.25
    filter.neutralTemperature = 4900
    filter.neutralTint = -7
    filter.boostAmount = 0.7
    filter.shadowBias = 0.8
    let before = try #require(filter.outputImage)
    func configuration() -> [Float] {
      [filter.exposure, filter.baselineExposure, filter.neutralTemperature, filter.neutralTint,
        filter.scaleFactor, filter.boostAmount, filter.shadowBias, filter.extendedDynamicRangeAmount]
    }
    let settings = configuration()
    let mapping = filter.isGamutMappingEnabled
    let image = try grading.makeRAWImage(from: filter, highlightsShadows: .init(highlights: -25, shadows: 50))
    #expect(before.extent == image.extent)
    #expect(settings == configuration())
    #expect(filter.orientation == .right)
    #expect(filter.isGamutMappingEnabled == mapping)
    let expected = try pixels(image)
    filter.exposure = -2
    filter.neutralTemperature = 8500
    #expect(try equal(pixels(image), expected))
    #expect(try !equal(pixels(grading.makeRAWImage(from: filter)), expected))
  }

  @Test func signedControlsUseTheFeatureRanges() throws {
    let filter = try decoder()
    func render(_ h: Double, _ s: Double) throws -> [SIMD4<Float>] {
      try pixels(grading.makeRAWImage(from: filter, highlightsShadows: .init(highlights: h, shadows: s)))
    }
    let neutral = try render(0, 0)
    #expect(try equal(render(.nan, .infinity), neutral))
    #expect(try equal(render(120, -200), render(100, -100)))
    #expect(try equal(render(-110, .nan), render(-100, 0)))
    #expect(try !equal(render(100, -100), neutral))
  }

  @Test func successiveRAWImagesHaveIndependentGuides() throws {
    try SyntheticRAW.checkSuccessiveImages { decoder in
      try grading.makeRAWImage(from: decoder, highlightsShadows: .init(highlights: -67, shadows: 54))
    }
  }

  @Test func stripsAndFullFrameUseTheSameScene() throws {
    let image = try grading.makeRAWImage(
      from: decoder(), highlightsShadows: .init(highlights: -71, shadows: 35))
    let context = CIContext(options: [
      .workingFormat: CIFormat.RGBAh, .workingColorSpace: RenderingFixtures.workingColorSpace,
      .cacheIntermediates: false,
    ])
    let frame = try pixels(image, context: context)
    let strip = CGRect(x: 73, y: 137, width: 531, height: 37)
    let region = try pixels(image, region: strip, context: context)
    let offset = Int(image.extent.height - strip.maxY)
    var error: Float = 0
    for i in region.indices {
      let full = frame[(offset + i / 531) * 768 + 73 + i % 531]
      error = max(error, abs(full.x - region[i].x), abs(full.y - region[i].y), abs(full.z - region[i].z))
    }
    #expect(error < 0.003)
  }

  @Test func fullResolutionFileMatchesTheDevelopedImage() throws {
    let filter = try decoder()
    filter.orientation = .right
    filter.exposure = 1
    let image = try grading.makeRAWImage(
      from: filter, highlightsShadows: .init(highlights: -64, shadows: 42))
    let url = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".png")
    defer { try? FileManager.default.removeItem(at: url) }
    let space = try #require(CGColorSpace(name: CGColorSpace.displayP3))
    let renderer = ExportRenderer(adjustmentRendering: makeGradingRendering())
    let result = try renderer.render(from: image, feature: EmptyFeature(), options: .init(
      outputFormat: .RGBA16, outputColorSpace: space, output: .file(url: url, fileType: .png)))
    #expect(result.fileURL == url)
    let file = try #require(CIImage(contentsOf: url))
    #expect(file.extent == CGRect(x: 0, y: 0, width: 512, height: 768))
    // Compare encoded pixels with the same rounding, clipping and color space.
    // An asymmetric chart detects flipped strips, blank output and seam errors.
    let context = CIContext(options: [
      .workingFormat: CIFormat.RGBAh, .workingColorSpace: RenderingFixtures.workingColorSpace,
      .cacheIntermediates: false,
    ])
    func encoded(_ source: CIImage) throws -> [UInt16] {
      var buffer = [UInt16](repeating: 0, count: 512 * 768 * 4)
      try buffer.withUnsafeMutableBytes { bytes in
        let destination = CIRenderDestination(
          bitmapData: try #require(bytes.baseAddress), width: 512, height: 768,
          bytesPerRow: 512 * 8, format: .RGBA16)
        destination.colorSpace = space
        let task = try context.startTask(toRender: source, from: source.extent, to: destination, at: .zero)
        _ = try task.waitUntilCompleted()
      }
      return buffer
    }
    let expected = try encoded(image)
    let stored = try encoded(file)
    let maximum = zip(expected, stored).reduce(0) { max($0, abs(Int($1.0) - Int($1.1))) }
    #expect(maximum < 256) // Less than one 8-bit code after the color round trip.
  }
}
