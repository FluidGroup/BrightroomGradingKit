// Copyright (c) 2026 Hiroshi Kimura (Muukii)

import CoreImage
import Foundation
import Testing

/// The measured 64-step chart as an uncompressed, single-directory Bayer DNG.
/// The test builds the sensor data locally, with no embedded preview or XMP.
enum SyntheticRAW {

  static func stepChart(shift: Int = 0, profileName: String? = nil) -> Data {
    let width = 768, height = 512
    let profile = profileName.map { Array($0.utf8) + [UInt8(0)] } ?? []
    let entries = profile.isEmpty ? 19 : 20
    let name = Array("Brightroom Synthetic CFA 1".utf8) + [UInt8(0)]
    let nameOffset = 8 + 2 + 12 * entries + 4
    let matrixOffset = nameOffset + name.count + name.count % 2
    let balanceOffset = matrixOffset + 8 * 9
    let profileOffset = balanceOffset + 8 * 3
    let sensorOffset = profileOffset + profile.count + profile.count % 2
    var data = Data(capacity: sensorOffset + width * height * 2)

    func short(_ value: Int) {
      data.append(UInt8(truncatingIfNeeded: value))
      data.append(UInt8(truncatingIfNeeded: value >> 8))
    }

    func long(_ value: Int) {
      short(value)
      short(value >> 16)
    }

    func entry(_ tag: Int, _ type: Int, _ count: Int, _ value: Int) {
      short(tag)
      short(type)
      long(count)
      long(value)
    }

    short(0x4949)
    short(42)
    long(8)
    short(entries)
    entry(254, 4, 1, 0)
    entry(256, 4, 1, width)
    entry(257, 4, 1, height)
    entry(258, 3, 1, 16)
    entry(259, 3, 1, 1)
    entry(262, 3, 1, 32803) // Color filter array
    entry(273, 4, 1, sensorOffset)
    entry(277, 3, 1, 1)
    entry(278, 4, 1, height)
    entry(279, 4, 1, width * height * 2)
    entry(33421, 3, 2, 0x00020002)
    entry(33422, 1, 4, 0x02010100) // RGGB
    entry(50706, 1, 4, 0x00000401)
    entry(50708, 2, name.count, nameOffset)
    entry(50714, 3, 1, 512)
    entry(50717, 4, 1, 16383)
    entry(50721, 10, 9, matrixOffset)
    entry(50728, 5, 3, balanceOffset)
    entry(50778, 3, 1, 21) // D65
    if !profile.isEmpty {
      precondition(profile.count > 4)
      entry(50936, 2, profile.count, profileOffset)
    }
    long(0)
    data.append(contentsOf: name)
    if name.count % 2 != 0 { data.append(0) }
    for numerator in [
      174985, -83005, -26921, -96927, 187601, 4156, 3951, -14486, 75063,
      54000, 100000, 71000,
    ] {
      long(numerator)
      long(100000)
    }
    data.append(contentsOf: profile)
    if profile.count % 2 != 0 { data.append(0) }
    precondition(data.count == sensorOffset)

    let neutral = SIMD3<Double>(0.54, 1, 0.71)
    let bands: [SIMD3<Double>] = [
      .init(1, 1, 1), .init(1, 0.7, 0.4), .init(0.5, 0.8, 1), .init(0.4, 1, 0.6),
      .init(1, 0.5, 0.8), .init(0.65, 0.6, 1), .init(1, 1, 0.25), .init(1, 1, 1),
    ]
    for band in bands {
      var pair = [UInt16]()
      for row in 0..<2 {
        for x in 0..<width {
          let channel = row + x % 2
          let level = exp2(-13 + Double((x / 12 + shift) % 64) * 14 / 63)
          let signal = min(1.0, level * band[channel] * neutral[channel])
          pair.append(UInt16((512 + 15871 * signal).rounded(.toNearestOrEven)).littleEndian)
        }
      }
      pair.withUnsafeBytes { bytes in
        for _ in 0..<32 {
          data.append(contentsOf: bytes)
        }
      }
    }
    return data
  }

  /// Release each decoder and graph before opening another DNG with identical
  /// geometry. A reference pass clears cached intermediates between sources.
  /// Then request the same regions in a different order on one context.
  static func checkSuccessiveImages(_ makeImage: (CIRAWFilter) throws -> CIImage) throws {
    let sources = [0, 8, 13, 21, 39].map { stepChart(shift: $0) }
    let colorSpace = RenderingFixtures.workingColorSpace
    let context = CIContext(options: [
      .workingFormat: CIFormat.RGBAh, .workingColorSpace: colorSpace, .cacheIntermediates: false,
    ])

    func sample(_ index: Int) throws -> Data {
      try autoreleasepool {
        let raw = try #require(CIRAWFilter(imageData: sources[index], identifierHint: "com.adobe.raw-image"))
        let image = try makeImage(raw)
        let region = CGRect(x: image.extent.midX - 90, y: image.extent.midY - 128, width: 180, height: 256)
        var bytes = Data(count: 180 * 256 * 8)
        try bytes.withUnsafeMutableBytes { buffer in
          let output = CIRenderDestination(bitmapData: try #require(buffer.baseAddress),
            width: 180, height: 256, bytesPerRow: 180 * 8, format: .RGBAh)
          output.colorSpace = colorSpace
          let task = try context.startTask(toRender: image, from: region, to: output, at: .zero)
          _ = try task.waitUntilCompleted()
        }
        return bytes
      }
    }

    let expected = try sources.indices.map { index in
      context.clearCaches()
      return try sample(index)
    }
    #expect(Set(expected).count == sources.count)
    for round in 0..<3 {
      for i in sources.indices {
        let index = (i + round * 2) % sources.count
        let matches = try sample(index) == expected[index]
        #expect(matches, "Unexpected pixels for DNG \(index) in round \(round)")
      }
    }
  }
}
