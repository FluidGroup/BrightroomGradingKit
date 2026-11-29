// swift-tools-version: 6.0
@preconcurrency import PackageDescription

#if TUIST
@preconcurrency import ProjectDescription

// runtime.md's settings, verbatim; scripts/test-tuist-host.py checks that the
// two are equal.
let packageSettings = PackageSettings(
  productTypes: [
    "BrightroomParametric": .framework,
    "BrightroomGradingKit": .framework,
  ],
  targetSettings: [
    // Brightroom's kernel target, as Brightroom's docs/color-adjustment-kernels.md describes.
    "BrightroomColorAdjustmentKernels": .settings(base: [
      "MTL_COMPILER_FLAGS": "$(inherited) -fcikernel -fmetal-math-mode=fast -fmetal-math-fp32-functions=fast",
      "MTLLINKER_FLAGS": "$(inherited) -fcikernel",
      "SWIFT_ACTIVE_COMPILATION_CONDITIONS": "$(inherited) BRIGHTROOM_COLOR_ADJUSTMENTS_DEFAULT_LIBRARY",
    ]),
    "BrightroomGradingKit": .settings(base: [
      "MTL_COMPILER_FLAGS": "$(inherited) -fcikernel -fmetal-math-mode=fast -fmetal-math-fp32-functions=fast",
      "MTLLINKER_FLAGS": "$(inherited) -fcikernel",
      "SWIFT_ACTIVE_COMPILATION_CONDITIONS": "$(inherited) BRIGHTROOM_GRADINGKIT_DEFAULT_LIBRARY",
    ]),
  ]
)
#endif

let package = Package(
  name: "TuistHost",
  dependencies: [
    // This repository.
    .package(path: "../../.."),
  ]
)
