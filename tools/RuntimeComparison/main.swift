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
    let parameters: Parameters
    let role: String
    let parentID: String?
  }
  let cases: [Case]
}

struct References: Decodable {

  struct Reference: Decodable {
    let id: String
    let reference: String
    let referenceSHA256: String
  }
  let references: [Reference]
}

struct Measurement: Encodable {

  let id: String
  let role: String
  let inputSHA256: String
  let referenceSHA256: String
  let parentID: String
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
}

struct Audit: Decodable {

  let status: String
  let inactiveRequestedControls: [String]
}

let arguments = CommandLine.arguments
guard arguments.count == 6,
      ["calibration", "validation"].contains(arguments[3]),
      ["exposure", "joint"].contains(arguments[4]),
      let shoulder = Double(arguments[5]) else {
  print("Usage: grading-compare <corpus-root> <new-output.json> <calibration|validation> <exposure|joint> <shoulder>")
  throw ComparisonError.usage
}
let root = URL(fileURLWithPath: arguments[1])
let outputURL = URL(fileURLWithPath: arguments[2])
guard !FileManager.default.fileExists(atPath: outputURL.path) else { throw ComparisonError.outputExists }
let decoder = JSONDecoder()
let study = try decoder.decode(Study.self, from: Data(contentsOf: root.appending(path: "studies/gk3-sdr/cases.json")))
let references = try decoder.decode(References.self, from: Data(contentsOf: root.appending(path: "studies/gk3-sdr/references.json")))
let audits = try decoder.decode([String: Audit].self, from: Data(contentsOf: root.appending(path: "studies/gk3-sdr/case-audit.json")))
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
GradingImplementation(exposureShoulder: shoulder).install(into: &setup)
let selections: [(String, AdjustmentRendering)] = [
  ("standard", .standard),
  ("grading-shoulder-\(shoulder)", setup.makeRendering()),
]
var results: [Measurement] = []
for item in study.cases where item.role == arguments[3] {
  guard let parameters = item.parameters.numeric else { continue }
  let keys = Set(parameters.keys)
  let allowed: Set<String> = arguments[4] == "exposure" ? ["Exposure2012"] : ["Highlights2012", "Shadows2012"]
  guard keys == allowed else { continue }
  guard let audit = audits[item.id], audit.status == "authored-target-confirmed", audit.inactiveRequestedControls.isEmpty else {
    throw ComparisonError.unconfirmedCase(item.id)
  }
  guard let parentID = item.parentID,
        let parent = casesByID[parentID], parent.parameters.numeric?.isEmpty == true,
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
  let feature: AnyImageEffect
  if arguments[4] == "exposure" {
    feature = AnyImageEffect(ExposureFeature(ev: parameters["Exposure2012"]!))
  } else {
    feature = AnyImageEffect(HighlightsShadowsFeature(
      highlights: parameters["Highlights2012"]!, shadows: parameters["Shadows2012"]!
    ))
  }
  for (name, selection) in selections {
    let rendered = try FeatureRenderer(adjustmentRendering: selection).makeImage(from: source, feature: feature)
    let actual = pixels(rendered)
    var absolute: [Float] = []
    var response: [Float] = []
    for index in stride(from: 0, to: actual.count, by: 4) {
      let delta = (0..<3).map { actual[index + $0] - target[index + $0] }
      absolute.append(delta.map(abs).max()!)
      response.append((0..<3).map { abs(delta[$0] - (original[index + $0] - neutralTarget[index + $0])) }.max()!)
    }
    let a = metrics(absolute)
    let r = metrics(response)
    results.append(.init(
      id: item.id, role: item.role, inputSHA256: item.inputSHA256,
      referenceSHA256: reference.referenceSHA256, parentID: parentID,
      implementation: name, implementationVersion: selection.identity.version,
      configuration: selection.identity.configuration, absoluteMAE: a.mae, responseMAE: r.mae,
      absoluteP99: a.p99, responseP99: r.p99
    ))
    print("\(item.id) \(name) absolute=\(a.mae) response=\(r.mae)")
  }
}
guard !results.isEmpty else { throw ComparisonError.noMatchingCases }
let encoder = JSONEncoder()
encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
try encoder.encode(results).write(to: outputURL, options: .withoutOverwriting)
