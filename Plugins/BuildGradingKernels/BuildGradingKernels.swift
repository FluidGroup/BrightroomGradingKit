import Foundation
import PackagePlugin

@main
struct BuildGradingKernels: BuildToolPlugin {

  func createBuildCommands(context: PluginContext, target: any Target) async throws -> [Command] {
    let source = target.directoryURL.appending(path: "GradingKernels.metal")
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
          "-fcikernel", "-fmetal-math-mode=fast", "-fmetal-math-fp32-functions=fast",
          source.path, "-o", output.path,
        ],
        inputFiles: [source],
        outputFiles: [output]
      )
    }
  }
}
