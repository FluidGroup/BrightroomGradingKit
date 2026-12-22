import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation

@main
enum FormulaMetal {
  static let families: Set<String> = [
    "Calibration", "ShadowTint", "Saturation", "Vibrance", "SaturationVibrance",
    "ColorMixer", "Exposure", "WhiteBalance", "WBPrimaries", "Contrast", "ParametricCurve",
    "Vignette",
    "ColorGrading", "CombinedColor", "Blacks", "Whites", "WhitesBlacks",
  ]
  static let space = CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3)!

  static func main() throws {
    let args = CommandLine.arguments
    guard args.count >= 2 else { throw CocoaError(.coderInvalidValue) }
    switch args[1] {
    case "render" where args.count == 6:
      let root = URL(fileURLWithPath: args[2])
      let folder = URL(fileURLWithPath: args[3])
      let library = URL(fileURLWithPath: args[4])
      let rows = try JSONDecoder().decode(
        [Job].self, from: Data(contentsOf: folder.appending(path: "manifest.json")))
      let guide = folder.appending(path: "headroom-" + args[5] + ".json")
      let headroom = try JSONDecoder().decode([String: Double].self, from: Data(contentsOf: guide))
      let passes = folder.appending(path: "prepared-" + args[5] + ".json")
      let prepared = try JSONDecoder().decode(
        [String: PreparedFeature.Pass].self, from: Data(contentsOf: passes))
      let context = CIContext(options: [
        .workingColorSpace: space, .workingFormat: CIFormat.RGBAf,
        .cacheIntermediates: false,
      ])
      let renderer = FeatureRenderer()
      var count = 0
      for job in rows
      where families.contains(job.family) && job.inactive.isEmpty && job.role == args[5] {
        try autoreleasepool {
          let source = CIImage(
            contentsOf: root.appending(path: job.input),
            options: [.applyOrientationProperty: false])!
          let feature: AnyImageEffect
          if let pass = prepared[job.id] {
            feature = AnyImageEffect(PreparedFeature(pass: pass, library: library))
          } else {
            feature = try self.feature(
              job.numbers(), whiteStops: headroom[job.id], library: library)
          }
          let recipe = try renderer.makeImage(from: source, feature: feature)
          precondition(recipe.extent.size == CGSize(width: job.width, height: job.height))
          var buffer = [SIMD4<Float>](repeating: .zero, count: job.width * job.height)
          context.render(
            recipe, toBitmap: &buffer, rowBytes: job.width * 16, bounds: recipe.extent,
            format: .RGBAf, colorSpace: space)
          precondition(
            buffer.allSatisfy { $0.x.isFinite && $0.y.isFinite && $0.z.isFinite && $0.w > 0.99 })
          try buffer.withUnsafeBytes {
            try Data($0).write(
              to: folder.appending(path: job.id + "-analytic.f32"), options: .withoutOverwriting)
          }
          count += 1
        }
      }
      print("Metal cases", count)
    case "vectors" where args.count == 4:
      try vectors(directory: URL(fileURLWithPath: args[2]), library: URL(fileURLWithPath: args[3]))
    case "benchmark" where args.count == 8:
      // Run one configuration per fresh process to isolate peak footprint.
      let variant = args[2]
      let scale = Double(args[4])!
      let sourceURL = URL(fileURLWithPath: args[3])
      let library = URL(fileURLWithPath: args[5])
      let loops = Int(args[6])!
      precondition(
        ["raw", "cached"].contains(args[7]) && ["current", "metal", "neutral"].contains(variant))
      let raw = args[7] == "raw"
      try benchmark(
        variant: variant, sourceURL: sourceURL, scale: scale,
        library: library, loops: loops, raw: raw)
    default:
      throw CocoaError(.coderInvalidValue)
    }
  }

  static func feature(_ values: [String: Double], whiteStops: Double?, library: URL) throws
    -> AnyImageEffect
  {
    if values["Whites2012"] != nil || values["Blacks2012"] != nil {
      return try AnyImageEffect(
        FormulaPointsFeature(values: values, whiteStops: whiteStops, library: library))
    }
    return try AnyImageEffect(FormulaColorFeature(values: values, library: library))
  }

  static func benchmark(
    variant: String, sourceURL: URL, scale: Double, library: URL,
    loops: Int, raw: Bool
  ) throws {
    let job = Job(
      id: "example", input: "", reference: "", role: "synthetic", family: "CombinedColor",
      width: 0, height: 0, inactive: [],
      parameters: [
        "RedHue": .number(24), "BlueSaturation": .number(-40),
        "HueAdjustmentBlue": .number(-35), "LuminanceAdjustmentOrange": .number(25),
        "SaturationAdjustmentAqua": .number(-18),
        "Vibrance": .number(27), "Saturation": .number(-18),
        "ColorGradeMidtoneHue": .number(210), "ColorGradeMidtoneSat": .number(17),
        "SplitToningShadowHue": .number(35), "SplitToningShadowSaturation": .number(12),
        "ColorGradeBlending": .number(65), "SplitToningBalance": .number(-35),
      ])
    precondition(["current", "metal", "neutral"].contains(variant))
    let source: CIImage
    guard let decoded = CIRAWFilter(imageURL: sourceURL)?.outputImage else {
      throw CocoaError(.fileReadCorruptFile)
    }
    let sized = decoded.transformed(by: .init(scaleX: scale, y: scale))
    if raw {
      source = sized
    } else {
      let context = CIContext(options: [
        .workingColorSpace: space, .workingFormat: CIFormat.RGBAh,
        .cacheIntermediates: false,
      ])
      let prepared = context.createCGImage(
        sized, from: sized.extent, format: .RGBAh,
        colorSpace: space, deferred: false)!
      source = CIImage(cgImage: prepared)
    }
    var setup = AdjustmentRendering.Setup()
    GradingImplementation(bitmapLight: .joint).install(into: &setup)
    let renderer = ExportRenderer(adjustmentRendering: setup.makeRendering())
    for i in 0..<loops {
      try autoreleasepool {
        let start = DispatchTime.now().uptimeNanoseconds
        let effects: [AnyImageEffect]
        switch variant {
        case "current": effects = job.effects()
        case "metal": effects = [try feature(job.numbers(), whiteStops: nil, library: library)]
        default: effects = []
        }
        let output = try renderer.render(from: source, feature: effects).cgImage
        let elapsed = Double(DispatchTime.now().uptimeNanoseconds - start) / 1e6
        print(variant, raw ? "raw" : "cached", output.width, output.height, i, elapsed)
      }
    }
  }
}

extension Job {
  func numbers() throws -> [String: Double] {
    try parameters.mapValues { item -> Double in
      guard case .number(let value) = item else { throw FormulaColorFeature.Fault.unsupported(id) }
      return value
    }
  }
}
