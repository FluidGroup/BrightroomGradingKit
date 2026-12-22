"""Build a temporary variant of the specified ProRAW source without editing it."""

import json
import sys
from pathlib import Path


def function(name, curve):
    points = list(zip(curve["x"], curve["y"], curve["slope"], strict=True))
    left, right = curve["domain"]
    triples = ",\n".join("  float3(" + ", ".join(f"{v:.9e}f" for v in row) + ")" for row in points)
    return f"""
constant float3 {name}Points[] = {{
{triples}
}};

float {name}LStar(float ev) {{
  float x = saturate((ev-({left:.9e}f))/{right - left:.9e}f);
  int i = 0;
  for (int j = 1; j < {len(points) - 1}; ++j) i += x >= {name}Points[j].x;
  float3 a = {name}Points[i], b = {name}Points[i+1];
  float dx = b.x-a.x, dy = b.y-a.y, m = dy/dx;
  float t = saturate((x-a.x)/dx), r = t*(1.f-t);
  return 100.f*(a.y + dy*(m*t*t+a.z*r)/(m+(a.z+b.z-2.f*m)*r));
}}
"""


def emit(original):
    data = json.loads((Path(__file__).parents[1] / "coefficients/raw.json").read_text())
    start = original.index("// Measured neutral L*")
    end = original.index("// Two stop gains", start)
    body = original.index("  float x = clamp(", original.index("float displayValue("))
    tail = original.index("  float f = (l + 16.0f)", body)
    return (
        original[:start]
        + function("standard", data["default"])
        + function("proRaw", data["apple"])
        + original[end:body]
        + """
  float stops = log2(max(linear, 1e-20f)) + ev;
  float l = appleEmbedded ? proRawLStar(stops) : standardLStar(stops);
"""
        + original[tail:]
    )


if __name__ == "__main__":
    print(emit(Path(sys.argv[1]).read_text()))
