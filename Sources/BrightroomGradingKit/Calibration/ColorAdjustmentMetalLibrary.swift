import Foundation

enum ColorAdjustmentMetalLibrary {

  static func data() throws -> Data {
    try loaded.get()
  }

  private static let loaded: Result<Data, any Error> = Result {
    #if targetEnvironment(macCatalyst)
    let platform = "catalyst"
    #elseif targetEnvironment(simulator)
    let platform = "simulator"
    #elseif os(iOS)
    let platform = "ios"
    #else
    let platform = "macos"
    #endif
    let name = "GradingKernels-\(platform)"
    guard let url = Bundle.module.url(forResource: name, withExtension: "metallib") else {
      throw GradingImplementation.RenderingError.missingLibrary(name)
    }
    return try Data(contentsOf: url)
  }
}
