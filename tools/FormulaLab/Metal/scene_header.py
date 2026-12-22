"""Emit the 13 shared rational-quadratic knots as Metal constants."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from exposure import parameters

data = json.loads((Path(__file__).parents[1] / "coefficients/scene.json").read_text())
print("constant float3 knots[] = {")
for v in zip(data["x"], data["y"], data["slope"], strict=True):
    print("  float3(" + ", ".join(f"{n:.9e}f" for n in v) + "),")
print("};")
print("constant int knotCount = " + str(len(data["x"])) + ";")

c = list(parameters(2.0)[0]) + [0]
for i in range(3):
    values = ", ".join(f"{n:.10e}f" for n in c[i * 4 : i * 4 + 4])
    print(f"constant float4 fullShoulder{i} = float4({values});")
