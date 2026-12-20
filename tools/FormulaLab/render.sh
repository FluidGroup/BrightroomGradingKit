#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
: "${LAB:?Set LAB to an absolute path for a fresh study directory}"
export TOOLCHAINS=Metal
swift build --product grading-compare
out=.build/debug
swiftc -O -parse-as-library -I "$out" tools/FormulaLab/Render.swift \
  "$out/BrightroomGradingKit.o" "$out/BrightroomParametric.o" \
  "$out/BrightroomColorAdjustmentKernels.o" -o "$out/formula-render"
"$out/formula-render" "${FORMULA_CHALLENGE:-$PWD}" "$LAB"
