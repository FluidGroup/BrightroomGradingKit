import AVFoundation
import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation
import Testing

#if canImport(UIKit)
import BrightroomEngine
import BrightroomUI
#endif

@Suite(.serialized)
struct GradingRenderingTests {

  private let selection = makeGradingRendering()

  private func source(alpha: CGFloat = 1) -> CIImage {
    CIImage(color: CIColor(red: 0.25, green: 0.5, blue: 1.4, alpha: alpha,
      colorSpace: CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3)!)!)
      .cropped(to: CGRect(x: 0, y: 0, width: 32, height: 24))
  }

  private func pixel(_ image: CIImage) -> [Float] {
    let space = CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3)!
    let context = CIContext(options: [.workingColorSpace: space, .workingFormat: CIFormat.RGBAf])
    var output = [Float](repeating: 0, count: 4)
    context.render(image, toBitmap: &output, rowBytes: 16,
      bounds: CGRect(x: image.extent.midX, y: image.extent.midY, width: 1, height: 1),
      format: .RGBAf, colorSpace: space)
    return output
  }

  @Test func exposureChangesPixelsWithoutChangingFeature() throws {
    let feature = ExposureFeature(ev: 1)
    let original = feature
    let standard = try FeatureRenderer().makeImage(from: source(), feature: feature)
    let external = try FeatureRenderer(adjustmentRendering: selection).makeImage(from: source(), feature: feature)
    let a = pixel(standard)
    let b = pixel(external)
    #expect(feature == original)
    #expect(external.extent == standard.extent)
    #expect(abs(a[0] - b[0]) > 0.01)
    #expect(b.allSatisfy { $0.isFinite })
    #expect(b[2] > 1)
  }

  @Test func compoundResponseIsNotItsDecomposedBody() throws {
    let feature = HighlightsShadowsFeature(highlights: -75, shadows: 25)
    let renderer = FeatureRenderer(adjustmentRendering: selection)
    let input = try RenderingFixtures.makeSource()
    let joint = try renderer.makeImage(from: input, feature: feature)
    let decomposed = try renderer.makeImage(from: input, feature: feature.body)
    #expect(RenderingFixtures.maximumDifference(joint, decomposed) > 0.001)
  }

  @Test func neutralAndUnsupportedRecipesRemainExact() throws {
    let renderer = FeatureRenderer(adjustmentRendering: selection)
    let input = source()
    let neutralExposure = try renderer.makeImage(from: input, feature: ExposureFeature(ev: 0))
    let neutralJoint = try renderer.makeImage(from: input, feature: HighlightsShadowsFeature(highlights: 0, shadows: 0))
    #expect(pixel(input) == pixel(neutralExposure))
    #expect(pixel(input) == pixel(neutralJoint))
    let contrast = ContrastFeature(value: 1.2)
    let standard = try FeatureRenderer().makeImage(from: input, feature: contrast)
    let delegated = try renderer.makeImage(from: input, feature: contrast)
    #expect(pixel(standard) == pixel(delegated))
  }

  @Test func alphaAndExtentSurviveBothKernels() throws {
    for feature in [AnyImageEffect(ExposureFeature(ev: 0.5)),
                    AnyImageEffect(HighlightsShadowsFeature(highlights: -50, shadows: 50))] {
      let opaque = pixel(try FeatureRenderer(adjustmentRendering: selection).makeImage(from: source(), feature: feature))
      for alpha in [CGFloat(0), 0.4, 1] {
        let input = source(alpha: alpha)
        let result = try FeatureRenderer(adjustmentRendering: selection).makeImage(from: input, feature: feature)
        #expect(result.extent == input.extent)
        #expect(abs(pixel(result)[3] - Float(alpha)) < 0.0001)
        #expect(pixel(result).allSatisfy { $0.isFinite })
        let actual = pixel(result)
        for channel in 0..<3 {
          #expect(abs(actual[channel] - opaque[channel] * Float(alpha)) < 0.002)
        }
      }
    }
  }

  @Test func exportAndVideoUseTheSelectedImplementation() throws {
    let feature = ExposureFeature(ev: 1)
    let input = source()
    let graph = try FeatureRenderer(adjustmentRendering: selection).makeImage(from: input, feature: feature)
    let exported = try ExportRenderer(adjustmentRendering: selection).render(
      from: input, feature: feature,
      options: .init(outputFormat: .RGBAh, outputColorSpace: CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3)))
    let materialized = CIImage(cgImage: try exported.cgImage)
    #expect(zip(pixel(graph), pixel(materialized)).allSatisfy { abs($0 - $1) < 0.003 })
    let frame = try VideoRenderer(adjustmentRendering: selection).makeImage(
      from: input, feature: feature, presentationTime: CMTime(value: 17, timescale: 24))
    #expect(pixel(frame) == pixel(graph))
  }

  @Test func independentConcurrentSelectionsDoNotMix() async throws {
    let values = try await withThrowingTaskGroup(of: (Int, Float).self) { group in
      for index in 0..<12 {
        group.addTask {
          let rendering: AdjustmentRendering = index.isMultiple(of: 2) ? .standard
            : makeGradingRendering(exposureShoulder: 0.5)
          let output = try FeatureRenderer(adjustmentRendering: rendering).makeImage(
            from: source(), feature: ExposureFeature(ev: 1))
          return (index, pixel(output)[0])
        }
      }
      var values: [(Int, Float)] = []
      for try await value in group { values.append(value) }
      return values
    }
    let standard = values.filter { $0.0.isMultiple(of: 2) }.map(\.1)
    let external = values.filter { !$0.0.isMultiple(of: 2) }.map(\.1)
    #expect(Set(standard).count == 1)
    #expect(Set(external).count == 1)
    #expect(abs(standard[0] - external[0]) > 0.01)
  }

  private struct AroundCrop: Feature {

    let exposureFirst: Bool
    let crop = CropFeature(rect: CGRect(x: 4, y: 3, width: 16, height: 12), quarterTurn: .counterclockwise90)

    var body: some Feature {
      if exposureFirst { ExposureFeature(ev: 1) }
      crop
      if !exposureFirst { ExposureFeature(ev: 1) }
    }
  }

  @Test func cropBeforeAndAfterExternalExposureKeepsPixelsAndExtent() throws {
    let input = source(alpha: 0.4).transformed(by: .init(translationX: 10, y: -5))
    let renderer = FeatureRenderer(adjustmentRendering: selection)
    let before = try renderer.makeImage(from: input, feature: AroundCrop(exposureFirst: true))
    let after = try renderer.makeImage(from: input, feature: AroundCrop(exposureFirst: false))
    #expect(before.extent == CGRect(x: 0, y: 0, width: 12, height: 16))
    #expect(after.extent == before.extent)
    #expect(zip(pixel(before), pixel(after)).allSatisfy { abs($0 - $1) < 0.0001 })
    let uncropped = try renderer.makeImage(from: source(alpha: 0.4), feature: ExposureFeature(ev: 1))
    #expect(zip(pixel(before), pixel(uncropped)).allSatisfy { abs($0 - $1) < 0.0001 })
  }

  @Test(.enabled(if: ProcessInfo.processInfo.environment["GRADING_EXPECT_MISSING_RESOURCE"] == "1"))
  func missingRequiredLibraryThrowsInsteadOfDelegating() throws {
    #expect(throws: GradingImplementation.RenderingError.self) {
      try FeatureRenderer(adjustmentRendering: selection).makeImage(from: source(), feature: ExposureFeature(ev: 1))
    }
  }

  @Test(.enabled(if: ProcessInfo.processInfo.environment["GRADING_EXPECT_MISSING_MODEL"] != nil))
  func missingRequiredModelThrowsInsteadOfDelegating() throws {
    let name = try #require(ProcessInfo.processInfo.environment["GRADING_EXPECT_MISSING_MODEL"])
    let feature: AnyImageEffect
    switch name {
    case "ColorMixerCalibration.lzfse":
      feature = AnyImageEffect(ColorMixerFeature(bands: .init(red: .init(hue: 30))))
    case "TonalPointCalibration.lzfse":
      feature = AnyImageEffect(WhitesFeature(amount: -22))
    case "StrongWhitesCalibration.lzfse":
      feature = AnyImageEffect(WhitesFeature(amount: 75))
    case "VibranceCalibration.lzfse":
      feature = AnyImageEffect(VibranceFeature(amount: 30))
    case "SaturationCalibration.lzfse":
      feature = AnyImageEffect(SaturationFeature(value: 0.3))
    case "ColorGradingCalibration.bin":
      feature = AnyImageEffect(ColorGradingFeature(shadows: .init(hue: 45, saturation: 30)))
    case "HighlightShadowCalibration.json", "HighlightStrength.bin":
      feature = AnyImageEffect(HighlightsFeature(value: 0.7))
    default:
      Issue.record("Unknown model: \(name)")
      return
    }
    #expect(throws: (any Error).self) {
      try FeatureRenderer(adjustmentRendering: selection).makeImage(from: source(), feature: feature)
    }
  }

  #if canImport(UIKit)
  @Test func documentRenderingLeavesEditsAndHistoryAlone() async throws {
    let input = try RenderingFixtures.normalizedSource()
    let cgImage = try #require(RenderingFixtures.context.createCGImage(
      input, from: input.extent, format: .RGBAf, colorSpace: RenderingFixtures.workingColorSpace))
    var document = ImageEditorDocument(
      source: SourceImage(cgImage: cgImage),
      feature: ImageEditorFeature(crop: CropFeature(rect: input.extent))
    )
    let initial = document.feature
    document.feature.effects = .init(
      exposure: ExposureFeature(ev: 1),
      saturation: SaturationFeature(value: 0.4),
      colorGrading: ColorGradingFeature(shadows: .init(hue: 220, saturation: 30))
    )
    document.commit()
    let before = document
    let options = ExportRenderer.Options(
      outputFormat: .RGBAf, outputColorSpace: RenderingFixtures.workingColorSpace)
    let standard = try await document.render(options: options)
    let graded = try await document.render(options: options, adjustmentRendering: selection)
    let expected = try ExportRenderer(adjustmentRendering: selection).render(
      from: CIImage(cgImage: cgImage), feature: document.feature, options: options)
    #expect(document == before)
    RenderingFixtures.expectPixelsMatch(
      CIImage(cgImage: try expected.cgImage), CIImage(cgImage: try graded.cgImage))
    RenderingFixtures.expectVisiblyDifferent(
      CIImage(cgImage: try standard.cgImage), CIImage(cgImage: try graded.cgImage))

    document.undo()
    #expect(document.feature == initial)
    #expect(document.canRedo)
    let neutralStandard = try await document.render(options: options)
    let neutralGrading = try await document.render(options: options, adjustmentRendering: selection)
    RenderingFixtures.expectPixelsMatch(
      CIImage(cgImage: try neutralStandard.cgImage), CIImage(cgImage: try neutralGrading.cgImage))
    document.redo()
    #expect(document == before)
    let restored = try await document.render(options: options, adjustmentRendering: selection)
    RenderingFixtures.expectPixelsMatch(
      CIImage(cgImage: try graded.cgImage), CIImage(cgImage: try restored.cgImage))
  }
  #endif
}

func makeGradingRendering(exposureShoulder: Double = 0.75) -> AdjustmentRendering {
  var setup = AdjustmentRendering.Setup()
  GradingImplementation(exposureShoulder: exposureShoulder).install(into: &setup)
  return setup.makeRendering()
}
