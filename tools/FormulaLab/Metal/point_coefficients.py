"""Run during compilation. Generate only scalar polynomial coefficients."""

import json
from pathlib import Path

points = json.loads((Path(__file__).parents[1] / "coefficients/points.json").read_text())
print("enum EndpointPolynomials {")
for name in ("lift", "black", "roll", "toe"):
    print(f"  static let {name} = {points[name]}")
print("}")
