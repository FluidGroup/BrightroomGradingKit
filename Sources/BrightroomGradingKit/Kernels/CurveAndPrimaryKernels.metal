// Copyright (c) 2026 Hiroshi Kimura (Muukii)

#if defined(__METAL_CIKERNEL__)
#include <CoreImage/CoreImage.h>
#include "ColorAdjustmentWorkingSpace.metalh"
using namespace metal;

// As in Brightroom's master point curve, sample just inside the extrema.
// Applying one secant to all channels keeps the middle channel's position.
struct HueLine {
  float3 position;
  float2 inset;
  float2 samples;
};

static HueLine hueLine(float3 rgb) {
  const float low = min(rgb.r, min(rgb.g, rgb.b));
  const float high = max(rgb.r, max(rgb.g, rgb.b));
  const float span = high - low;
  const float3 position = span > 0.0f ? (rgb - low) / span : float3(0.0f);
  const float middle = clamp(position.b, min(position.r, position.g), max(position.r, position.g));
  const float2 inset = 0.5f * middle * (1.0f - middle) * float2(1.0f - middle, middle);
  return {position, inset, float2(low, high) + float2(span, -span) * inset};
}

static float3 extendSamples(HueLine line, float2 values) {
  const float slope = (values.y - values.x) / (1.0f - line.inset.x - line.inset.y);
  const float2 endpoints = saturate(values + float2(-slope, slope) * line.inset);
  return mix(float3(endpoints.x), float3(endpoints.y), line.position);
}

static float3 encodeTone(float3 x) {
  return select(1.055f * pow(x, float3(1.0f / 2.4f)) - 0.055f, 12.92f * x, x <= 0.0031308f);
}

static float3 decodeTone(float3 x) {
  return select(pow((x + 0.055f) / 1.055f, float3(2.4f)), x / 12.92f, x <= 0.04045f);
}

// Map the split to one half, apply two endpoint-slope corrections and undo
// the coordinate change. Replacing the split by its complement inverts it.
static float centerSplit(float x, float split) {
  return x * (1.0f - split) / (x * (1.0f - split) + (1.0f - x) * split);
}

static float regionCurve(float x, float split, float2 first, float2 second) {
  float t = centerSplit(x, split);
  t += t * (1.0f - t) * mix(first.x, first.y, t);
  t += t * (1.0f - t) * mix(second.x, second.y, t);
  return centerSplit(saturate(t), 1.0f - split);
}

static float parametricTone(float x, float4 first, float4 second, float3 split) {
  const float mid = split.y;
  if (x < mid) {
    x = mid * regionCurve(x / mid, split.x / mid, float2(first.x, 0.0f), float2(second.x, 0.0f));
  } else {
    x = mid + (1.0f - mid) * regionCurve((x - mid) / (1.0f - mid),
      (split.z - mid) / (1.0f - mid), float2(0.0f, first.w), float2(0.0f, second.w));
  }
  return regionCurve(x, mid, first.yz, second.yz);
}

static float2 primarySample(coreimage::sampler table, float x) {
  const float2 point = float2(x * 4095.0f + 0.5f, 0.5f);
  return coreimage::sample(table, coreimage::samplerTransform(table, point)).rg;
}

static float3 primaryTone(float3 rgb, coreimage::sampler table, bool inverse) {
  const HueLine line = hueLine(rgb);
  const float2 a = primarySample(table, line.samples.x);
  const float2 b = primarySample(table, line.samples.y);
  return extendSamples(line, line.samples + (inverse ? float2(a.r, b.r) : float2(a.g, b.g)));
}

extern "C" { namespace coreimage {

  float4 gradingParametricCurve(sample_t source, float4 first, float4 second, float3 split) {
    if (source.a <= 0.0f) return source;
    const float3 rgb = unpremultiply(source).rgb;
    const float3 bounded = saturate(brightroom::linearP3ToROMM(rgb));
    const HueLine line = hueLine(encodeTone(bounded));
    const float2 x = decodeTone(float3(line.samples, 0.0f)).xy;
    const float3 y = float3(parametricTone(x.x, first, second, split),
      parametricTone(x.y, first, second, split), 0.0f);
    const float3 result = decodeTone(extendSamples(line, encodeTone(y).xy));
    // Keep the original out-of-range residual in linear light.
    return premultiply(float4(rgb + brightroom::linearROMMToP3(result - bounded), source.a));
  }

  float4 gradingColorCalibration(sampler image, sampler table, float3 hue, float3 saturation) {
    const float4 source = sample(image, samplerCoord(image));
    if (source.a <= 0.0f) return source;
    const float3 rgb = unpremultiply(source).rgb;
    const float3 bounded = saturate(brightroom::linearP3ToROMM(rgb));
    const float3 scene = primaryTone(bounded, table, true);
    const float3 rotated = scene + (scene.brg - scene) * hue.brg - (scene.gbr - scene) * hue.gbr;
    const float3 corrected = rotated + (rotated - rotated.brg) * saturation.brg
      + (rotated - rotated.gbr) * saturation.gbr;
    const float3 result = primaryTone(saturate(corrected), table, false);
    return premultiply(float4(rgb + brightroom::linearROMMToP3(result - bounded), source.a));
  }

}}
#endif
