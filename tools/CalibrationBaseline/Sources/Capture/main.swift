import Foundation
import Samples

let encoder = JSONEncoder()
encoder.outputFormatting = [.sortedKeys]
try encoder.encode(captureSamples()).write(to: URL(fileURLWithPath: CommandLine.arguments[1]), options: .withoutOverwriting)
