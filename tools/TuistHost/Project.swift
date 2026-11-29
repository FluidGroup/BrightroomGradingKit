import ProjectDescription

// The package's public integration tests, built against BrightroomGradingKit
// as a Tuist host consumes it: through `.external(name:)`, with the settings
// in Tuist/Package.swift, so the kernels load from the default library
// (runtime.md, "Tuist external packages"). scripts/test-tuist-host.py runs it.
let project = Project(
  name: "TuistHost",
  targets: [
    .target(
      name: "TuistHostTests",
      destinations: [.iPhone, .mac],
      product: .unitTests,
      bundleId: "org.brightroom.grading.TuistHostTests",
      deploymentTargets: .multiplatform(iOS: "17.0", macOS: "14.0"),
      sources: [
        "../../tests/BrightroomGradingKitTests/GradingSetupIntegrationTests.swift",
        "../../tests/BrightroomGradingKitTests/InstalledOutputTests.swift",
        "../../tests/BrightroomGradingKitTests/RenderingFixtures.swift",
      ],
      dependencies: [
        .external(name: "BrightroomGradingKit"),
        .external(name: "BrightroomParametric"),
      ],
      settings: .settings(base: ["SWIFT_VERSION": "6"])
    ),
  ]
)
