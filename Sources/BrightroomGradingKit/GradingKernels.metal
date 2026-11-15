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

  float4 gradingHighlightsShadows(sample_t source, sample_t neighborhood, float highlights, float shadows) {
    if (source.a <= 0.0f) return source;
    const float3 rgb = unpremultiply(source).rgb;
    const float3 guide = unpremultiply(neighborhood).rgb;
    const float luminance = max(0.0f, dot(guide, float3(0.228974564f, 0.691738522f, 0.079286914f)));
    const float tone = luminance / (1.0f + luminance);
    const float low = (1.0f - tone) * (1.0f - tone);
    const float high = tone * tone;
    // One joint response; the original two controls contribute before any decomposition.
    const float coupling = 1.0f / (1.0f + 0.35f * abs(highlights * shadows));
    const float stops = 2.0f * coupling * (shadows * low + highlights * high);
    return premultiply(float4(rgb * exp2(stops), source.a));
  }
}}
#endif
