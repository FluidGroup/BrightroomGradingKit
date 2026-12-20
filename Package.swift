// swift-tools-version: 6.3
import PackageDescription

let package = Package(
  name: "BrightroomGradingKit",
  platforms: [
    .iOS(.v17),
    .macOS(.v14),
  ],
  products: [
    .library(name: "BrightroomGradingKit", targets: ["BrightroomGradingKit"]),
    .executable(name: "grading-compare", targets: ["GradingCompare"]),
  ],
  dependencies: [
    .package(url: "https://github.com/FluidGroup/Brightroom", revision: "8094165bb5555f3da25d75c974dfcfa930fb0113"),
  ],
  targets: [
    .target(
      name: "BrightroomGradingKit",
      dependencies: [.product(name: "BrightroomParametric", package: "Brightroom")],
      exclude: ["Kernels/ColorAdjustmentWorkingSpace.metalh", "Kernels/BitmapLightFit.metalh"],
      resources: [.process("Resources")],
      plugins: [.plugin(name: "BuildGradingKernels")]
    ),
    .executableTarget(
      name: "GradingCompare",
      dependencies: ["BrightroomGradingKit"],
      path: "tools/RuntimeComparison"
    ),
    .target(
      name: "GradingKitEditorExample",
      dependencies: [
        "BrightroomGradingKit",
        .product(name: "BrightroomUI", package: "Brightroom", condition: .when(platforms: [.iOS])),
      ],
      path: "Examples/EditorHost"
    ),
    .testTarget(
      name: "BrightroomGradingKitTests",
      dependencies: [
        "BrightroomGradingKit",
        "GradingKitEditorExample",
        .product(name: "BrightroomEngine", package: "Brightroom", condition: .when(platforms: [.iOS])),
      ],
      path: "tests/BrightroomGradingKitTests",
      resources: [
        .copy("Resources/CalibratedFeatureBaseline.json"),
        .copy("Resources/CalibratedFeatureBaseline-iOS.json"),
        .copy("Resources/ExposureReferenceSamples.json"),
      ]
    ),
    .plugin(name: "BuildGradingKernels", capability: .buildTool()),
  ],
  swiftLanguageModes: [.v6]
)
