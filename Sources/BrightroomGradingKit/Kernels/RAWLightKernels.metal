// Copyright (c) 2026 Hiroshi Kimura (Muukii)

#if defined(__METAL_CIKERNEL__)
#include <CoreImage/CoreImage.h>
#include "ColorAdjustmentWorkingSpace.metalh"

using namespace metal;

namespace {

// Measured neutral L* at quarter stops from -12 through +2.5 EV.
// See docs/calibration/raw-light.md for the synthetic DNG experiment.
constant float lightness[] = {
  0.0000000f, 0.0340861f, 0.0637931f, 0.0829489f, 0.0973623f, 0.1468729f,
  0.1880350f, 0.2650702f, 0.3565974f, 0.5348103f, 0.6935632f, 0.8632901f,
  1.0522186f, 1.3005622f, 1.5866984f, 1.9437726f, 2.3605499f, 2.8256839f,
  3.3567056f, 4.0345969f, 4.8938780f, 6.0087395f, 7.4458846f, 9.2728089f,
  11.4085289f, 13.8135622f, 16.4895055f, 19.4262874f, 22.6262935f, 26.0516444f,
  29.7083614f, 33.6137207f, 37.7813779f, 42.2366945f, 46.9997215f, 52.0758839f,
  57.3853529f, 62.7049890f, 67.9275319f, 72.9799189f, 77.7775774f, 82.2571254f,
  86.5093979f, 90.6029306f, 92.0819036f, 92.9003573f, 94.6765590f, 96.2002789f,
  97.3903226f, 98.2895806f, 98.9562019f, 99.3427676f, 99.3665599f, 99.5168301f,
  99.6860954f, 100.0000000f, 100.0000000f, 100.0000000f, 100.0000000f
};

// Apple Embedded Color Profile with local tone mapping and EDR at zero.
// Same quarter-stop grid as lightness. Only the final tone curve changes.
constant float appleLightness[] = {
  0.00f, 0.00f, 0.00f, 0.00f, 0.00f, 0.00f, 0.00f, 0.00f,
  0.00f, 0.00f, 0.00f, 0.00f, 0.00f, 0.00f, 0.00f, 0.00f,
  0.02f, 0.03f, 0.04f, 0.06f, 0.10f, 0.17f, 0.20f, 0.32f,
  0.50f, 0.74f, 1.04f, 1.44f, 2.48f, 4.43f, 7.59f, 11.50f,
  15.53f, 19.53f, 23.62f, 27.69f, 32.02f, 36.59f, 41.33f, 46.40f,
  51.61f, 56.90f, 62.22f, 67.50f, 72.73f, 77.68f, 82.18f, 86.14f,
  88.51f, 91.09f, 93.29f, 94.94f, 96.31f, 97.40f, 98.23f, 98.84f,
  99.32f, 99.70f, 100.00f
};

// Two stop gains (highlights and shadows) per term at each luminance
// knot. The first thirteen terms describe the image, the last describes
// its local surround. The input order is given in brightroomRAWStops.
constant float2 responses[][14] = {
  { // -12.000 EV
    float2(0.03943174f, 3.05514001f), float2(0.01976826f, 0.50693488f), float2(0.02721538f, -0.46859472f),
    float2(-0.03220773f, -0.41758381f), float2(0.05141145f, 0.55496057f), float2(0.01931434f, 0.23424929f),
    float2(-0.00455789f, -0.51985145f), float2(-0.04048419f, -1.29207076f), float2(-0.02230544f, -0.59441358f),
    float2(-0.12194389f, 0.31788311f), float2(0.07649911f, -0.09969419f), float2(0.02935683f, 0.15021680f),
    float2(-0.01855623f, 0.18671062f), float2(0.04424952f, -0.40472152f)
  },
  { // -10.773 EV
    float2(0.05087999f, 2.53600310f), float2(-0.01303765f, 0.28295137f), float2(0.04773983f, -0.48642510f),
    float2(-0.02983232f, -0.03983687f), float2(0.05724523f, 0.24370490f), float2(0.02798814f, 0.53198083f),
    float2(-0.00012520f, -0.66504613f), float2(-0.02387933f, -1.63743347f), float2(-0.10748846f, -0.80951112f),
    float2(0.08369860f, 0.00306024f), float2(0.02947302f, -0.03176355f), float2(-0.04343719f, 0.03732516f),
    float2(-0.01109955f, 0.42469632f), float2(-0.00433381f, 0.37506503f)
  },
  { // -9.545 EV
    float2(0.14084637f, 1.92484864f), float2(-0.08461554f, -0.68220671f), float2(0.14633600f, 0.26370499f),
    float2(0.00531779f, 0.64031089f), float2(0.05723321f, 0.62265347f), float2(0.00002192f, 0.00293147f),
    float2(0.05591292f, 0.05148238f), float2(0.01136417f, -1.38587619f), float2(-0.16703669f, -0.91006771f),
    float2(0.29136317f, -0.36368964f), float2(-0.02053486f, 0.39831357f), float2(-0.08317196f, -0.55725649f),
    float2(-0.00277795f, 1.02438159f), float2(0.00262313f, 0.16889069f)
  },
  { // -8.318 EV
    float2(0.35651152f, 2.56563994f), float2(-0.18171015f, -1.72608591f), float2(0.21451980f, 0.61052208f),
    float2(0.12384607f, 1.73813227f), float2(0.04934504f, 0.77511414f), float2(-0.01517191f, -0.21371293f),
    float2(0.12291252f, 0.57291123f), float2(0.10839299f, -0.79900952f), float2(-0.20928041f, -0.14885887f),
    float2(0.59061767f, -0.14536840f), float2(0.04869224f, 0.29287988f), float2(-0.20451920f, -0.84671770f),
    float2(-0.00948335f, 1.04035284f), float2(0.02705328f, 0.28960180f)
  },
  { // -7.091 EV
    float2(0.65939210f, 3.21605916f), float2(-0.43643158f, -2.66636331f), float2(0.20500058f, 0.65890850f),
    float2(0.27306491f, 2.01735794f), float2(-0.00281661f, 0.53305445f), float2(0.10630488f, 0.40944921f),
    float2(0.13327316f, -0.35744323f), float2(0.24740417f, -0.16234809f), float2(-0.14251716f, 0.32104318f),
    float2(0.90614500f, 0.33831825f), float2(0.06839713f, -0.09744174f), float2(-0.28819029f, -0.49735523f),
    float2(-0.00786711f, 0.45016567f), float2(-0.00184432f, -0.04872771f)
  },
  { // -5.864 EV
    float2(0.94971458f, 2.48672529f), float2(-0.69427976f, -2.10120299f), float2(0.24506952f, 0.65897705f),
    float2(0.46791096f, 1.67473431f), float2(0.03348512f, 0.07979605f), float2(0.08230148f, 0.26032371f),
    float2(0.30693928f, -0.44573222f), float2(0.35620719f, 0.56490706f), float2(-0.26257706f, -0.16353946f),
    float2(0.91832634f, 0.71870441f), float2(0.13243114f, -0.27862196f), float2(-0.42447608f, -0.41396905f),
    float2(-0.33541630f, -0.28525389f), float2(0.04146685f, -0.31174502f)
  },
  { // -4.636 EV
    float2(1.57444342f, 1.44364352f), float2(-0.81252802f, -1.60601527f), float2(0.21570677f, 0.42614585f),
    float2(0.47988228f, 1.11187201f), float2(-0.08498446f, 0.33744384f), float2(-0.41608723f, -0.10830548f),
    float2(0.36540249f, -0.22727741f), float2(0.75624256f, 0.61657165f), float2(-0.40530018f, -0.30882390f),
    float2(0.96899366f, 0.44851880f), float2(-0.24376509f, -0.58277618f), float2(-0.39395413f, -0.53371790f),
    float2(-0.98138435f, -0.29900339f), float2(-0.06721981f, -0.21271714f)
  },
  { // -3.409 EV
    float2(2.38992786f, 0.63832733f), float2(-0.50590950f, -0.82152989f), float2(0.53796609f, 0.11092459f),
    float2(0.34391758f, 0.47302757f), float2(-0.82871485f, 0.26315951f), float2(-0.34550457f, 0.26619436f),
    float2(1.12061785f, -0.08487172f), float2(3.04920176f, -0.17722831f), float2(-0.99835267f, 0.00605425f),
    float2(2.09588239f, 0.01250881f), float2(0.09197472f, -0.20445985f), float2(-0.60023710f, -0.66895607f),
    float2(-1.66162380f, 0.06363779f), float2(-0.19917585f, -0.00474604f)
  },
  { // -2.182 EV
    float2(2.08772988f, 0.21452429f), float2(-0.56596173f, -0.31332662f), float2(-0.09387236f, 0.10605548f),
    float2(0.10760768f, 0.18581611f), float2(0.05902426f, 0.18305602f), float2(-0.29235466f, 0.20588046f),
    float2(0.38070122f, 0.06075330f), float2(0.98238984f, 0.06086911f), float2(-0.18494790f, -0.05354974f),
    float2(0.82925327f, 0.14463526f), float2(0.20735618f, -0.04086362f), float2(-0.52054286f, -0.42781365f),
    float2(0.01054630f, 0.16220971f), float2(-0.10995939f, -0.02628219f)
  },
  { // -0.955 EV
    float2(2.83491234f, 0.02927917f), float2(-0.23107584f, -0.15887810f), float2(-0.67524837f, 0.07680436f),
    float2(-0.12639471f, 0.13948719f), float2(-0.00200668f, 0.08206799f), float2(-0.24392213f, 0.07566558f),
    float2(0.00765619f, 0.08783205f), float2(0.32798297f, 0.11026504f), float2(0.11879307f, 0.07829060f),
    float2(0.31853893f, 0.10955716f), float2(0.63495533f, 0.02084152f), float2(-0.67989906f, -0.23050933f),
    float2(0.53888494f, 0.25002359f), float2(-0.18780114f, -0.00929540f)
  },
  { // 0.273 EV
    float2(4.19774745f, -0.04134063f), float2(0.02919552f, -0.10479095f), float2(-0.79652184f, 0.04164890f),
    float2(-0.42327744f, 0.12324540f), float2(-0.04345708f, -0.00681682f), float2(-0.11372698f, 0.00386679f),
    float2(0.01228044f, 0.07739407f), float2(0.09167045f, 0.06695550f), float2(-0.09296962f, 0.09134031f),
    float2(0.06542941f, 0.06484358f), float2(0.71603504f, 0.02923066f), float2(-0.68869418f, -0.14993999f),
    float2(0.33612103f, 0.22468081f), float2(-0.08207047f, 0.01047555f)
  },
  { // 1.500 EV
    float2(5.30457517f, -0.03119090f), float2(-0.08984050f, -0.04227188f), float2(-0.50426333f, -0.03756733f),
    float2(-0.44547191f, 0.07975774f), float2(-0.27302941f, -0.07025771f), float2(-0.05220949f, -0.01654760f),
    float2(0.14111785f, 0.06453586f), float2(-0.04634100f, 0.01583488f), float2(-0.09203562f, 0.02284671f),
    float2(0.02576337f, 0.01115069f), float2(0.31051821f, 0.04551518f), float2(-0.54736469f, -0.05395170f),
    float2(0.25656481f, 0.15398121f), float2(-0.42872388f, 0.04092137f)
  }
};

float logLuminance(float3 rgb) {
  float y = dot(rgb, float3(0.241182f, 0.692236f, 0.066581f));
  return log2(clamp(y, 1.0f / 4096.0f, 2.0f));
}

float displayValue(float linear, float ev, bool appleEmbedded) {
  float x = clamp((log2(max(linear, 1e-20f)) + ev + 12.0f) * 4.0f, 0.0f, 58.0f);
  int i = min(int(x), 57);
  float t = x - float(i);
  float l = appleEmbedded ? mix(appleLightness[i], appleLightness[i + 1], t)
                          : mix(lightness[i], lightness[i + 1], t);
  float f = (l + 16.0f) / 116.0f;
  return l > 8.0f ? f * f * f : l / 903.296296f;
}

// Tone the two extrema in linear ROMM. The middle channel keeps its
// relative position, avoiding three independent highlight shoulders.
float4 develop(float4 source, float ev, bool appleEmbedded) {
  if (source.a <= 0.0f) return source;
  float3 rgb = brightroom::linearP3ToROMM(source.rgb / source.a);
  float low = min(rgb.r, min(rgb.g, rgb.b));
  float high = max(rgb.r, max(rgb.g, rgb.b));
  float3 t = (rgb - low) / max(high - low, 1e-9f);
  float3 result = mix(float3(displayValue(low, ev, appleEmbedded)),
                      float3(displayValue(high, ev, appleEmbedded)), t);
  return float4(brightroom::linearROMMToP3(result) * source.a, source.a);
}

// Range weights separate adjacent surfaces at an edge. Spatial weights
// have already been applied by the Gaussian blur on each reduced field.
float2 rangeSum(float4 field, float x, float first) {
  float2 center = -12.0f + float2(first, first + 1.0f) * 2.6f;
  float2 distance = (x - center) / 1.600f;
  float2 weight = exp(-0.5f * distance * distance);
  return float2(dot(field.xy, weight), dot(field.zw, weight));
}

} // namespace

extern "C" { namespace coreimage {

  float4 brightroomRAWBase(sample_t source, float ev, float appleEmbedded) {
    return develop(source, ev, appleEmbedded > 0.0f);
  }

  // Use a bounded log exposure for analysis. The original samples remain
  // unbounded until they reach the tone curve.
  float4 brightroomRAWGuide(sample_t source) {
    float x = logLuminance(unpremultiply(source).rgb);
    return float4((x + 12.0f) / 13.0f, x + 6.0f, 0.0f, 1.0f);
  }

  // Split a sample between the two nearest exposure bands. Each pair
  // carries the weighted log luminance and the corresponding mass.
  float4 brightroomRAWLocalBand(sample_t guide, float first) {
    float centered = clamp(guide.g, -6.0f, 7.0f);
    float position = (centered + 6.0f) / 2.6f;
    float2 mass = saturate(1.0f - abs(position - float2(first, first + 1.0f)));
    return float4(centered * mass, mass);
  }

  // Build a 12 by 27 table, one row per whole stop of local contrast.
  // Distribution statistics and slope limits stay out of the per-pixel work.
  float4 brightroomRAWStops(sampler histogram, float2 amount, destination dest) {
    float mass = 0.0f;
    float3 moments = 0.0f;
    float4 ranges = 0.0f;
    float4 bandMeans = 0.0f;
    float brightMean = 0.0f;
    const float4 start = float4(0.0f, 0.15f, 0.40f, 0.65f);
    const float4 widths = float4(0.07f, 0.20f, 0.20f, 0.20f);
    const float bin = 13.0f / 128.0f;
    for (int k = 0; k < 128; ++k) {
      float center = float(k) + 0.5f;
      float probability = sample(histogram, samplerTransform(histogram, float2(center, 0.5f))).r;
      float x = center * bin - 12.0f;
      moments += probability * float3(x, (x + 6.0f) * (x + 6.0f), exp2(x));
      ranges += probability * saturate(float4((x + 6.0f) / 3.0f, x + 3.0f, -7.0f - x, x + 1.0f));
      // Average percentile bands. A single median can jump between two
      // distant tones when a half-float histogram is nearly balanced.
      float next = mass + probability;
      float4 fraction = saturate((next - start) / widths) - saturate((mass - start) / widths);
      bandMeans += x * fraction;
      brightMean += x * (saturate((next - 0.93f) / 0.07f) - saturate((mass - 0.93f) / 0.07f));
      mass = next;
    }
    moments /= max(mass, 1e-8f);
    ranges /= max(mass, 1e-8f);
    float mean = moments.r;
    float brightness = (mean + 6.0f) * 0.25f;
    float variance = max(0.0f, moments.g - (mean + 6.0f) * (mean + 6.0f));
    float contrast = (sqrt(variance) - 3.0f) * 0.5f;
    float light = (log2(max(moments.b, 1.0f / 4096.0f)) + 3.0f) / 3.0f;
    float4 levels = (bandMeans - mean) * 0.2f;
    float brightest = (brightMean - mean) * 0.2f;
    float local = (floor(dest.coord().y) - 13.0f) * 0.25f;
    int column = int(dest.coord().x);

    // With the surroundings held fixed, the local term decreases as the
    // input brightens. Reserve enough slope for it in every interval.
    float margin = 0.0f;
    for (int k = 0; k < 12; ++k) {
      float2 loss = max(responses[k][13] * amount, 0.0f);
      margin = max(margin, (loss.x + loss.y) * 0.25f);
    }
    float step = (0.980000f - margin) * (13.5f / 11.0f);
    float left = -1000.0f;
    float right = 1000.0f;
    for (int k = 0; k < 12; ++k) {
      float2 gains = responses[k][0] + responses[k][1] * brightness
        + responses[k][2] * contrast + responses[k][3] * light
        + responses[k][4] * (2.0f * ranges.x - 1.0f)
        + responses[k][5] * ranges.y + responses[k][6] * ranges.z + responses[k][7] * ranges.w
        + responses[k][8] * levels.x + responses[k][9] * levels.y
        + responses[k][10] * levels.z + responses[k][11] * levels.w
        + responses[k][12] * brightest + responses[k][13] * local;
      float target = step * float(k) + dot(clamp(gains, 0.0f, 8.0f), amount);
      if (k <= column) left = max(left, target);
      if (k >= column) right = min(right, target);
    }
    // The midpoint of the prefix maximum and suffix minimum is monotone
    // and preserves an already ordered row exactly.
    return float4((left + right) * 0.5f - step * float(column), brightness * 3.000000f, 0.0f, 1.0f);
  }

  float4 brightroomRAWLight(sampler image, sampler dark, sampler mid, sampler bright,
    sampler surround, sampler stops, float3 geometry, float ev, float appleEmbedded, destination dest) {
    float4 pixel = sample(image, samplerCoord(image));
    if (pixel.a <= 0.0f) return pixel;
    float x = logLuminance(unpremultiply(pixel).rgb);
    float2 p = (dest.coord() - geometry.xy) * geometry.z;
    float2 sums = rangeSum(sample(dark, samplerTransform(dark, p)), x, 0.0f)
      + rangeSum(sample(mid, samplerTransform(mid, p)), x, 2.0f)
      + rangeSum(sample(bright, samplerTransform(bright, p)), x, 4.0f);
    // Give an isolated pixel a small weight at its own luminance.
    float base = x + 1.200f * (sums.x - sums.y * (x + 6.0f)) / (sums.y + 0.0300f);
    float neighborhood = sample(surround, samplerTransform(surround, p)).g - 6.0f;
    float shift = sample(stops, samplerTransform(stops, float2(0.5f))).g;
    float2 pos = float2((base - shift + 12.0f) * (11.0f / 13.5f), neighborhood - base + 13.0f);
    float2 uv = clamp(pos, float2(0.0f), float2(11.0f, 26.0f)) + 0.5f;
    float adjustment = sample(stops, samplerTransform(stops, uv)).r;
    return develop(pixel, ev + adjustment, appleEmbedded > 0.0f);
  }

}} // extern "C" namespace coreimage
#endif
