#include <metal_stdlib>
#include <CoreImage/CoreImage.h>
#include "Kernels/ColorAdjustmentWorkingSpace.metalh"
using namespace metal;

#if defined(__METAL_CIKERNEL__)
static float exposureShoulder(float value, float gain, float shoulder) {
  const float power = 1.125f;
  return value * gain / pow(1.0f + (shoulder / 0.75f)
    * (pow(gain, power) - 1.0f) * pow(max(value, 0.0f), power), 1.0f / power);
}

extern "C" { namespace coreimage {

  // Core Image uses the argument when matching graph nodes. It must never
  // affect the sample, including extended color values and transparency.
  float4 brightroomCacheScope(sample_t source, float4 cacheKey) {
    return source;
  }

  float4 gradingExposure(sample_t source, float ev, float shoulder) {
    if (source.a <= 0.0f) return source;
    const float3 rgb = unpremultiply(source).rgb;
    if (ev <= 0.0f) return premultiply(float4(rgb * exp2(ev), source.a));

    const float3 romm = brightroom::linearP3ToROMM(rgb);
    const float gain = exp2(1.5f * ev);
    const float low = min(min(romm.r, romm.g), romm.b);
    const float high = max(max(romm.r, romm.g), romm.b);
    const float mappedLow = exposureShoulder(low, gain, shoulder);
    const float mappedHigh = exposureShoulder(high, gain, shoulder);
    // Interpolate the middle channel to retain its position between the extrema.
    const float3 mapped = high > low
      ? mappedLow + (romm - low) * ((mappedHigh - mappedLow) / (high - low))
      : float3(mappedLow);
    const float3 result = brightroom::linearROMMToP3(mapped);
    return premultiply(float4(result, source.a));
  }

}}
#endif
