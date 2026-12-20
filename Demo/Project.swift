import ProjectDescription

let project = Project(
  name: "GradingDemo",
  packages: [
    .remote(
      url: "https://github.com/FluidGroup/Brightroom",
      requirement: .revision("8094165bb5555f3da25d75c974dfcfa930fb0113")
    ),
    .local(path: ".."),
  ],
  settings: .settings(base: [
    "SWIFT_VERSION": "6.0",
    "TARGETED_DEVICE_FAMILY": "1,2",
  ]),
  targets: [
    .target(
      name: "GradingDemo",
      destinations: [.iPhone, .iPad],
      product: .app,
      bundleId: "app.muukii.BrightroomGradingDemo",
      deploymentTargets: .iOS("18.0"),
      infoPlist: .extendingDefault(with: [
        "CFBundleDisplayName": "XMP Lab",
        "UILaunchScreen": [:],
        "UISupportedInterfaceOrientations": [
          "UIInterfaceOrientationPortrait",
          "UIInterfaceOrientationLandscapeLeft",
          "UIInterfaceOrientationLandscapeRight",
        ],
        "LSSupportsOpeningDocumentsInPlace": true,
        "CFBundleDocumentTypes": [[
          "CFBundleTypeName": "Lightroom XMP",
          "CFBundleTypeRole": "Viewer",
          "LSHandlerRank": "Alternate",
          "LSItemContentTypes": ["com.adobe.xmp"],
        ]],
        "UTImportedTypeDeclarations": [[
          "UTTypeIdentifier": "com.adobe.xmp",
          "UTTypeDescription": "XMP metadata",
          "UTTypeConformsTo": ["public.xml"],
          "UTTypeTagSpecification": ["public.filename-extension": ["xmp"]],
        ]],
      ]),
      sources: ["Sources/**"],
      resources: ["Resources/**"],
      dependencies: [.package(product: "BrightroomParametric"), .package(product: "BrightroomGradingKit")]
    ),
    .target(
      name: "GradingDemoTests",
      destinations: [.iPhone, .iPad],
      product: .unitTests,
      bundleId: "app.muukii.BrightroomGradingDemoTests",
      deploymentTargets: .iOS("18.0"),
      infoPlist: .default,
      sources: ["Tests/**"],
      dependencies: [.target(name: "GradingDemo")]
    ),
  ],
  schemes: [
    .scheme(
      name: "GradingDemo",
      shared: true,
      buildAction: .buildAction(targets: ["GradingDemo"]),
      testAction: .targets(["GradingDemoTests"]),
      runAction: .runAction(configuration: .debug)
    )
  ]
)
