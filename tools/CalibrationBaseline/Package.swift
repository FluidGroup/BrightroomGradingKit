// swift-tools-version: 6.3
import PackageDescription

let package = Package(
  name: "CalibrationBaseline",
  platforms: [.iOS(.v17), .macOS(.v14)],
  dependencies: [
    .package(url: "https://github.com/FluidGroup/Brightroom", revision: "b92ea6b110b9e920e90109974d54f20b4b06f50d"),
  ],
  targets: [
    .target(name: "Samples", dependencies: [.product(name: "BrightroomParametric", package: "Brightroom")]),
    .executableTarget(name: "Capture", dependencies: ["Samples"]),
    .testTarget(name: "SamplesTests", dependencies: ["Samples"]),
  ]
)
