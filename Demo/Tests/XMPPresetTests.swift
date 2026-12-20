import BrightroomParametric
import CoreImage
import ImageIO
import Testing
@testable import GradingDemo

struct XMPPresetTests {

  @Test func attributesUseNamespaceURIsRatherThanPrefixes() throws {
    let preset = try parse("""
      <rdf:Description xmlns:other="http://ns.adobe.com/camera-raw-settings/1.0/"
        xmlns:crs="https://example.com/not-camera-raw" other:Exposure2012="1.25" crs:Saturation="99"/>
      """)
    #expect(preset.settings == ["Exposure2012": ["1.25"]])
    let recipe = PresetRecipe(preset: preset)
    #expect(recipe.effects.count == 1)
    #expect(recipe.settings.first?.status == .approximate)
  }

  @Test func elementValuesCurvesAndLocalizedNames() throws {
    let preset = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/">
        <c:Exposure2012> 2E-1 </c:Exposure2012>
        <c:Name><rdf:Alt>
          <rdf:li xml:lang="ja">名前</rdf:li>
          <rdf:li xml:lang="x-default">Warm &amp; soft</rdf:li>
        </rdf:Alt></c:Name>
        <c:ToneCurvePV2012><rdf:Seq>
          <rdf:li>0, 0</rdf:li><rdf:li>128, 140</rdf:li><rdf:li>255, 255</rdf:li>
        </rdf:Seq></c:ToneCurvePV2012>
      </rdf:Description>
      """)
    #expect(preset.name == "Warm & soft")
    #expect(preset.settings["Exposure2012"] == ["2E-1"])
    #expect(PresetRecipe(preset: preset).effects.count == 2)
  }

  @Test func nestedMasksNeverBecomeGlobalAdjustments() throws {
    let preset = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/" c:Exposure2012="0.5">
        <c:MaskGroupBasedCorrections><rdf:Seq><rdf:li>
          <rdf:Description c:Exposure2012="4"/>
        </rdf:li></rdf:Seq></c:MaskGroupBasedCorrections>
      </rdf:Description>
      """)
    #expect(preset.settings["Exposure2012"] == ["0.5"])
    let recipe = PresetRecipe(preset: preset)
    #expect(recipe.effects.count == 1)
    #expect(recipe.settings.first { $0.id == "MaskGroupBasedCorrections" }?.status == .notApplied)
  }

  @Test func invalidAndUnsupportedValuesAreNotSilentlyApplied() throws {
    let preset = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/"
        c:Exposure2012="NaN" c:Contrast2012="101" c:Saturation="oops"
        c:Temperature="5600" c:GrainAmount="30" c:Blacks2012="-20" c:ProcessVersion="15.4">
        <c:ToneCurvePV2012><rdf:Seq><rdf:li>0, 0</rdf:li><rdf:li>0, 255</rdf:li></rdf:Seq></c:ToneCurvePV2012>
      </rdf:Description>
      """)
    let recipe = PresetRecipe(preset: preset)
    #expect(recipe.effects.isEmpty)
    #expect(recipe.settings.filter { $0.status == .notApplied }.count == 7)
    #expect(recipe.settings.first { $0.id == "ProcessVersion" }?.status == .metadata)
  }

  @Test func contrastUsesTheAuthoredOffsetBetweenExposureAndHighlights() throws {
    let preset = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/"
        c:Highlights2012="-25" c:Contrast2012="-8" c:Exposure2012="0.5"/>
      """)
    let recipe = PresetRecipe(preset: preset)
    try #require(recipe.effects.count == 3)
    #expect(recipe.effects[0].base is ExposureFeature)
    #expect((recipe.effects[1].base as? ContrastFeature)?.value == -0.08)
    #expect(recipe.effects[2].base is HighlightsFeature)
    #expect(recipe.settings.allSatisfy { $0.status == .approximate })
    let neutral = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/" c:Contrast2012="0"/>
      """)
    #expect(PresetRecipe(preset: neutral).effects.isEmpty)
  }

  @Test func lightControlsUseOneStageAfterContrast() throws {
    for (h, s) in [(-11, 30), (42, -63), (-30, -42), (90, 100)] {
      let preset = try parse("""
        <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/"
          c:Highlights2012="\(h)" c:Shadows2012="\(s)" c:Contrast2012="-8" c:Vibrance="10"/>
        """)
      let effects = PresetRecipe(preset: preset).effects
      try #require(effects.count == 3)
      #expect(effects[0].base is ContrastFeature)
      let pair = try #require(effects[1].base as? HighlightsShadowsFeature)
      #expect(pair.highlights == Double(h))
      #expect(pair.shadows == Double(s))
      #expect(effects[2].base is VibranceFeature)
    }
  }

  @Test func invalidOrNeutralLightControlLeavesTheOtherAlone() throws {
    let preset = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/"
        c:Highlights2012="101" c:Shadows2012="-17"/>
      """)
    let recipe = PresetRecipe(preset: preset)
    #expect(recipe.effects.count == 1)
    #expect((recipe.effects.first?.base as? ShadowsFeature)?.value == -0.17)
    #expect(recipe.settings.filter { $0.status == .notApplied }.map(\.id) == ["Highlights2012"])
    let zero = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/"
        c:Highlights2012="0" c:Shadows2012="0"/>
      """)
    #expect(PresetRecipe(preset: zero).effects.isEmpty)
  }

  @Test func renderedLightMatchesLightroomOnTheChartRamp() async throws {
    // Reconstruct the grayscale field of light-6 at preview precision.
    let phase = 1.82
    var pixels = Data()
    for y in 0..<80 {
      let v = (Double(y) + 0.5) / 80
      for x in 0..<128 {
        let u = (Double(x) + 0.5) / 128
        let wave = sin(u * .pi * 2.74 + phase) * cos(v * 8 - phase)
        let detail = sin(97 * u + phase) * cos(83 * v + 0.4)
        let gray = v < 0.28 ? u : v < 0.5 ? floor(12 * u) / 11 : 0.5 + 0.41 * wave + 0.07 * detail
        let code = UInt8((gray * 255).rounded())
        pixels.append(contentsOf: [code, code, code, 255])
      }
    }
    let space = try #require(CGColorSpace(name: CGColorSpace.sRGB))
    let chart = CIImage(bitmapData: pixels, bytesPerRow: 512, size: .init(width: 128, height: 80),
      format: .RGBA8, colorSpace: space)
    let source = try #require(CIContext().createCGImage(chart, from: chart.extent, format: .RGBA8, colorSpace: space))
    let renderer = PreviewRenderer()
    for (h, s, expected) in [
      (-50, 0, [31, 61, 121, 170, 200]), (0, 50, [58, 87, 137, 196, 226]),
      (-50, 50, [53, 80, 130, 180, 209]),
    ] {
      let preset = try parse("""
        <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/"
          c:Highlights2012="\(h)" c:Shadows2012="\(s)"/>
        """)
      let output = try await renderer.render(source: source, preset: preset)
      let bytes = try #require(output.dataProvider?.data) as Data
      for (x, target) in zip([16, 32, 64, 96, 112], expected) {
        let code = Int(bytes[x * 4 + 1])
        #expect(abs(code - target) <= 8)
      }
    }
  }

  @Test func minimumContrastLiftsDarkGrayAndKeepsBothEndpoints() async throws {
    let preset = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/" c:Contrast2012="-100"/>
      """)
    let space = try #require(CGColorSpace(name: CGColorSpace.sRGB))
    let ramp = CIImage(bitmapData: Data([0, 0, 0, 255, 64, 64, 64, 255, 255, 255, 255, 255]),
      bytesPerRow: 12, size: CGSize(width: 3, height: 1), format: .RGBA8, colorSpace: space)
    let source = try #require(CIContext().createCGImage(ramp, from: ramp.extent, format: .RGBA8, colorSpace: space))
    let output = try await PreviewRenderer().render(source: source, preset: preset)
    let bytes = try #require(output.dataProvider?.data) as Data
    // Standard contrast at −100 would flatten the entire ramp to a single gray.
    #expect(bytes[0] <= 1)
    #expect(bytes[4] > 70 && bytes[4] < 100)
    #expect(bytes[8] >= 254)
  }

  @Test func primaryCalibrationAndParametricCurveRenderInOrder() async throws {
    let preset = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/"
        c:RedHue="12" c:RedSaturation="-8" c:GreenHue="27" c:GreenSaturation="9"
        c:BlueHue="-32" c:BlueSaturation="34" c:ShadowTint="45"
        c:ParametricShadows="-21" c:ParametricDarks="19" c:ParametricLights="33" c:ParametricHighlights="-24"
        c:ParametricShadowSplit="19" c:ParametricMidtoneSplit="48" c:ParametricHighlightSplit="81"/>
      """)
    let recipe = PresetRecipe(preset: preset)
    try #require(recipe.effects.count == 2)
    let calibration = try #require(recipe.effects.first?.base as? ColorCalibrationFeature)
    #expect(calibration == ColorCalibrationFeature(red: .init(hue: 12, saturation: -8),
      green: .init(hue: 27, saturation: 9), blue: .init(hue: -32, saturation: 34)))
    let curve = try #require(recipe.effects.last?.base as? ParametricCurveFeature)
    let splits = try #require(ParametricCurveFeature.Splits(shadow: 19, midtone: 48, highlight: 81))
    #expect(curve == ParametricCurveFeature(shadows: -21, darks: 19, lights: 33, highlights: -24, splits: splits))
    #expect(recipe.settings.filter { $0.status == .notApplied }.map(\.id) == ["ShadowTint"])

    let renderer = PreviewRenderer()
    let source = try await renderer.exampleImage()
    let output = try await renderer.render(source: source, preset: preset)
    let inputBytes = try #require(source.dataProvider?.data) as Data
    let outputBytes = try #require(output.dataProvider?.data) as Data
    #expect(inputBytes != outputBytes)
  }

  @Test func missingSplitsUseDefaultsAndInvalidCurvesStayUnapplied() throws {
    let valid = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/" c:ParametricDarks="15"/>
      """)
    let curve = PresetRecipe(preset: valid).effects.first?.base as? ParametricCurveFeature
    #expect(curve == ParametricCurveFeature(darks: 15))
    for bad in ["ParametricMidtoneSplit=\"20\"", "ParametricHighlightSplit=\"NaN\"", "ParametricLights=\"101\""] {
      let preset = try parse("""
        <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/"
          c:ParametricDarks="15" c:\(bad) c:RedHue="-120" c:Vibrance="23"/>
        """)
      let recipe = PresetRecipe(preset: preset)
      #expect(recipe.effects.count == 1)
      #expect(recipe.effects.first?.base as? VibranceFeature == VibranceFeature(amount: 23))
      #expect(recipe.settings.filter { $0.status == .approximate }.map(\.id) == ["Vibrance"])
    }
  }

  @Test func mixerChannelsMapIndependently() throws {
    let preset = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/"
        c:HueAdjustmentBlue="-25" c:SaturationAdjustmentOrange="40" c:LuminanceAdjustmentRed="12"/>
      """)
    let recipe = PresetRecipe(preset: preset)
    #expect(recipe.effects.count == 1)
    #expect(recipe.settings.allSatisfy { $0.status == .approximate })
  }

  @Test func cdataAndDefaultCameraRawNamespaceAreSupported() throws {
    let preset = try parse("""
      <rdf:Description xmlns="http://ns.adobe.com/camera-raw-settings/1.0/">
        <Name><![CDATA[Color & light]]></Name>
        <Exposure2012><![CDATA[0.5]]></Exposure2012>
      </rdf:Description>
      """)
    #expect(preset.name == "Color & light")
    #expect(PresetRecipe(preset: preset).effects.count == 1)
  }

  @Test func rejectsMalformedNonCameraRawAndConflictingXML() {
    for xml in [
      "<broken", "<root/>",
      """
      <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
        xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/">
        <rdf:Description c:Exposure2012="1"><c:Exposure2012>2</c:Exposure2012></rdf:Description>
      </rdf:RDF>
      """,
      """
      <!DOCTYPE x [<!ENTITY a "expanded">]><x>&a;</x>
      """,
    ] {
      #expect(throws: (any Error).self) {
        try XMPPreset(data: Data(xml.utf8), fallbackName: "File")
      }
    }
  }

  @Test func rejectsOversizedXML() {
    #expect(throws: (any Error).self) {
      try XMPPreset(data: Data(repeating: 32, count: 4 * 1_024 * 1_024 + 1), fallbackName: "File")
    }
  }

  @Test func presetFileImportChecksExtensionAndCameraRawContents() async throws {
    let directory = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
    try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false)
    defer { try? FileManager.default.removeItem(at: directory) }

    let data = Data("""
      <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
        xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/">
        <rdf:Description c:Exposure2012="0.5"/>
      </rdf:RDF>
      """.utf8)
    let renderer = PreviewRenderer()
    for filename in ["Preset.XMP", "Preset.xml"] {
      let url = directory.appending(path: filename)
      try data.write(to: url)
      let preset = try await renderer.preset(at: url)
      #expect(preset.settings["Exposure2012"] == ["0.5"])
    }

    let unrelatedFile = directory.appending(path: "Not a preset.txt")
    try data.write(to: unrelatedFile)
    let malformedPreset = directory.appending(path: "Malformed.xmp")
    try Data("<broken".utf8).write(to: malformedPreset)
    for url in [unrelatedFile, malformedPreset] {
      await #expect(throws: XMPPreset.ImportError.self) {
        try await renderer.preset(at: url)
      }
    }
  }

  @Test func neutralAndExposureRenderThroughBrightroom() async throws {
    let renderer = PreviewRenderer()
    let source = try await renderer.exampleImage()
    let neutral = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/" c:Exposure2012="0"/>
      """)
    let exposure = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/" c:Exposure2012="1"/>
      """)
    let unchanged = try await renderer.render(source: source, preset: neutral)
    let brighter = try await renderer.render(source: source, preset: exposure)
    #expect(unchanged.width == source.width && brighter.height == source.height)
    let input = try #require(source.dataProvider?.data) as Data
    let output = try #require(unchanged.dataProvider?.data) as Data
    let changed = try #require(brighter.dataProvider?.data) as Data
    #expect(input == output)
    #expect(changed != output)
  }

  @Test func curveAndMixerKernelsRender() async throws {
    let preset = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/" c:HueAdjustmentBlue="25">
        <c:ToneCurvePV2012><rdf:Seq>
          <rdf:li>0, 0</rdf:li><rdf:li>128, 150</rdf:li><rdf:li>255, 255</rdf:li>
        </rdf:Seq></c:ToneCurvePV2012>
      </rdf:Description>
      """)
    let renderer = PreviewRenderer()
    let source = try await renderer.exampleImage()
    let rendered = try await renderer.render(source: source, preset: preset)
    #expect(rendered.width == source.width)
    let output = try #require(rendered.dataProvider?.data) as Data
    let input = try #require(source.dataProvider?.data) as Data
    #expect(output != input)
  }

  @Test func orientedImageDecodingIsBounded() async throws {
    let renderer = PreviewRenderer()
    let chart = try await renderer.exampleImage()
    let source = try #require(chart.cropping(to: .init(x: 0, y: 0, width: 768, height: 512)))
    let data = NSMutableData()
    let destination = try #require(CGImageDestinationCreateWithData(data, "public.jpeg" as CFString, 1, nil))
    CGImageDestinationAddImage(destination, source, [kCGImagePropertyOrientation: 6] as CFDictionary)
    #expect(CGImageDestinationFinalize(destination))
    let decoded = try await renderer.image(data: data as Data)
    #expect(decoded.width == 512 && decoded.height == 768)
  }

  @Test func largeImagesAreDownsampledAndBadImagesFail() async throws {
    let renderer = PreviewRenderer()
    let image = try #require(CIContext().createCGImage(
      CIImage(color: .red).cropped(to: .init(x: 0, y: 0, width: 4_096, height: 1_024)),
      from: .init(x: 0, y: 0, width: 4_096, height: 1_024)
    ))
    let data = NSMutableData()
    let destination = try #require(CGImageDestinationCreateWithData(data, "public.jpeg" as CFString, 1, nil))
    CGImageDestinationAddImage(destination, image, nil)
    #expect(CGImageDestinationFinalize(destination))
    let decoded = try await renderer.image(data: data as Data)
    #expect(decoded.width == 2_048 && decoded.height == 512)
    await #expect(throws: (any Error).self) {
      try await renderer.image(data: Data("not an image".utf8))
    }
  }

  @Test func wideGamutPhotosUseTheSamePreviewSpaceBeforeAndAfter() async throws {
    let p3 = try #require(CGColorSpace(name: CGColorSpace.displayP3))
    let context = try #require(CGContext(
      data: nil,
      width: 64,
      height: 32,
      bitsPerComponent: 8,
      bytesPerRow: 64 * 4,
      space: p3,
      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
    ))
    context.setFillColor(try #require(CGColor(colorSpace: p3, components: [1, 0.1, 0, 1])))
    context.fill(.init(x: 0, y: 0, width: 64, height: 32))
    let photo = try #require(context.makeImage())
    let data = NSMutableData()
    let destination = try #require(CGImageDestinationCreateWithData(data, "public.png" as CFString, 1, nil))
    CGImageDestinationAddImage(destination, photo, nil)
    #expect(CGImageDestinationFinalize(destination))

    let renderer = PreviewRenderer()
    let source = try await renderer.image(data: data as Data)
    let neutral = try parse("""
      <rdf:Description xmlns:c="http://ns.adobe.com/camera-raw-settings/1.0/" c:Exposure2012="0"/>
      """)
    let rendered = try await renderer.render(source: source, preset: neutral)
    #expect(source.colorSpace?.name == CGColorSpace.sRGB)
    #expect(rendered.colorSpace?.name == source.colorSpace?.name)
    let originalBytes = try #require(source.dataProvider?.data) as Data
    let appliedBytes = try #require(rendered.dataProvider?.data) as Data
    #expect(originalBytes == appliedBytes)
  }

  private func parse(_ description: String) throws -> XMPPreset {
    let xml = """
      <x:xmpmeta xmlns:x="adobe:ns:meta/">
        <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
          \(description)
        </rdf:RDF>
      </x:xmpmeta>
      """
    return try XMPPreset(data: Data(xml.utf8), fallbackName: "Imported file")
  }

}
