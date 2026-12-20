import BrightroomGradingKit
import BrightroomParametric
import CoreImage
import Foundation

struct Study: Decodable {

  struct Parameters: Decodable {

    let numeric: [String: Double]?

    init(from decoder: any Decoder) throws {
      numeric = try? decoder.singleValueContainer().decode([String: Double].self)
    }
  }

  struct Case: Decodable {
    let id: String
    let input: String
    let inputSHA256: String
    let settingsSHA256: String
    let parameters: Parameters
    let role: String
    let parentID: String?
  }
  let cases: [Case]
}

struct References: Decodable {

  struct Reference: Decodable {

    struct Inspection: Decodable {
      let metadataSHA256: String
      let iccSHA256: String
      let bits: Int
      let width: Int
      let height: Int
    }

    let id: String
    let reference: String
    let referenceSHA256: String
    let inspection: Inspection
  }
  let references: [Reference]
}

struct Measurement: Encodable {

  let id: String
  let role: String
  let inputSHA256: String
  let referenceSHA256: String
  let parentID: String
  let neutralReferenceSHA256: String
  let requestedSettingsSHA256: String
  let outputSettingsSHA256: String
  let outputICC_SHA256: String
  let outputBits: Int
  let width: Int
  let height: Int
  let parameters: [String: Double]
  let processVersion: String
  let captureVersion: String
  let implementation: String
  let implementationVersion: String
  let configuration: String
  let absoluteMAE: Double
  let responseMAE: Double
  let absoluteP99: Float
  let responseP99: Float
}

enum ComparisonError: Error {

  case usage
  case missingImage(String)
  case missingNeutral(String)
  case mismatchedExtent(String)
  case outputExists
  case unconfirmedCase(String)
  case noMatchingCases
  case invalidParameters
}

struct Audit: Decodable {

  let status: String
  let inactiveRequestedControls: [String]
  let processVersion: String
  let captureVersion: String
}

var arguments = CommandLine.arguments
let requestedStudy = arguments.dropLast().last == "--study" ? arguments.last : nil
if requestedStudy != nil { arguments.removeLast(2) }
let curvePrimary = arguments.count > 4 ? CurvePrimaryStudy(rawValue: arguments[4]) : nil
let light = arguments.count > 4 && arguments[4] == "light"
let legacyLight = light && arguments.last == "--legacy-light"
if legacyLight { arguments.removeLast() }
let contrast = arguments.count > 4 && arguments[4] == "contrast"
guard [6, 8].contains(arguments.count),
      ["calibration", "validation"].contains(arguments[3]),
      ["exposure", "joint", "blacks", "negative-whites", "vibrance"].contains(arguments[4])
        || light || contrast || curvePrimary != nil,
      requestedStudy == nil
        || (light && ["gk3-sdr", "gk6-light"].contains(requestedStudy ?? ""))
        || (contrast && (requestedStudy == "gk3-sdr" || requestedStudy == "gk5-contrast-meter"))
        || (requestedStudy == "gk3-sdr" && arguments[3] == "validation"
          && curvePrimary != nil && curvePrimary != .combined),
      let shoulder = Double(arguments[5]) else {
  print("Usage: grading-compare <corpus-root> <new-output.json> <calibration|validation> <exposure|contrast|light|joint|blacks|negative-whites|vibrance|parametric-curve|color-calibration|shadow-tint|primaries-and-curve> <shoulder> [--samples|--calibration-samples <new-directory>] [--legacy-light] [--study gk6-light|gk3-sdr|gk5-contrast-meter]")
  throw ComparisonError.usage
}
let root = URL(fileURLWithPath: arguments[1])
let outputURL = URL(fileURLWithPath: arguments[2])
guard !FileManager.default.fileExists(atPath: outputURL.path) else { throw ComparisonError.outputExists }
var samplesURL: URL?
if arguments.count == 8 {
  let calibrationSamples = arguments[6] == "--calibration-samples"
    && arguments[3] == "calibration" && arguments[4] == "exposure"
  guard arguments[6] == "--samples" || calibrationSamples else {
    throw ComparisonError.usage
  }
  let directory = URL(fileURLWithPath: arguments[7])
  guard !FileManager.default.fileExists(atPath: directory.path) else { throw ComparisonError.outputExists }
  try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false)
  samplesURL = directory
}
let decoder = JSONDecoder()
let defaultStudy = contrast ? "gk5-contrast" : (curvePrimary == nil ? "gk3-sdr" : "gk4-curves-primaries")
let directory = root.appending(path: "studies").appending(path: requestedStudy ?? (light ? "gk6-light" : defaultStudy))
let study = try decoder.decode(Study.self, from: Data(contentsOf: directory.appending(path: "cases.json")))
let references = try decoder.decode(References.self, from: Data(contentsOf: directory.appending(path: "references.json")))
let audits = try decoder.decode([String: Audit].self, from: Data(contentsOf: directory.appending(path: "case-audit.json")))
let casesByID = Dictionary(uniqueKeysWithValues: study.cases.map { ($0.id, $0) })
let referenceByID = Dictionary(uniqueKeysWithValues: references.references.map { ($0.id, $0) })
let space = CGColorSpace(name: CGColorSpace.extendedLinearDisplayP3)!
let context = CIContext(options: [.workingColorSpace: space, .workingFormat: CIFormat.RGBAf, .cacheIntermediates: false])

func image(_ path: String) throws -> CIImage {
  guard let image = CIImage(contentsOf: root.appending(path: path), options: [.applyOrientationProperty: false]) else {
    throw ComparisonError.missingImage(path)
  }
  return image
}

func pixels(_ image: CIImage) -> [Float] {
  let width = Int(image.extent.width)
  var values = [Float](repeating: 0, count: width * Int(image.extent.height) * 4)
  context.render(image, toBitmap: &values, rowBytes: width * 16, bounds: image.extent, format: .RGBAf, colorSpace: space)
  return values
}

func metrics(_ differences: [Float]) -> (mae: Double, p99: Float) {
  let sorted = differences.sorted()
  return (differences.reduce(0) { $0 + Double($1) } / Double(differences.count), sorted[Int(Double(sorted.count - 1) * 0.99)])
}

var setup = AdjustmentRendering.Setup()
let grading = GradingImplementation(exposureShoulder: shoulder, bitmapLight: light && !legacyLight ? .joint : .legacy)
grading.install(into: &setup)
let gradingName = curvePrimary != nil || light || contrast || arguments[4] == "vibrance"
  ? "grading-\(arguments[4])" : "grading-shoulder-\(shoulder)"
let selections: [(String, AdjustmentRendering)] = [
  ("standard", .standard),
  (gradingName, setup.makeRendering()),
]
var results: [Measurement] = []
let controls: [String: Set<String>] = [
  "exposure": ["Exposure2012"], "joint": ["Highlights2012", "Shadows2012"],
  "vibrance": ["Vibrance"],
  "contrast": ["Contrast2012"],
  "blacks": ["Blacks2012"], "negative-whites": ["Whites2012"],
]
let allowed = controls[arguments[4]]
for item in study.cases where item.role == arguments[3] {
  guard let parameters = item.parameters.numeric else { continue }
  let keys = Set(parameters.keys)
  let matches = light ? !keys.isEmpty && keys.isSubset(of: controls["joint"]!) : keys == allowed
  guard curvePrimary?.includes(keys) ?? matches else { continue }
  if arguments[4] == "negative-whites", parameters["Whites2012"]! >= 0 { continue }
  guard let audit = audits[item.id], audit.status == "authored-target-confirmed", audit.inactiveRequestedControls.isEmpty else {
    throw ComparisonError.unconfirmedCase(item.id)
  }
  guard let parentID = item.parentID,
        let parent = casesByID[parentID], parent.parameters.numeric?.isEmpty == true,
        parent.inputSHA256 == item.inputSHA256, audits[parentID]?.status == "authored-target-confirmed",
        let reference = referenceByID[item.id],
        let parentReference = referenceByID[parentID] else {
    throw ComparisonError.missingNeutral(item.id)
  }
  let source = try image(item.input)
  let expected = try image(reference.reference)
  let neutral = try image(parentReference.reference)
  guard source.extent == expected.extent, source.extent == neutral.extent else {
    throw ComparisonError.mismatchedExtent(item.id)
  }
  let original = pixels(source)
  let target = pixels(expected)
  let neutralTarget = pixels(neutral)
  if let samplesURL {
    for (name, values) in [("input", original), ("target", target), ("neutral", neutralTarget)] {
      try values.withUnsafeBytes {
        try Data($0).write(to: samplesURL.appending(path: "\(item.id)-\(name).f32"), options: .withoutOverwriting)
      }
    }
  }
  let feature: AnyImageEffect
  if let curvePrimary {
    feature = try curvePrimary.feature(parameters)
  } else if light && keys.count == 1, let h = parameters["Highlights2012"] {
    feature = AnyImageEffect(HighlightsFeature(lightroomAmount: h))
  } else if light && keys.count == 1, let s = parameters["Shadows2012"] {
    feature = AnyImageEffect(ShadowsFeature(lightroomAmount: s))
  } else if contrast {
    feature = AnyImageEffect(ContrastFeature(lightroomAmount: parameters["Contrast2012"]!))
  } else if arguments[4] == "vibrance" {
    feature = AnyImageEffect(VibranceFeature(amount: parameters["Vibrance"]!))
  } else if arguments[4] == "blacks" {
    feature = AnyImageEffect(BlacksFeature(amount: parameters["Blacks2012"]!))
  } else if arguments[4] == "negative-whites" {
    feature = AnyImageEffect(WhitesFeature(amount: parameters["Whites2012"]!))
  } else if arguments[4] == "exposure" {
    feature = AnyImageEffect(ExposureFeature(ev: parameters["Exposure2012"]!))
  } else {
    feature = AnyImageEffect(HighlightsShadowsFeature(
      highlights: parameters["Highlights2012"]!, shadows: parameters["Shadows2012"]!
    ))
  }
  for (name, selection) in selections {
    let rendered = try FeatureRenderer(adjustmentRendering: selection).makeImage(from: source, feature: feature)
    let actual = pixels(rendered)
    if let samplesURL, arguments[6] == "--samples" {
      let suffix = name == "standard" ? "standard" : "grading"
      try actual.withUnsafeBytes {
        try Data($0).write(to: samplesURL.appending(path: "\(item.id)-\(suffix).f32"), options: .withoutOverwriting)
      }
    }
    var absolute: [Float] = []
    var response: [Float] = []
    for index in stride(from: 0, to: actual.count, by: 4) {
      let delta = (0..<3).map { actual[index + $0] - target[index + $0] }
      absolute.append(delta.map(abs).max()!)
      response.append((0..<3).map { abs(delta[$0] - (original[index + $0] - neutralTarget[index + $0])) }.max()!)
    }
    let a = metrics(absolute)
    let r = metrics(response)
    let identity: AdjustmentRendering.Identity
    if name == gradingName, let curvePrimary {
      identity = curvePrimary.identity(grading, installed: selection)
    } else if name == gradingName, light {
      identity = keys.count == 2 ? grading.highlightsShadows.identity
        : (keys.contains("Highlights2012") ? grading.highlights.identity : grading.shadows.identity)
    } else if name == gradingName, contrast {
      identity = grading.contrast.identity
    } else {
      identity = arguments[4] == "vibrance" && name == gradingName ? grading.vibrance.identity : selection.identity
    }
    results.append(.init(
      id: item.id, role: item.role, inputSHA256: item.inputSHA256,
      referenceSHA256: reference.referenceSHA256, parentID: parentID,
      neutralReferenceSHA256: parentReference.referenceSHA256,
      requestedSettingsSHA256: item.settingsSHA256,
      outputSettingsSHA256: reference.inspection.metadataSHA256,
      outputICC_SHA256: reference.inspection.iccSHA256,
      outputBits: reference.inspection.bits,
      width: reference.inspection.width, height: reference.inspection.height,
      parameters: parameters, processVersion: audit.processVersion, captureVersion: audit.captureVersion,
      implementation: name, implementationVersion: identity.version,
      configuration: identity.configuration, absoluteMAE: a.mae, responseMAE: r.mae,
      absoluteP99: a.p99, responseP99: r.p99
    ))
    print("\(item.id) \(name) absolute=\(a.mae) response=\(r.mae)")
  }
}
guard !results.isEmpty else { throw ComparisonError.noMatchingCases }
let encoder = JSONEncoder()
encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
try encoder.encode(results).write(to: outputURL, options: .withoutOverwriting)
