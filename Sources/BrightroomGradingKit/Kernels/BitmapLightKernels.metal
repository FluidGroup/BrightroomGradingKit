#include <metal_stdlib>
#include <CoreImage/CoreImage.h>
#include "ColorAdjustmentWorkingSpace.metalh"
using namespace metal;

#if defined(__METAL_CIKERNEL__)
#include "BitmapLightFit.metalh"

static float bitmapGray(float3 bounded) {
  return dot(bounded, float3(0.30f, 0.59f, 0.11f));
}

static float bitmapLevel(float gray) {
  return 0.25f * log2(gray + 1.0f / 1024.0f);
}

static float2 bitmapStats(float4 field, float level) {
  if (field.a <= 0.0f) return float2(level, 0.0f);
  const float2 moments = field.rg / field.a;
  return float2(moments.x, sqrt(max(0.0f, moments.y - moments.x * moments.x)));
}

extern "C" { namespace coreimage {

  float4 bitmapLightMeter(sample_t source) {
    if (source.a <= 0.0f) return float4(0.0f);
    const float3 bounded = saturate(brightroom::linearP3ToROMM(unpremultiply(source).rgb));
    const float level = bitmapLevel(bitmapGray(bounded));
    return float4(level, level * level, 0.0f, 1.0f) * source.a;
  }

  float4 bitmapLight(sample_t source, sample_t nearField, sample_t farField, sample_t globalField, float2 amounts) {
    if (source.a <= 0.0f) return source;
    const float3 rgb = unpremultiply(source).rgb;
    const float3 bounded = saturate(brightroom::linearP3ToROMM(rgb));
    const float gray = bitmapGray(bounded);
    const float level = bitmapLevel(gray);
    const float high = max(bounded.r, max(bounded.g, bounded.b));
    const float low = min(bounded.r, min(bounded.g, bounded.b));
    const float span = high - low;
    const float2 scene = bitmapStats(globalField, level);
    // Uniform gray fields were neutral in the original spatial study.
    // Fade out before extrapolating below the calibration range. Allow
    // for cancellation in the second moment with half-float intermediates.
    const float coverage = smoothstep(0.06f, 0.125f, scene.y);
    const float4 slopes = bitmapStops(float4(level, sqrt(gray), high, low),
      float4(bitmapStats(nearField, level), bitmapStats(farField, level)), float4(scene, amounts));
    // Blend endpoint slopes towards a common gain as chroma vanishes.
    const float base = dot(slopes.xy, amounts);
    const float2 stops = coverage * float2(base, base + span * dot(slopes.zw, amounts));
    const float2 gain = exp2(clamp(stops, -8.0f, 8.0f));
    const float2 x = float2(high, low);
    const float2 y = saturate(x * gain / (1.0f + 0.8f * x * (gain - 1.0f)));
    const float3 position = span > 0.0f ? (bounded - low) / span : float3(0.0f);
    const float3 mapped = mix(float3(min(y.x, y.y)), float3(y.x), position);
    return premultiply(float4(rgb + brightroom::linearROMMToP3(mapped - bounded), source.a));
  }
}}
#endif
