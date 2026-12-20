import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Serializes decoding and GPU work away from the screen; retains no imported files.
actor PreviewRenderer {

  private let renderer: FeatureRenderer = {
    var setup = AdjustmentRendering.Setup()
    let grading = GradingImplementation(bitmapLight: .joint)
    setup.replace(HighlightsFeature.self, with: grading.highlights)
    setup.replace(ShadowsFeature.self, with: grading.shadows)
    setup.replace(HighlightsShadowsFeature.self, with: grading.highlightsShadows)
    setup.replace(ContrastFeature.self, with: grading.contrast)
    setup.replace(ParametricCurveFeature.self, with: grading.parametricCurve)
    setup.replace(ColorCalibrationFeature.self, with: grading.colorCalibration)
    setup.replace(VibranceFeature.self, with: grading.vibrance)
    return FeatureRenderer(adjustmentRendering: setup.makeRendering())
  }()

  private let context = CIContext(options: [
    .workingColorSpace: CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3)!,
    .workingFormat: CIFormat.RGBAh,
  ])

  func preset(at url: URL) throws -> XMPPreset {
    guard ["xmp", "xml"].contains(url.pathExtension.lowercased()) else {
      throw XMPPreset.ImportError.invalid("Choose a Lightroom .xmp file.")
    }

    let scoped = url.startAccessingSecurityScopedResource()
    defer {
      if scoped {
        url.stopAccessingSecurityScopedResource()
      }
    }
    let file = try FileHandle(forReadingFrom: url)
    defer { try? file.close() }
    let data = try file.read(upToCount: 4 * 1_024 * 1_024 + 1) ?? Data()
    return try XMPPreset(data: data, fallbackName: url.deletingPathExtension().lastPathComponent)
  }

  func image(at url: URL) throws -> CGImage {
    let scoped = url.startAccessingSecurityScopedResource()
    defer {
      if scoped {
        url.stopAccessingSecurityScopedResource()
      }
    }
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil) else {
      throw XMPPreset.ImportError.invalid("This image could not be opened. Choose a JPEG, HEIC, PNG or TIFF.")
    }
    return try thumbnail(source)
  }

  func image(data: Data) throws -> CGImage {
    guard let source = CGImageSourceCreateWithData(data as CFData, nil) else {
      throw XMPPreset.ImportError.invalid("This photo could not be decoded.")
    }
    return try thumbnail(source)
  }

  func render(source: CGImage, preset: XMPPreset) throws -> CGImage {
    try Task.checkCancellation()
    let recipe = PresetRecipe(preset: preset)
    let image = try renderer.makeImage(
      from: CIImage(cgImage: source),
      feature: FilterFeature(name: preset.name, id: "imported-xmp", effects: recipe.effects)
    )
    let output = try bitmap(image)
    try Task.checkCancellation()
    return output
  }

  func settings(for preset: XMPPreset) -> [PresetRecipe.Setting] {
    PresetRecipe(preset: preset).settings
  }

  func exampleImage() throws -> CGImage {
    let extent = CGRect(x: 0, y: 0, width: 1_024, height: 1_024)
    var image = CIImage(color: .init(red: 0.12, green: 0.13, blue: 0.15)).cropped(to: extent)
    let colors: [CIColor] = [
      .init(red: 0.82, green: 0.26, blue: 0.19),
      .init(red: 0.92, green: 0.57, blue: 0.22),
      .init(red: 0.90, green: 0.81, blue: 0.32),
      .init(red: 0.27, green: 0.58, blue: 0.43),
      .init(red: 0.29, green: 0.61, blue: 0.71),
      .init(red: 0.27, green: 0.36, blue: 0.67),
      .init(red: 0.59, green: 0.35, blue: 0.62),
      .init(red: 0.77, green: 0.44, blue: 0.55),
    ]
    for (index, color) in colors.enumerated() {
      let column = index % 4
      let row = index / 4
      let rect = CGRect(x: 48 + column * 236, y: 340 + row * 320, width: 220, height: 300)
      let patch = CIFilter(name: "CILinearGradient", parameters: [
        "inputPoint0": CIVector(x: rect.midX, y: rect.minY),
        "inputPoint1": CIVector(x: rect.midX, y: rect.maxY),
        "inputColor0": CIColor(red: color.red * 0.12, green: color.green * 0.12, blue: color.blue * 0.12),
        "inputColor1": color,
      ])!.outputImage!.cropped(to: rect)
      image = patch.composited(over: image)
    }
    let ramp = CIFilter(name: "CILinearGradient", parameters: [
      "inputPoint0": CIVector(x: 48, y: 0),
      "inputPoint1": CIVector(x: 976, y: 0),
      "inputColor0": CIColor.black,
      "inputColor1": CIColor.white,
    ])!.outputImage!.cropped(to: CGRect(x: 48, y: 48, width: 928, height: 252))
    return try bitmap(ramp.composited(over: image))
  }

  private func thumbnail(_ source: CGImageSource) throws -> CGImage {
    // RAW development is intentionally outside this RGB preset playground.
    if let identifier = CGImageSourceGetType(source),
      let type = UTType(identifier as String), type.conforms(to: .rawImage)
    {
      throw XMPPreset.ImportError.invalid("RAW development is not supported. Export an RGB image first.")
    }
    guard let image = CGImageSourceCreateThumbnailAtIndex(source, 0, [
      kCGImageSourceCreateThumbnailFromImageAlways: true,
      kCGImageSourceCreateThumbnailWithTransform: true,
      kCGImageSourceThumbnailMaxPixelSize: 2_048,
      kCGImageSourceShouldCacheImmediately: true,
    ] as CFDictionary) else {
      throw XMPPreset.ImportError.invalid("This image could not be decoded.")
    }
    try Task.checkCancellation()
    return try bitmap(CIImage(cgImage: image))
  }

  private func bitmap(_ image: CIImage) throws -> CGImage {
    guard let output = context.createCGImage(
      image,
      from: image.extent,
      format: .RGBA8,
      colorSpace: CGColorSpace(name: CGColorSpace.sRGB)!
    ) else {
      throw XMPPreset.ImportError.invalid("The preview could not be rendered.")
    }
    return output
  }

}
