#!/bin/bash
# GK points to the checkout with the two calibration tables.
set -euo pipefail
cd "$(dirname "$0")/../../.."
: "${GK:?Choose the checkout of the ProRAW experiment}"
: "${RAWLAB:?Set an absolute output directory}"
export TOOLCHAINS=Metal
dir="$PWD/tools/FormulaLab/Raw"
base="$GK/Sources/BrightroomGradingKit"
original="$base/Kernels/RAWLightKernels.metal"
mkdir -p "$RAWLAB"
python3 "$dir/emit.py" "$original" > "$RAWLAB/Variant.metal"
build_library() {
  xcrun --sdk macosx metal -target air64-apple-macos14.0 -fcikernel \
    -fmetal-math-mode=fast -fmetal-math-fp32-functions=fast \
    -I "$base/Kernels" "$1" "$base/GradingKernels.metal" -o "$RAWLAB/$2.metallib"
}
build_library "$original" table
build_library "$RAWLAB/Variant.metal" analytic
xcrun --sdk iphoneos metal -target air64-apple-ios17.0 -fcikernel \
    -fmetal-math-mode=fast -fmetal-math-fp32-functions=fast -I "$base/Kernels" \
    "$RAWLAB/Variant.metal" -o "$RAWLAB/analytic-ios.metallib"
out=.build/release
swiftc -parse-as-library -swift-version 6 -O -I "$out" -module-cache-path "$RAWLAB/modules" \
  "$dir/Replay.swift" "$base/RAWLight.swift" "$base/Calibration/RAWLightRecipe.swift" \
  "$base/Calibration/ColorAdjustmentKernelSpace.swift" "$base/Calibration/CacheScope.swift" \
  "$out/BrightroomParametric.o" "$out/BrightroomColorAdjustmentKernels.o" -o "$RAWLAB/raw-replay"
