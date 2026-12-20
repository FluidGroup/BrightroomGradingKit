#!/bin/bash
# From tools/FormulaLab. Build the experiment outside the package target.
set -euo pipefail
cd "$(dirname "$0")/../../.."
: "${LAB:?Set LAB to the prepared chart study path}"
export TOOLCHAINS=Metal
dir="$PWD/tools/FormulaLab/Metal"
out="${OUT:-$LAB/../metal}"
mkdir -p "$out"
python3 "$dir/scene_header.py" > "$out/Scene.metalh"
python3 "$dir/point_coefficients.py" > "$out/EndpointPolynomials.swift"
xcrun --sdk macosx metal -target air64-apple-macos14.0 \
  -I "$out" -I Sources/BrightroomGradingKit/Kernels \
  -fcikernel -fmetal-math-mode=fast -fmetal-math-fp32-functions=fast \
  "$dir/Color.metal" -o "$out/Color.metallib"
swift build --disable-automatic-resolution -c release --product grading-compare
products=.build/release
swiftc -parse-as-library -O -swift-version 6 -D FORMULA_METAL \
  -module-cache-path "$out/modules" -I "$products" "$dir"/../Render.swift "$dir"/*.swift "$out/EndpointPolynomials.swift" \
  "$products/BrightroomGradingKit.o" "$products/BrightroomParametric.o" \
  "$products/BrightroomColorAdjustmentKernels.o" -o "$products/formula-metal"
