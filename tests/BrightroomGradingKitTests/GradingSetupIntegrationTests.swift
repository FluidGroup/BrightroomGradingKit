import AVFoundation
import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Testing

/// Public API only: verify installation and routing, not Lightroom accuracy.
@Suite(.serialized)
struct GradingSetupIntegrationTests {

  struct Adjustment: Sendable, CustomTestStringConvertible {

    let testDescription: String
    let feature: AnyImageEffect
    let register: @Sendable (inout AdjustmentRendering.Setup, GradingImplementation) -> Void

    static let all: [Self] = [
      .init(testDescription: "Exposure", feature: AnyImageEffect(ExposureFeature(ev: 1))) {
        $0.replace(ExposureFeature.self, with: $1.exposure)
      },
      .init(testDescription: "Contrast", feature: AnyImageEffect(ContrastFeature(lightroomAmount: 60))) {
        $0.replace(ContrastFeature.self, with: $1.contrast)
      },
      .init(testDescription: "Vibrance", feature: AnyImageEffect(VibranceFeature(amount: 65))) {
        $0.replace(VibranceFeature.self, with: $1.vibrance)
      },
      .init(testDescription: "Parametric curve", feature: AnyImageEffect(
        ParametricCurveFeature(shadows: 15, darks: -37, lights: 40, highlights: -20))) {
        $0.replace(ParametricCurveFeature.self, with: $1.parametricCurve)
      },
      .init(testDescription: "Color calibration", feature: AnyImageEffect(
        ColorCalibrationFeature(red: .init(hue: -32), green: .init(saturation: 15), blue: .init(hue: 23)))) {
        $0.replace(ColorCalibrationFeature.self, with: $1.colorCalibration)
      },
      .init(testDescription: "Saturation", feature: AnyImageEffect(SaturationFeature(value: 0.4))) {
        $0.replace(SaturationFeature.self, with: $1.saturation)
      },
      .init(testDescription: "Highlights", feature: AnyImageEffect(HighlightsFeature(value: 0.6))) {
        $0.replace(HighlightsFeature.self, with: $1.highlights)
      },
      .init(testDescription: "Shadows", feature: AnyImageEffect(ShadowsFeature(value: 0.5))) {
        $0.replace(ShadowsFeature.self, with: $1.shadows)
      },
      .init(testDescription: "Highlights/Shadows", feature: AnyImageEffect(
        HighlightsShadowsFeature(highlights: -60, shadows: 50))) {
        $0.replace(HighlightsShadowsFeature.self, with: $1.highlightsShadows)
      },
      .init(testDescription: "Whites", feature: AnyImageEffect(WhitesFeature(amount: 75))) {
        $0.replace(WhitesFeature.self, with: $1.whites)
      },
      .init(testDescription: "Blacks", feature: AnyImageEffect(BlacksFeature(amount: -50))) {
        $0.replace(BlacksFeature.self, with: $1.blacks)
      },
      .init(testDescription: "Color Mixer", feature: AnyImageEffect(
        ColorMixerFeature(bands: .init(red: .init(hue: 35), blue: .init(saturation: -40))))) {
        $0.replace(ColorMixerFeature.self, with: $1.colorMixer)
      },
      .init(testDescription: "Color Grading", feature: AnyImageEffect(
        ColorGradingFeature(shadows: .init(hue: 220, saturation: 30), global: .init(hue: 40, saturation: 20)))) {
        $0.replace(ColorGradingFeature.self, with: $1.colorGrading)
      },
      .init(testDescription: "Clarity", feature: AnyImageEffect(ClarityFeature(amount: 60))) {
        $0.replace(ClarityFeature.self, with: $1.clarity)
      },
      .init(testDescription: "Texture", feature: AnyImageEffect(TextureFeature(amount: 60))) {
        $0.replace(TextureFeature.self, with: $1.texture)
      },
      .init(testDescription: "Dehaze", feature: AnyImageEffect(DehazeFeature(amount: 40))) {
        $0.replace(DehazeFeature.self, with: $1.dehaze)
      },
      .init(testDescription: "CameraRaw Grain", feature: AnyImageEffect(
        GrainFeature.CameraRaw(amount: 40, size: 60, roughness: 70, seed: 123))) {
        $0.replace(GrainFeature.CameraRaw.self, with: $1.cameraRawGrain)
      },
    ]
  }

  @Test(arguments: Adjustment.all)
  func installedFeaturesReachGraphExportAndVideo(adjustment: Adjustment) throws {
    let input = try RenderingFixtures.makeSource()
    var individualSetup = AdjustmentRendering.Setup()
    adjustment.register(&individualSetup, GradingImplementation())
    let individual = individualSetup.makeRendering()
    var setup = AdjustmentRendering.Setup()
    GradingImplementation().install(into: &setup)
    let installed = setup.makeRendering()
    let feature = adjustment.feature

    let expected = try FeatureRenderer(adjustmentRendering: individual).makeImage(from: input, feature: feature)
    let standard = try FeatureRenderer().makeImage(from: input, feature: feature)
    #expect(RenderingFixtures.pixels(of: expected).allSatisfy { $0.isFinite })
    #expect(RenderingFixtures.maximumDifference(expected, standard) > 0.001)

    let graph = try FeatureRenderer(adjustmentRendering: installed).makeImage(from: input, feature: feature)
    RenderingFixtures.expectPixelsMatch(expected, graph)

    let options = ExportRenderer.Options(
      outputFormat: .RGBAf,
      outputColorSpace: RenderingFixtures.workingColorSpace
    )
    let expectedExport = try ExportRenderer(adjustmentRendering: individual).render(
      from: input, feature: feature, options: options)
    let exported = try ExportRenderer(adjustmentRendering: installed).render(
      from: input, feature: feature, options: options)
    RenderingFixtures.expectPixelsMatch(
      CIImage(cgImage: try expectedExport.cgImage), CIImage(cgImage: try exported.cgImage))
    // Export always uses half-float working buffers, regardless of its output format.
    let exportContext = CIContext(options: [
      .workingFormat: CIFormat.RGBAh,
      .workingColorSpace: RenderingFixtures.workingColorSpace,
    ])
    let materializedGraph = try #require(exportContext.createCGImage(
      expected, from: expected.extent, format: .RGBAf, colorSpace: RenderingFixtures.workingColorSpace))
    RenderingFixtures.expectPixelsMatch(
      CIImage(cgImage: materializedGraph), CIImage(cgImage: try exported.cgImage), tolerance: 0.003)

    let frame = try VideoRenderer(adjustmentRendering: installed).makeImage(
      from: input, feature: feature, presentationTime: CMTime(value: 17, timescale: 24))
    RenderingFixtures.expectPixelsMatch(expected, frame)
  }

  @Test func selectiveInstallationLeavesOtherFeaturesStandard() throws {
    let input = try RenderingFixtures.makeSource()
    var setup = AdjustmentRendering.Setup()
    setup.replace(ExposureFeature.self, with: GradingImplementation().exposure)
    let renderer = FeatureRenderer(adjustmentRendering: setup.makeRendering())
    let exposure = ExposureFeature(ev: 1)
    let expectedExposure = try FeatureRenderer(adjustmentRendering: makeGradingRendering())
      .makeImage(from: input, feature: exposure)
    RenderingFixtures.expectPixelsMatch(expectedExposure, try renderer.makeImage(from: input, feature: exposure))

    for adjustment in Adjustment.all.dropFirst() {
      let standard = try FeatureRenderer().makeImage(from: input, feature: adjustment.feature)
      let actual = try renderer.makeImage(from: input, feature: adjustment.feature)
      RenderingFixtures.expectPixelsMatch(standard, actual)
    }

    let grain = GrainFeature(amount: 35, seed: 123)
    let standardGrain = try FeatureRenderer().makeImage(from: input, feature: grain)
    let installedGrain = try FeatureRenderer(adjustmentRendering: makeGradingRendering())
      .makeImage(from: input, feature: grain)
    RenderingFixtures.expectPixelsMatch(standardGrain, installedGrain)
  }

  @Test func reinstallingChangesIdentityWithoutMutatingExistingRenderers() throws {
    let input = try RenderingFixtures.makeSource()
    let feature = ExposureFeature(ev: 1)
    var setup = AdjustmentRendering.Setup()
    GradingImplementation(exposureShoulder: 0.25).install(into: &setup)
    let original = setup.makeRendering()
    let renderer = FeatureRenderer(adjustmentRendering: original)
    let before = try renderer.makeImage(from: input, feature: feature)
    GradingImplementation(exposureShoulder: 0.75).install(into: &setup)
    let replaced = setup.makeRendering()
    #expect(original == makeGradingRendering(exposureShoulder: 0.25))
    #expect(original != replaced)
    #expect(replaced == makeGradingRendering(exposureShoulder: 0.75))
    RenderingFixtures.expectPixelsMatch(before, try renderer.makeImage(from: input, feature: feature))
    let after = try FeatureRenderer(adjustmentRendering: replaced).makeImage(from: input, feature: feature)
    RenderingFixtures.expectVisiblyDifferent(before, after)
  }
}
