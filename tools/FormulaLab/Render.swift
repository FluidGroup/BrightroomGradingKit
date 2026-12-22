// Run with the same modules and linear float context as grading-compare.
import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation

struct Job: Decodable {
  let id: String
  let input: String
  let reference: String
  let role: String
  let family: String
  let width: Int
  let height: Int
  let inactive: [String]
  let parameters: [String: Field]

  enum Field: Decodable {
    case number(Double)
    case curve([String])
    case name(String)
    init(from decoder: any Decoder) throws {
      let item = try decoder.singleValueContainer()
      if let value = try? item.decode(Double.self) {
        self = .number(value)
      } else if let values = try? item.decode([String].self) {
        self = .curve(values)
      } else {
        self = .name(try item.decode(String.self))
      }
    }
  }

  // White balance in the SDR corpus uses incremental XMP units, with no
  // matching GradingKit implementation. The vignette is an amount-only proxy.
  func effects() -> [AnyImageEffect] {
    var applied = Set<String>()
    func n(_ key: String, _ fallback: Double = 0) -> Double {
      guard case .number(let x) = parameters[key] else { return fallback }
      applied.insert(key)
      return x
    }
    var effects = [AnyImageEffect]()
    func add<E: ImageEffect & Equatable>(_ value: E) {
      effects.append(.init(value))
    }
    func primary(_ name: String) -> ColorCalibrationFeature.Primary {
      .init(hue: n(name + "Hue"), saturation: n(name + "Saturation"))
    }
    if ["Stack", "CombinedColor", "Calibration", "PrimariesCurve", "ShadowTint"].contains(family) {
      add(
        ColorCalibrationFeature(
          red: primary("Red"), green: primary("Green"),
          blue: primary("Blue"), shadowTint: n("ShadowTint")))
    }
    if parameters["Exposure2012"] != nil { add(ExposureFeature(ev: n("Exposure2012"))) }
    if parameters["Contrast2012"] != nil {
      add(ContrastFeature(lightroomAmount: n("Contrast2012")))
    }
    let h = n("Highlights2012")
    let s = n("Shadows2012")
    if h != 0 && s != 0 {
      add(HighlightsShadowsFeature(highlights: h, shadows: s))
    } else if h != 0 {
      add(HighlightsFeature(lightroomAmount: h))
    } else if s != 0 {
      add(ShadowsFeature(lightroomAmount: s))
    }
    if parameters["Whites2012"] != nil { add(WhitesFeature(amount: n("Whites2012"))) }
    if parameters["Blacks2012"] != nil { add(BlacksFeature(amount: n("Blacks2012"))) }
    if parameters["Vibrance"] != nil { add(VibranceFeature(amount: n("Vibrance"))) }
    if parameters["Saturation"] != nil { add(SaturationFeature(value: n("Saturation") / 100)) }
    if family == "ParametricCurve" || family == "PrimariesCurve" {
      let splits = ParametricCurveFeature.Splits(
        shadow: n("ParametricShadowSplit", 25),
        midtone: n("ParametricMidtoneSplit", 50), highlight: n("ParametricHighlightSplit", 75))!
      add(
        ParametricCurveFeature(
          shadows: n("ParametricShadows"), darks: n("ParametricDarks"),
          lights: n("ParametricLights"), highlights: n("ParametricHighlights"), splits: splits))
    }
    if family == "PointCurve" {
      func curve(_ key: String) -> ToneCurve {
        applied.insert(key)
        guard case .curve(let points) = parameters[key] else {
          return ToneCurve(validating: [.init(input: 0, output: 0), .init(input: 1, output: 1)])!
        }
        return ToneCurve(
          validating: points.map { pair in
            let xy = pair.split(separator: ",").map {
              Double($0.trimmingCharacters(in: .whitespaces))! / 255
            }
            return .init(input: xy[0], output: xy[1])
          })!
      }
      applied.insert("ToneCurveName2012")
      add(
        PointCurveFeature(
          curves: .init(
            master: curve("ToneCurvePV2012"),
            red: curve("ToneCurvePV2012Red"), green: curve("ToneCurvePV2012Green"),
            blue: curve("ToneCurvePV2012Blue")), refineSaturation: n("CurveRefineSaturation", 100)))
    }
    if family == "ColorMixer" || family == "CombinedColor" || family == "Stack" {
      var bands = ColorMixerFeature.Bands.neutral
      for (band, key) in zip(
        ColorMixerFeature.Band.allCases,
        ["Red", "Orange", "Yellow", "Green", "Aqua", "Blue", "Purple", "Magenta"])
      {
        bands[band] = .init(
          hue: n("HueAdjustment" + key),
          saturation: n("SaturationAdjustment" + key), luminance: n("LuminanceAdjustment" + key))
      }
      add(ColorMixerFeature(bands: bands))
    }
    if family == "ColorGrading" || family == "CombinedColor" || family == "Stack" {
      func wheel(_ hue: String, _ sat: String, _ lum: String) -> ColorGradingFeature.Correction {
        .init(hue: n(hue), saturation: n(sat), luminance: n(lum))
      }
      add(
        ColorGradingFeature(
          shadows: wheel(
            "SplitToningShadowHue", "SplitToningShadowSaturation", "ColorGradeShadowLum"),
          midtones: wheel("ColorGradeMidtoneHue", "ColorGradeMidtoneSat", "ColorGradeMidtoneLum"),
          highlights: wheel(
            "SplitToningHighlightHue", "SplitToningHighlightSaturation", "ColorGradeHighlightLum"),
          global: wheel("ColorGradeGlobalHue", "ColorGradeGlobalSat", "ColorGradeGlobalLum"),
          blending: n("ColorGradeBlending", 50), balance: n("SplitToningBalance")))
    }
    if family == "Texture" { add(TextureFeature(amount: n("Texture"))) }
    if family == "Clarity" { add(ClarityFeature(amount: n("Clarity2012"))) }
    if family == "Dehaze" { add(DehazeFeature(amount: n("Dehaze"))) }
    if family == "Grain" {
      add(
        GrainFeature.CameraRaw(
          amount: n("GrainAmount"), size: n("GrainSize", 42),
          roughness: n("GrainFrequency", 70), seed: 1234))
    }
    if family == "Vignette" {
      add(VignetteFeature(value: -n("PostCropVignetteAmount") / 50))
    } else {
      precondition(Set(parameters.keys).isSubset(of: applied), "Unsupported fields in \(id)")
    }
    return effects
  }
}

#if !FORMULA_METAL
  @main
  struct Render {
    static func main() throws {
      let root = URL(fileURLWithPath: CommandLine.arguments[1])
      let dir = URL(fileURLWithPath: CommandLine.arguments[2])
      let jobs = try JSONDecoder().decode(
        [Job].self, from: Data(contentsOf: dir.appending(path: "manifest.json")))
      var setup = AdjustmentRendering.Setup()
      GradingImplementation(bitmapLight: .joint).install(into: &setup)
      let renderer = FeatureRenderer(adjustmentRendering: setup.makeRendering())
      let space = CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3)!
      let context = CIContext(options: [
        .workingColorSpace: space, .workingFormat: CIFormat.RGBAf,
        .cacheIntermediates: false,
      ])
      var done = Set<String>()
      for (i, job) in jobs.enumerated() where job.inactive.isEmpty {
        try autoreleasepool {
          func load(_ path: String) -> CIImage {
            CIImage(
              contentsOf: root.appending(path: path), options: [.applyOrientationProperty: false])!
          }
          func write(_ name: String, _ image: @autoclosure () throws -> CIImage) throws {
            guard done.insert(name).inserted else { return }
            let output = dir.appending(path: name + ".f32")
            let frame = try image()
            precondition(frame.extent.size == CGSize(width: job.width, height: job.height))
            var pixels = [SIMD4<Float>](repeating: .zero, count: job.width * job.height)
            context.render(
              frame, toBitmap: &pixels, rowBytes: job.width * 16,
              bounds: frame.extent, format: .RGBAf, colorSpace: space)
            guard
              pixels.allSatisfy({ $0.x.isFinite && $0.y.isFinite && $0.z.isFinite && $0.w > 0.99 })
            else { fatalError("Invalid pixels in \(name)") }
            try pixels.withUnsafeBytes {
              try Data($0).write(to: output, options: .withoutOverwriting)
            }
          }
          let source = load(job.input)
          try write(
            URL(fileURLWithPath: job.input).deletingPathExtension().lastPathComponent, source)
          try write(
            URL(fileURLWithPath: job.reference).deletingPathExtension().lastPathComponent,
            load(job.reference))
          if job.role != "control" && !["WhiteBalance", "WBPrimaries"].contains(job.family) {
            try write(job.id + "-current", renderer.makeImage(from: source, feature: job.effects()))
          }
          if i % 50 == 0 {
            print(i, job.id)
            fflush(stdout)
          }
        }
      }
      print("Rendered \(done.count) buffers")
    }
  }
#endif
