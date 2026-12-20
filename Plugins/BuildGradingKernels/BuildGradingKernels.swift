import Foundation
import PackagePlugin

@main
struct BuildGradingKernels: BuildToolPlugin {

  func createBuildCommands(context: PluginContext, target: any Target) async throws -> [Command] {
    let sources = ["GradingKernels.metal"] + [
      "ColorMixerCalibrationKernels.metal", "HighlightShadowKernels.metal",
      "ColorGradingKernels.metal", "ClarityKernels.metal", "TextureKernels.metal",
      "DehazeKernels.metal", "CameraRawGrainKernels.metal",
      "CurveAndPrimaryKernels.metal", "BitmapLightKernels.metal", "RAWLightKernels.metal",
    ].map { "Kernels/" + $0 }
    let inputs = sources.map { target.directoryURL.appending(path: $0) }
    let headers = ["ColorAdjustmentWorkingSpace.metalh", "BitmapLightFit.metalh"].map {
      target.directoryURL.appending(path: "Kernels/" + $0)
    }
    let platforms = [
      (name: "ios", sdk: "iphoneos", target: "air64-apple-ios17.0"),
      (name: "simulator", sdk: "iphonesimulator", target: "air64-apple-ios17.0-simulator"),
      (name: "macos", sdk: "macosx", target: "air64-apple-macos14.0"),
      (name: "catalyst", sdk: "macosx", target: "air64-apple-ios17.0-macabi"),
    ]
    return platforms.map { platform in
      let output = context.pluginWorkDirectoryURL.appending(path: "GradingKernels-\(platform.name).metallib")
      return .buildCommand(
        displayName: "Compile GradingKit kernels (\(platform.name))",
        executable: URL(fileURLWithPath: "/usr/bin/xcrun"),
        arguments: [
          "--sdk", platform.sdk, "metal", "-target", platform.target,
          // Tuist hosts compile the kernels with these flags too (runtime.md,
          // "Tuist external packages"); change both together.
          "-fcikernel", "-fmetal-math-mode=fast", "-fmetal-math-fp32-functions=fast",
        ] + inputs.map(\.path) + ["-o", output.path],
        inputFiles: inputs + headers,
        outputFiles: [output]
      )
    }
  }
}
