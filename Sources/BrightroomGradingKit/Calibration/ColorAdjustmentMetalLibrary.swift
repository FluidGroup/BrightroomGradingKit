import Foundation

enum ColorAdjustmentMetalLibrary {

  static func data() throws -> Data {
    try loaded.get()
  }

  private static let loaded: Result<Data, any Error> = Result {
    #if BRIGHTROOM_GRADINGKIT_DEFAULT_LIBRARY
    // Tuist's external-package integration does not run the build-tool plugin.
    // The host's Metal build settings compile the kernels into the default
    // library (runtime.md, "Tuist external packages").
    let name = "default"
    #elseif targetEnvironment(macCatalyst)
    let name = "GradingKernels-catalyst"
    #elseif targetEnvironment(simulator)
    let name = "GradingKernels-simulator"
    #elseif os(iOS)
    let name = "GradingKernels-ios"
    #else
    let name = "GradingKernels-macos"
    #endif
    guard let url = Bundle.module.url(forResource: name, withExtension: "metallib") else {
      throw GradingImplementation.RenderingError.missingLibrary(name)
    }
    return try Data(contentsOf: url)
  }
}
