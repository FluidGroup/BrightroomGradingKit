import Foundation
import ImageIO
import UniformTypeIdentifiers

let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
try FileManager.default.createDirectory(at: output, withIntermediateDirectories: false)
let space = CGColorSpace(name: CGColorSpace.displayP3)!

func write(_ name: String, _ width: Int, _ height: Int, _ sample: (Int, Int) -> [Double]) throws {
  let url = output.appendingPathComponent(name + ".tif")
  precondition(!FileManager.default.fileExists(atPath: url.path))
  var pixels = [UInt16](repeating: 0, count: width * height * 3)
  for y in 0..<height {
    for x in 0..<width {
      let rgb = sample(x, y)
      for channel in 0..<3 {
        pixels[(y * width + x) * 3 + channel] = UInt16((min(1, max(0, rgb[channel])) * 65535).rounded()).littleEndian
      }
    }
  }
  let data = pixels.withUnsafeBytes { Data($0) }
  let bitmap = CGImage(
    width: width,
    height: height,
    bitsPerComponent: 16,
    bitsPerPixel: 48,
    bytesPerRow: width * 6,
    space: space,
    bitmapInfo: .init(rawValue: CGImageAlphaInfo.none.rawValue).union(.byteOrder16Little),
    provider: CGDataProvider(data: data as CFData)!,
    decode: nil,
    shouldInterpolate: false,
    intent: .defaultIntent
  )!
  let writer = CGImageDestinationCreateWithURL(url as CFURL, UTType.tiff.identifier as CFString, 1, nil)!
  CGImageDestinationAddImage(writer, bitmap, [kCGImagePropertyOrientation: 1] as CFDictionary)
  precondition(CGImageDestinationFinalize(writer))
}

if CommandLine.arguments.dropFirst(2).contains("--light") {
  // Rows of the same family vary in exposure, scale, color and position.
  // The final six have distinct spatial layouts and held-out strengths.
  for index in 0..<21 {
    let validation = index >= 15
    let family = index % 3
    let level = index / 3
    let gamma = [0.42, 0.72, 1.0, 1.6, 3.0, 0.58, 2.1][level]
    let phase = Double(level) * 0.91
    let width = validation ? 144 : 128
    let height = validation ? 96 : 80
    try write("light-\(index)", width, height) { x, y in
      let u = (Double(x) + 0.5) / Double(width)
      let v = (Double(y) + 0.5) / Double(height)
      let a = validation ? 1 - v : u
      let b = validation ? u : v
      let frequency = 2 + Double(level) * 0.37
      let detail = sin(97 * u + phase) * cos(83 * v + 0.4)
      let wave = sin(a * .pi * frequency + phase) * cos(b * 8 - phase)
      if family == 0 {
        // A smooth ramp, adjacent steps and a textured surround.
        let position = b < 0.28 ? a : b < 0.5 ? floor(12 * a) / 11 : 0.5 + 0.41 * wave + 0.07 * detail
        return Array(repeating: pow(position, gamma), count: 3)
      }
      if family == 1 {
        // A full color cube in patches and saturated gradients.
        let i = x / 4 + (width / 4) * (y / 4)
        let offset = validation ? 0.5 : 0.0
        if i < 512 {
          return [i % 8, i / 8 % 8, i / 64].map { pow((Double($0) + offset) / (7 + 2 * offset), gamma) }
        }
        return (0..<3).map { channel in
          let hue = 8 * b + phase + Double(channel) * 2.094
          return pow(a * (0.52 + 0.48 * cos(hue)), gamma)
        }
      }
      // Correlated colors with a hard silhouette and fine texture.
      let ridge = 0.43 + 0.17 * sin(a * 7.3 + phase)
      let base = (b < ridge ? 0.71 : 0.29) + 0.16 * wave + 0.08 * detail
      return (0..<3).map { channel in
        let tint = 0.14 * sin(5 * a - 5 * b + phase + 2.1 * Double(channel))
        return pow(max(0, min(1, base + tint)), gamma)
      }
    }
  }
  exit(0)
}

let contrast = CommandLine.arguments.dropFirst(2).contains("--contrast")
let meter = CommandLine.arguments.dropFirst(2).contains("--contrast-meter")
if contrast || meter {
  func gray(_ value: Double) -> [Double] { Array(repeating: value, count: 3) }
  func wedge(_ name: String, _ field: (Int, Int) -> [Double]) throws {
    try write(name, 128, 64) { x, y in
      if y < 4 { return gray(Double(y * 128 + x) / 511) }
      return field(x, y - 4)
    }
  }

  if meter {
    let toe = [1, 2, 4, 6, 8, 10, 12, 15, 18, 22, 25, 30, 35, 40, 60, 80]
    for (i, level) in toe.enumerated() {
      try wedge("toe-\(i)") { _, _ in gray(Double(level) / 1000) }
    }
    let levels = [(0.0, 0.12), (0, 0.36), (0, 0.50), (0, 0.72), (0, 0.9),
                  (0.12, 0.3), (0.25, 0.55), (0.5, 0.8), (0.45, 1), (0.8, 1)]
    for i in 0..<60 {
      let (low, high) = levels[i / 6]
      try wedge("field-\(i)") { _, _ in
        (0..<3).map { ($0 == i % 3) != (i % 6 >= 3) ? high : low }
      }
    }
    for (i, block) in [1, 2, 4, 8, 16, 64].enumerated() {
      try wedge("pattern-\(i)") { x, y in
        gray((x / block + y / block).isMultiple(of: 2) ? 0 : 1)
      }
    }
    for i in 0..<12 {
      try wedge("palette-\(i)") { x, y in
        let t = Double(i) * 2.4
        let value = i < 6 ? 0.5 : Double(x + y) / 186
        return (0..<3).map { value + 0.46 * cos(t + Double($0) * 2.1) }
      }
    }
    exit(0)
  }

  for level in Array(stride(from: 0, through: 100, by: 5)) + [8, 24, 57, 82, 93] {
    try wedge("gray-\(level)") { _, _ in gray(Double(level) / 100) }
  }
  for level in stride(from: 5, through: 95, by: 5) {
    try wedge("step-\(level)") { _, y in gray(y * 100 < 60 * level ? 1 : 0) }
  }
  for i in 0..<12 {
    try wedge("color-\(i)") { _, _ in
      (0..<3).map { component in
        let active = (component == i % 3) != (i % 6 >= 3)
        return active ? (i < 6 ? 1 : 0.68) : (i < 6 ? 0 : 0.14)
      }
    }
  }
  for i in 0..<6 {
    try wedge("mix-\(i)") { x, y in
      let ramp = Double(x) / 127
      switch i {
      case 0: return gray(ramp)
      case 1: return gray(ramp * ramp)
      case 2: return gray(sqrt(ramp))
      case 3: return gray(x < 64 ? 0.15 : 0.85)
      case 4: return gray((x + y).isMultiple(of: 2) ? 0.15 : 0.85)
      default: return gray(x < 64 ? 0.35 : 0.65)
      }
    }
  }
  for i in 0..<6 {
    try wedge("check-\(i)") { x, y in
      let u = (Double(x) + 0.5) / 128
      let v = (Double(y) + 0.5) / 60
      switch i {
      case 0: return gray(y < 16 ? 0.87 : 0.04)
      case 1: return gray(u < 0.27 ? 0.23 : 0.95)
      case 2: return [0.9 * u, 0.85 * v, 0.25]
      case 3: return [0.08, 0.15, 0.82]
      case 4: return [0.96, 0.64, 0.21]
      default:
        let wave = 0.10 * cos(22 * .pi * v)
        return [u * u, u + wave, v * (1 - u)]
      }
    }
  }
}

// Compact charts keep large sweeps of global adjustments cheap to archive.
// The validation chart samples the centres between grid values independently.
if contrast || CommandLine.arguments.dropFirst(2).contains("--curves-primaries") {
  for validation in [false, true] {
    func step(_ index: Int, count: Int) -> Double {
      validation ? (Double(index) + 0.5) / Double(count) : Double(index) / Double(count - 1)
    }
    try write(validation ? "compact-validation" : "compact-fit", 128, 64) { x, y in
      let i = 128 * y + x
      if i < 2048 {
        return Array(repeating: step(i, count: 2048), count: 3)
      }
      if i < 4096 {
        let ramp = step(i % 256, count: 256)
        let band = (i - 2048) / 256
        if band < 3 { return (0..<3).map { $0 == band ? ramp : 0 } }
        if band < 6 { return (0..<3).map { $0 == band - 3 ? 0 : ramp } }
        let hue = (validation ? 0.42 : 0.0) + Double(band) * 2.1
        return (0..<3).map { ramp * ramp * (0.8 + 0.2 * cos(hue + Double($0) * 2 * .pi / 3)) }
      }
      let j = i - 4096
      return [j % 16, j / 16 % 16, j / 256].map { step($0, count: 16) }
    }
  }
  exit(0)
}

for validation in [false, true] {
  try write(validation ? "rgb-validation" : "rgb-fit", 1024, 256) { x, y in
    if y >= 128 {
      let ramp = validation ? (Double(x) + 0.5) / 1024 : Double(x) / 1023
      let band = (y - 128) / 16
      if band == 0 { return [ramp, ramp, ramp] }
      if band < 4 {
        return (0..<3).map { $0 == band - 1 ? ramp : 0 }
      }
      let offsets = [0.03, -0.02, 0.01]
      return (0..<3).map { ramp + offsets[($0 + band) % 3] * sin(.pi * ramp) }
    }
    let node = (x / 4) + y * 256
    let indices = [node % 32, (node / 32) % 32, node / 1024]
    return indices.map { validation ? (Double($0) + 0.5) / 32 : Double($0) / 31 }
  }
}
try write("dark-colors", 512, 256) { x, y in
  let level = pow(Double(x) / 511, 3)
  let hue = Double(y) / 256 * 2 * .pi
  return (0..<3).map { level * (0.8 + 0.2 * cos(hue + Double($0) * 2 * .pi / 3)) }
}
for (name, surround) in [("surround-dark", 0.03), ("surround-light", 0.97), ("surround-middle", 0.43)] {
  try write(name, 512, 512) { x, y in
    let level = (224..<288).contains(y) ? Double(x) / 511 : surround
    return [level, level, level]
  }
}
try write("surround-validation", 512, 512) { x, y in
  let level = (208..<304).contains(y) ? Double(x) / 511 : (x < 256 ? 0.16 : 0.84)
  return [level, level, level]
}
for validation in [false, true] {
  let width = validation ? 960 : 768
  let height = validation ? 640 : 512
  let frequencies = validation ? [3.0, 5, 11, 19, 29, 43, 61, 89] : [1.0, 2, 4, 8, 16, 32, 64, 96]
  try write(validation ? "frequency-validation" : "frequency-fit", width, height) { x, y in
    let periodCount = frequencies[min(7, y * 8 / height)]
    let level = x < width / 2 ? 0.22 : 0.72
    let v = level + 0.15 * cos(2 * .pi * Double(x) / Double(width) * periodCount)
    return [v, v, v]
  }
}
for (name, width, height) in [("vignette-landscape", 768, 512), ("vignette-portrait", 512, 768), ("vignette-square", 512, 512)] {
  try write(name, width, height) { x, y in
    let bright = x > width * 3 / 4 && y < height / 4
    return bright ? [0.98, 0.95, 0.88] : [0.55, 0.55, 0.55]
  }
}
for (name, side) in [("grain-fit", 512), ("grain-validation", 1024)] {
  try write(name, side, side) { x, y in
    let levels = [0.03, 0.18, 0.5, 0.82, 0.97]
    let level = y < side / 2 ? levels[min(4, x * 5 / side)] : Double(x) / Double(side - 1)
    return [level, level, level]
  }
}
