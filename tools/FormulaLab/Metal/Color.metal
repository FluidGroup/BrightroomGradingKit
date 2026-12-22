// Experimental color, endpoint and tone passes. The surrounding Core Image graph matches to linear P3.
#include <CoreImage/CoreImage.h>
#include <metal_stdlib>
#include "ColorAdjustmentWorkingSpace.metalh"
using namespace metal;

namespace formula {
#include "Scene.metalh"

static inline float safeDivide(float a, float b) {
  return b == 0.f ? 0.f : a / b;
}

static inline float square(float a) {
  return a * a;
}

static inline float transfer(float x, bool inverse) {
  int i = 0;
  for (int j = 1; j < knotCount - 1; j++) {
    i += x >= (inverse ? knots[j].y : knots[j].x);
  }
  const float3 a = knots[i], b = knots[i+1];
  const float dx = b.x-a.x, dy = b.y-a.y, m = dy/dx;
  const float curvature = a.z + b.z - 2.f*m;
  if (inverse) {
    float h = (x-a.y)/dy;
    float p = m-a.z+h*curvature, q = a.z-h*curvature, r = -m*h;
    float t = -2.f*r/(q+sqrt(max(q*q-4.f*p*r,0.f)));
    return a.x + dx*saturate(t);
  }
  float t = (x-a.x)/dx, r = t*(1.f-t);
  return a.y + dy*(m*t*t+a.z*r)/(m+curvature*r);
}

static inline float2 inset(float f) {
  return (.5f*f*(1.f-f))*float2(1.f-f, f);
}

static inline float3 chord(float3 x, bool inverse) {
  float lo = min3(x.r, x.g, x.b), hi = max3(x.r, x.g, x.b);
  float3 t = (x-lo)*safeDivide(1.f,hi-lo);
  float2 w = inset(median3(t.r,t.g,t.b));
  float l = transfer(lo+w.x*(hi-lo),inverse), u = transfer(hi-w.y*(hi-lo),inverse);
  float span = (u-l)/(1.f-w.x-w.y);
  return mix(saturate(l-w.x*span),saturate(u+w.y*span),t);
}

static inline float hue6(float3 x, float lo, float hi) {
  float norm = safeDivide(1.f,hi-lo);
  float h = hi==x.r ? (x.g-x.b)*norm :
    (hi==x.g ? 2.f+(x.b-x.r)*norm : 4.f+(x.r-x.g)*norm);
  return h<0.f ? h+6.f : h;
}

static inline float3 hueRGB(float h) {
  return saturate(float3(abs(h-3.f)-1.f, 2.f-abs(h-2.f), 2.f-abs(h-4.f)));
}

static inline float hueFraction(float h) {
  return 1.f-abs(fmod(h,2.f)-1.f);
}

static inline float2 vibrance(float m, float v, float h, float amount) {
  float s = saturate(safeDivide(v-m,v));
  float dark = 1.f-square(saturate(1.f-16.f*v));
  float z = s*(1.f-s);
  float level = v + amount*(amount>0.f ? .25f : 1.f)*v*(1.f-v)*z*(2.f-z)*dark;
  float sat;
  if (amount<0.f) {
    sat = s*(1.f+.25f*amount)*(1.f+amount-.5f*amount*s*(1.f+s)*dark);
  } else {
    h = h>=5.f ? h-6.f : h;
    float skin = saturate(min(h+1.f,4.f*(.75f-h)));
    float protect = skin*(1.f-s*s);
    float boost = 1.f-(1.f-amount)*protect;
    level = mix(v,level,boost);
    float influence = (1.f-(17.f/35.f)*protect)*boost;
    sat = s/(1.f-(5.f/6.f)*amount*(1.f-s)*(1.f-v*(1.f-s))*dark*influence);
  }
  return float2(level*(1.f-sat),level);
}

static inline float3 mixBands(float3 x, float amount, bool useBands,
                              thread const float4 *bands, thread const float4 *slopes) {
  float lo = min3(x.r,x.g,x.b), hi = max3(x.r,x.g,x.b);
  float h = hue6(x,lo,hi);
  float3 shift = 0.f;
  for (int i = 0; useBands && i<8; ++i) {
    float d = h-bands[i].w;
    d -= 6.f*floor((d+3.f)/6.f);
    float t = abs(d)/(d<0 ? slopes[(i+7)%8].w : slopes[i].w);
    float a = saturate(1.f-t);
    shift += a*a*((1.f+2.f*t)*bands[i].xyz+d*slopes[i].xyz);
  }
  float2 w = inset(hueFraction(h));
  float m = lo+w.x*(hi-lo), v = hi-w.y*(hi-lo);
  float k = shift.z*(1.f-square(square(square(1.f-(v-m)))));
  for (int i = 0; i<2; ++i) {
    v += k*v*(1.f-v);
    m += k*m*(1.f-m);
  }
  if (amount!=0.f) {
    float2 values = vibrance(m,v,h,amount);
    m = values.x;
    v = values.y;
  }
  float s = safeDivide(v-m,v);
  float down = .5f*min(shift.y,0.f)*(v-m);
  float up = max(shift.y,0.f)*(5.f/6.f)*(1.f-s)*(1.f-m)*(1.f-square(saturate(1.f-16.f*v)));
  m = v*(1.f-s/(1.f-up))-down;
  v += down;
  h += shift.x;
  h -= 6.f*floor(h/6.f);
  w = inset(hueFraction(h));
  float span = (v-m)/(1.f-w.x-w.y);
  return mix(saturate(m-w.x*span),saturate(v+w.y*span),hueRGB(h));
}

static inline float3 warp(float3 x, float p) {
  return (1.f-p)*x/((1.f-p)*x+p*(1.f-x));
}

static inline float3 shift(float3 x, float3 a) {
  return 2.f*a*x*(1.f-x)/(1.f+a*(2.f*x-1.f));
}

static inline float3 toe(float3 x) {
  float3 u = saturate(x/.48f);
  return (1.f-u)*(1.f-u)*(1.f+.5f*u);
}

static inline float3 grade(float3 x, float pivot, float wide,
                           float4 shadow, float4 middle, float4 light, float4 globalWheel) {
  float3 z = warp(x,pivot);
  float3 w = 4.f*z*(1.f-z);
  float3 mid = w*(wide+(1.f-wide)*w);
  float3 wing = (1.f-wide)*(1.f-w*w);
  float3 dark = select(float3(wide),wide+wing,z<.5f);
  float3 bright = select(float3(wide),wide+wing,z>.5f);
  float s = shadow.w, h = light.w;
  z = saturate(z+(min(s,.7f*s)*dark*(1.f-z)-min(-h,-.7f*h)*bright*z)*z*(1.f-z));
  if (s>0.f || h<0.f) {
    float3 q = warp(z,1.f-pivot);
    float3 e = select(1.055f*pow(q,float3(1.f/2.4f))-.055f,12.92f*q,q<=.0031308f);
    e += .112f*(max(s,0.f)*toe(e)+min(h,0.f)*toe(1.f-e));
    q = select(pow(max(.0f,(e+.055f)/1.055f),float3(2.4f)),e/12.92f,e<=.04045f);
    z = warp(q,pivot);
  }
  z = saturate(z+(shadow.xyz*dark*(1.f-z)-light.xyz*bright*z)*z*(1.f-z));
  z += mid*shift(z,middle.xyz);
  z += mid*shift(z,float3(.24f*middle.w));
  z = warp(z,1.f-pivot);
  z += shift(z,float3(.24f*globalWheel.w));
  return saturate(z+shift(z,globalWheel.xyz));
}
}

extern "C" { namespace coreimage {
float4 formulaColor(sample_t pixel, float4 hue, float4 primary, float4 options,
    float4 b0, float4 b1, float4 b2, float4 b3, float4 b4, float4 b5, float4 b6, float4 b7,
    float4 s0, float4 s1, float4 s2, float4 s3, float4 s4, float4 s5, float4 s6, float4 s7,
    float4 shadow, float4 mid, float4 light, float4 globalWheel, float4 grade) {
  using namespace formula;
  if (pixel.a<=0.f) return pixel;
  float3 input = unpremultiply(pixel).rgb;
  float3 x = saturate(brightroom::linearP3ToROMM(input));
  float3 z = x;
  if (options.x!=0.f) {
    z = chord(z,false);
    z = z+hue.zxy*(z.zxy-z)-hue.yzx*(z.yzx-z);
    z = saturate(z+primary.yzx*(z-z.yzx)+primary.zxy*(z-z.zxy));
    z = saturate(z+hue.w*(z-dot(z,float3(.2880402f,.7118741f,.0000857f))));
    if (primary.w!=0.f || options.y!=0.f) {
      float4 bands[8] = {b0,b1,b2,b3,b4,b5,b6,b7};
      float4 slopes[8] = {s0,s1,s2,s3,s4,s5,s6,s7};
      z = mixBands(z,primary.w,options.y!=0.f,bands,slopes);
    }
    z = chord(z,true);
    if (options.w < 1.f) z = mix(x,z,options.w);
  }
  if (options.z!=0.f) z = formula::grade(z,grade.x,grade.y,shadow,mid,light,globalWheel);
  return premultiply(float4(input+brightroom::linearROMMToP3(z-x),pixel.a));
}
float4 formulaPoints(sample_t pixel, float4 params, float4 roll, float4 tail, float4 toe) {
  using namespace formula;
  if (pixel.a<=0.f) return pixel;
  float3 input = unpremultiply(pixel).rgb;
  float3 x = saturate(brightroom::linearP3ToROMM(input));
  float3 t = chord(x,false);
  const float3 weights(.25f,.5f,.25f);
  float white = params.x, black = params.y;
  if (white>0.f) {
    float low = min3(t.r,t.g,t.b), high = max3(t.r,t.g,t.b);
    float2 ends(low,high);
    float2 mapped = saturate(ends+white*ends*ends/(1.f+ends));
    t = mapped.x + (t-low)*safeDivide(mapped.y-mapped.x,high-low);
  } else if (white<0.f) {
    float u = dot(t,weights);
    float a = 2.f*sqrt(max(u,0.f))-1.f;
    float k = ((((tail.y*a+tail.x)*a+roll.w)*a+roll.z)*a+roll.y)*a+roll.x;
    t *= 1.f+u*(1.f-u*u)*white/(-white+(1.f+white)*max(.002f,k));
  }
  if (black>0.f) {
    float u = dot(t,weights);
    float scale = 1.f + black*square(1.f-u)/(params.z*(1.f+8.f*u)+9.f*black*u);
    float low = min3(t.r,t.g,t.b), high = max3(t.r,t.g,t.b);
    float a = saturate(scale*low), b = saturate(scale*high);
    t = a + (t-low)*safeDivide(b-a,high-low);
  } else if (black<0.f) {
    float3 z = saturate(log2(.45f/max(t,max(.001f,.49f*params.z)))*.125f);
    float3 a = 2.f*z-1.f;
    float3 shape = z*((((tail.z*a+toe.w)*a+toe.z)*a+toe.y)*a+toe.x);
    t = saturate(t-(1.f-t)*params.z*saturate(1.f-shape));
  }
  float3 z = chord(t,true);
  return premultiply(float4(input+brightroom::linearROMMToP3(params.w*(z-x)),pixel.a));
}
}}

#include "Tone.metalh"
