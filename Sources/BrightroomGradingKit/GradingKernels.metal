#include <metal_stdlib>
#include <CoreImage/CoreImage.h>
using namespace metal;

#if defined(__METAL_CIKERNEL__)
extern "C" { namespace coreimage {

  float4 gradingExposure(sample_t source, float ev, float shoulder) {
    if (source.a <= 0.0f) return source;
    const float3 rgb = unpremultiply(source).rgb;
    const float gain = exp2(ev);
    const float3 result = rgb * gain / (1.0f + shoulder * max(gain - 1.0f, 0.0f) * max(rgb, 0.0f));
    return premultiply(float4(result, source.a));
  }

}}
#endif
