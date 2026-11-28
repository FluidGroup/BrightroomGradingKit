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
