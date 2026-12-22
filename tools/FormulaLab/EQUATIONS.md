# SDR response equations

These equations predict control **responses** from an already developed RGB image. They are hypotheses from measured exports and GradingKit's earlier calibration work. No Adobe implementation is assumed. The [executable composition](formula.py) is the precise definition, including branches, fallbacks and constants. The files in [coefficients](coefficients/) hold scalars for the formulas. There is no image atlas or input fingerprint in the evaluation path.

Let $C$ clamp to $[0,1]$, $E$ be the sRGB transfer function, $D=E^{-1}$, $S_{ab}(x)=w^2(3-2w)$ with $w=C((x-a)/(b-a))$. Signed sliders are divided by 100 unless otherwise noted. A ratio with a zero denominator is zero where `ratio` is used. A neutral edit is an exact bypass. For scene round trips with bounded extremes, `substep` fades the change below the first unit (0.01 EV for exposure) to eliminate a jump at neutral.

## Shared coordinate and RGB reconstruction

1. Let $M$ be the linear Display P3 to D50 ROMM matrix in [common.py](common.py), $x=C(Mp)$. A bounded operation $f$ contributes $p'=p+M^{-1}(f(x)-x)$. Negative and above-white input residuals survive this step. This does not establish a model for HDR.
2. [Scene](scene.py) fits a scalar $T$ to the existing 257 primary samples. On a span of width $w$ and height $h$, write $m=h/w$, $t=(x-x_i)/w$ and $r=t(1-t)$. The 13 knots hold abscissa, ordinate and positive slope $d_i$. The inverse solves a quadratic in $t$ on the same span.

$$
T(x)=y_i+h\frac{m t^2+d_i r}{m+(d_i+d_{i+1}-2m)r}
$$

3. For a triple $x$, take $l=\min x$, $u=\max x$, $r=(x-l)/(u-l)$, $m=\operatorname{median}(r)$, $a=m(1-m)^2/2$, $b=m^2(1-m)/2$. Define the inset secant $J_f$ by

$$
L=f(l+a(u-l)),\quad U=f(u-b(u-l)),\quad k=(U-L)/(1-a-b)
$$

$$
J_f(x)=C(L-ak)+r\left(C(U+bk)-C(L-ak)\right)
$$

Equal components give $f(l)$ after clipping. The plain version $J_f^0$ uses $a=b=0$. Several controls share the coordinate $t=J_T(x)$ and return through $J_{T^{-1}}$. This is an empirical scene-like coordinate for display RGB. It does not recover clipped sensor data.

## Light

### Exposure

[Exposure](exposure.py) and [the RGB wrapper](tone.py) use $d=-\log_2 t$. For $0<q\le2$ let $a=d/(2+q)$.

$$
F_q(d)=
\begin{cases}
\sum_{i=0}^{10} c_i(q){10\choose i}a^i(1-a)^{10-i} & d<2+q\\
d-q & d\ge2+q
\end{cases}
$$

$c_0=0$, $c_{10}=2$. The nine internal ordinates are cubic B-splines in EV with six interior knots. The polynomial is evaluated in $2a-1$ for numerical stability. Output is $2^{-F_q(d)}$ on the plain RGB extrema. Zero stays zero. Positive gain first uses $\min(q,\max(0,-1-\log_2\max_{\rm image}t))$ straight stops. Apply full two-stop shoulders until the remainder fits. For $q<0$, put $u=\min(-q,1)$ and invert $F_u$ at $d-q-u$. [tone.py](tone.py) also corrects the input toe below 0.0037 for positive EV. The exposure fit comes from neutral ramps, with no RAW camera profile in this transform.

### Contrast

Measure a pivot on the input before the light edits. [pivot](tone.py) interpolates the two scene endpoints at the RGB brightness fraction from $(0.30,0.59,0.11)$, with a low-end correction. For this meter $Y$, $z=-\log_2(Y+2^{-12})$. Take $a=Q_{0.00008}(z)$, $b=Q_{0.99991}(z\mid z\le11)$. On broad distributions

$$
g=\operatorname{clip}_{[0.45,5]}\left(0.4741+4\frac{\bar z-a}{b-a}\right)
$$

Blend the normalized term toward $0.37557\bar z$ between spans 0.5 and 0.125. Put $t=D(x)^{1/g}$, $e=\min(t,1-t)$. For $c>0$ use $y=t+0.76c\,e(2t-1)$. For $c<0$ use $y=e/(1+(2^c-1)(1-2e))$ and reflect $y$ about 0.5 when $t>0.5$. The transfer is $E(C(y)^g)$ inside $J$ on encoded ROMM.

### Whites and Blacks

[points.py](points.py) uses $y=(r+2g+b)/4$ in the shared scene coordinate. Polynomials below use ascending powers with the [endpoint coefficients](coefficients/points.json). Every strength $s$ in this section is an absolute magnitude.

- Positive Whites use $J_f^0$ with $f(x)=C(x+Gx^2/(1+x))$ and $G=2^{2m\,s^{\sqrt2}}-1$. The single number $m$ in stops depends on the entire image. [meter.py](meter.py) blends a sparse two-level estimator and a regularized 27-term regression on reduced luminance, peak channel statistics and histogram occupancy. This is the largest unresolved error. The response law can be much more accurate than the meter.
- Negative Whites multiply RGB by $1-y(1-y^2)s/(s+(1-s)\max(0.002,P(2s-1,2\sqrt y-1)))$.
- Positive Blacks multiply by $1+s(1-y)^2/(P(s)(1+8y)+9sy)$ on the plain extrema.
- Negative Blacks have $u=\max(0,(s-0.25)/0.75)$, $d=0.02s+u^2P(u)$, $z=C(\log_2(0.45/\max(0.001,0.49d,x))/8)$. The channel map is $C(x-(1-x)d\,C(1-zP(2s-1,2z-1)))$.

Each $P$ refers to its own array (`roll`, `lift`, `black` or `toe`). Apply Whites before Blacks and return through a single display transform.

### Highlights and Shadows

[light.py](light.py) estimates a **signed field** $D$ and a **scene-wide overlap** $k$. A fixed pair of one-dimensional curves cannot capture the spatial variation seen on the probes. Let $z=\log_2(Y(t)+2^{-12})$. On a guide with long edge at most 384, estimate the low, middle and high anchors and the fraction of pixels concentrated in two histogram bins. Compute local means and deviations at 1%, 3.9% and 10.8% of the guide's long edge. The guide is interpolated back onto the output. Let $r$ be the position relative to the middle anchor divided by the corresponding left or right span, clamped to $[-1,1]$.

$$
D=\operatorname{clip}_{[-8,8]}(\phi(z,\mu_i,\sigma_i,\mathrm{anchors})^\top w),\qquad
k=\operatorname{clip}_{[0,1.4]}(\psi(\mathrm{histogram},\mathrm{detail})^\top v)
$$

The exact basis is `terms` and `overlap_basis`. [fit_light.py](fit_light.py) separates these quantities using single, opposite and equal slider settings. For signed Highlights $h$ and Shadows $s$, set $H=h+o$, $S=s+o$ when $hs\ge0$, where $o=\operatorname{sign}(h)\min(|h|,|s|)$. For opposite signs the larger-magnitude slider gets $h+s$ and the smaller gets $(h+s)\min(|h|,|s|)/\max(|h|,|s|)$.

$$
A=h\max(D,0)+Hk(1+r),\qquad B=s\max(-D,0)+Sk(1-r)
$$

Multiply negative $A$ by $P(r)$ and positive $B$ by $P(-r)$ with $P(x)=1-0.5C(x)^4-0.075C(x)(1-C(x))$. The shift is their sum in stops, faded on nearly flat images and limited by a smooth white knee before [adjust](spatial.py). Overlap cancels for equal and opposite strengths. The field and anchors remain empirical and are sensitive to scene layout.

## Curves

### Parametric Curve

The repeated warp is $W_p(x)=x(1-p)/(x(1-p)+(1-x)p)$ with inverse $W_{1-p}$. A region first maps its split to 0.5, applies two updates $x\leftarrow x+x(1-x)(l_i+(r_i-l_i)x)$, then inverts the warp. For a signed control $a$ the left coefficients are

$$
L(a)=
\begin{cases}
(a(1.5+0.5a),0) & a\ge0\\
(a(2.7+1.62a),0) & -0.5\le a<0\\
(-0.945-u(0.12-0.02u),-u(3-2u)) & u=-a-0.5>0
\end{cases}
$$

The right coefficients are $-L(-a)$. [parametric](tone.py) decodes the split positions, applies shadows below the middle split and highlights above it, then darks and lights over the full range. It uses the same encoded secant as contrast.

### Point Curve

Normalize XMP coordinates by 255. Each channel has a natural cubic spline $P$ with $P''=0$ at the first and last point and flat extension outside the authored domain. For the master spline, $z=E(x)$, $w=(0.30,0.59,0.11)$, $c=w\cdot P(z)$ and $r=z-w\cdot z$. Choose the largest $\alpha\in[0,1]$ for which $c+\alpha r$ is in gamut. `CurveRefineSaturation` blends this result toward $J_P(z)$. Apply the separate channel curves next, then decode. [point_curve](tone.py) rejects unordered inputs.

## Color

### White balance and RGB Calibration

[balance.py](balance.py) models incremental temperature $t$ and tint $v$ on a bitmap. The locus $(u_0,v_0,\theta)$ is a degree-seven vector polynomial in $t$ from [the WB fit](fit_balance.py). For the CIE 1960 coordinates

$$
q=0.025v(1+|v|),\quad \delta=q-1.28q^2,\quad
(u',v')=(u_0,v_0)+\delta(-\sin\theta,\cos\theta).
$$

Take the implied white point $(1.5u'/v',1,\max(0,(4-u'-10v')/(2v')))$ in XYZ. Let $B$ be the row-normalized Bradford transform from ROMM, $w$ the ROMM white point normalized to peak one with a 0.001 floor, and $c$ the cone response to the **unnormalized** white with a 0.1 floor. The adaptation is

$$
A=B^{-1}\operatorname{diag}(\max(B^{-1}c)/c)B\operatorname{diag}(\min(1,16w)).
$$

With $a=\max(1/16,\min w)$ and gains $g=C(a/w)$, set $z=g\,t_{\rm scene}$. [recover](balance.py) raises weaker channels toward stronger neighbors by $C((t_{\rm scene}-0.25)/0.75)^2$ times the positive gap, fading influence when gains tie. Apply $a\,S H A\operatorname{diag}(1/g)$, clip, and reuse the exposure shoulder with $-\log_2 a$ stops. These are relative RGB adjustments. Camera-native Kelvin and tint stay with the RAW decoder.

For primary $i$, $j=i\pm1\bmod 3$. Begin with identity $H,S$. For each neighbor add $\pm0.0033\,\mathrm{Hue}_i$ to $H_{ji}$ and subtract it from $H_{jj}$. Subtract $0.004\,\mathrm{Saturation}_i$ from $S_{ji}$ and add it to $S_{jj}$. Use the authored slider numbers here. [Calibration](tone.py) with neutral balance is $C(SH\,t_{\rm scene})$. `ShadowTint` is treated as inert on developed RGB only, consistent with the tiny response in the measured controls.

### Saturation

In the shared scene coordinate, $Y=(0.2880402,0.7118741,0.0000857)\cdot x$ and $x'=C(x+s(x-Y))$. [intensity.py](intensity.py) applies this before mixer luminance.

### Vibrance

Let $m,v$ be the low and high inset samples of the hue line and $h$ the hexcone hue in sectors of 60 degrees. Write $s=(v-m)/v$, $d=1-C(1-16v)^2$, $z=s(1-s)$, slider $a$. Define $\Delta v=a v(1-v)z(2-z)d$. For $a\le0$ use

$$
v'=v+\Delta v,\quad s'=s(1+a/4)\left(1+a-a\,s(1+s)d/2\right).
$$

For $a>0$ wrap $h$ to $[-1,5)$ and put $p=C(\min(h+1,4(0.75-h)))(1-s^2)$, $b=1-(1-a)p$. Then

$$
v'=v+b\Delta v/4,\quad
s'=\frac{s}{1-(5/6)a(1-s)(1-v(1-s))d(1-17p/35)b}.
$$

Use $m'=v'(1-s')$. This warm-hue protection has no face or object detection.

### Color Mixer

[mixer.py](mixer.py) uses periodic cubic Hermite interpolation in hue with centers at 0, 30, 55, 95, 160, 230, 275 and 330 degrees. Tangents vanish at extrema and are bounded by three times the smaller adjacent absolute slope. Scale hue turns by the larger of 0.5 sectors or 90% of the gap in the turn direction.

Apply the luminance correction $x\leftarrow x+kx(1-x)$ twice to both inset samples with $k=L(1-(1-(v-m))^8)$. Then apply Vibrance. Given mixer saturation $a$, let $p=\min(a,0)(v-m)/2$ and $q=(5/6)\max(a,0)(1-s)(1-m)d$. Set $(m',v')=(v(1-s/(1-q))-p,v+p)$. Rotate hue by the interpolated turn, undo the inset using the new hue, then clip the two extrapolated extrema. Saturation, mixer luminance, Vibrance and mixer saturation/hue do not generally commute.

### Color Grading

[grading.py](grading.py) operates on linear display ROMM after the point curve. With balance $a$ and blending $b$, define $p=D(0.5-0.4a)$, $z=W_p(x)$, $w=4z(1-z)$, $u=3b/(7-4b)$. Freeze three weights before changing luminance.

$$
M=w(u+(1-u)w),\quad
S=u+(1-u)(1-w^2)[z<1/2],\quad
H=u+(1-u)(1-w^2)[z>1/2]
$$

The end zones add $S s z(1-z)^2-H h(1-z)z^2$ using first luminance and then chromatic wheel vectors. `tint` derives them from hue minus its luminance and bounds all channels by one common offset. Positive shadow and negative highlight luminance also change the encoded toe. Midtone and global wheels use the displacement $2c z(1-z)/(1+c(2z-1))$, with $c=0.24$ times signed luminance or $0.28$ times signed hue vector and saturation. The midtone adds this weighted by $M$, while global operates after $W_{1-p}$.

## Spatial controls

These operators take observations at several scales. Their expressions contain fitted basis expansions. A scalar per-channel transfer alone would discard the surrounding image.

### Texture

In [texture.py](texture.py), $z=\log_2(t+0.01)$. Form four difference bands $b_i=G_{i-1}z-G_i z$ at 1, 3, 7, 14 pixels with the identity as $G_0$. For each band compute the covariance $\Sigma_i=G_i(zz^\top)-(G_i z)(G_i z)^\top$ and residual $d_i=z-G_i z$. Twenty terms per band include attenuated residuals and $(I+k\Sigma_i)^{-1}b_i$, evaluated using cofactors. For slider $s$

$$
t'=C\left(2^{z+g(s)\sum_i w_i^\top\phi(b_i,d_i,\Sigma_i)}-0.01\right).
$$

$g(s)=(e^{-1.11s}-1)/(e^{-1.11}-1)$ for positive strengths. For negative strengths use $-0.865(e^{0.867s}-1)/(e^{-0.867}-1)$. Pixel radii refer to the measured resolution.

### Clarity

With $a$ the absolute slider magnitude, [clarity.py](clarity.py) uses two different models.

- Enhancement predicts an EV shift $a\,\operatorname{clip}_{[-6,4]}(\phi^\top w)$ from log luminance, the light anchors and five neighborhoods. The finest uses a 1.35-pixel blur on a guide up to 1024 pixels. The remaining radii are 0.9%, 2.2%, 5.9% and 16.5% of a guide up to 384 pixels.
- Softening uses $Y=(r+2g+b)/4$, $z=\sqrt{Y}$, the differences between $z,Gz,\sqrt{GY},(G(Y^2))^{1/4}$ and a dark gate. Let $F$ be the fitted projection of these terms. With $p=a(1.39259-0.43703a+0.04444a^2)$ the gain is $(1+p\,\operatorname{clip}_{[-0.8,1.5]}(F/\max(z,0.01)))^2$.

### Dehaze

[dehaze.py](dehaze.py) estimates airlight $A$ on a guide up to 1024 pixels. Select the top 0.1% of 5×5 neighborhood dark-channel minima and take the lower quartile of each RGB channel, with a safeguard for a tied floor. A guided regression with three scales predicts veil $a\in[0,0.81]$. Relative strength $s$ is nonnegative here.

$$
t_{\rm remove}=C(t+s\frac{a}{1-a}(t-A)),\quad
b=t+(1-(1-a)^5)(A-t)
$$

Adding haze uses $C((t+\epsilon)^{1-s}(b+\epsilon)^s-\epsilon)$ with $\epsilon=2^{-20}$. The two projections have separate weights. The additive veil is bounded by the removal estimate. This does not recover physical scene depth.

### Post-crop Vignette

[vignette.py](vignette.py) works in the output frame. For nonnegative roundness $r$, normalized pixel-center distances $u,v$ from the center and aspect ratio $w/h$, let $k=(w/h)^{2r}$ and $t=(ku^2+v^2)/(1+k)$. At negative roundness use squared proximity to the nearest horizontal and vertical sides with corner radius $\max(w,h)(1+0.9r)/2$, capped by each half-side.

Let $m$ be midpoint minus 0.5 and $f$ feather. The pivot is $(\sqrt{0.5}+0.45478m+0.12994m^2)^2$. Apply $W_p(t)$, then the symmetric power curve $0.5(2x)^q$ on the low half and its reflection on the upper half, $q=((8+4f)/(1+11f))^2$. This gives the mask $z$.

Positive amount $a$ moves toward white by $D(a)D(z)$. Negative amount multiplies by $1-(1-D(1+a))(1-D(1-z))$. Outside Paint Overlay the latter gain is blended toward $1/(1+(2^{-5a}-1)t^{1+4(m+0.5)})$ by $D(f)$ and toward one by the highlight recovery. Styles 1 and 2 share the scene transform in this model. The probes did not resolve a reliable difference between them. Style 3 works on display RGB.

### Grain

[grain.py](grain.py) mixes independent normal fields $\xi,\eta$ with roughness $r$. Let $x=\max(-0.36,(\mathrm{diagonal}/600-1)\,\mathrm{size}/100)$, with Gaussian widths $a_i+b_ix+c_ix/(x+1.5)$ and amplitudes $A,B$ from exponentiated polynomials in $x/(x+1.5)$ with a cap on $x$.

$$
n=(1-r)A\frac{(G_1-G_2)*\xi}{\|G_1-G_2\|_2}
+rB\frac{G_3*\eta}{\|G_3\|_2}
$$

Add $s\,n\,C(20\min(z,1-z))$ to encoded $z$, clip and decode. Size above 25 can soften the image before adding grain. Evaluate the noise by contrast, spatial correlation and detail loss. The Adobe random sequence is unknown.

## Optional RAW base

[raw_base.py](raw_base.py) accepts already decoded linear scene values. For a channel endpoint $x$ and a combined EV field $e$, normalize $\log_2(\max(x,10^{-20}))+e$ into $[0,1]$ on the profile domain. Let $L=100\,T_{\rm profile}(u)$ with a distinct monotone rational-quadratic function per profile.

$$
Y=\begin{cases}L/903.296296 & L\le8\\ ((L+16)/116)^3 & L>8\end{cases}
$$

Use $J^0$ over ROMM and return to P3. The [fit](fit_raw.py) distills both 59-entry curves of the separate ProRAW experiment into eight spans over $[-12,1.75]$ for default and six over $[-8.25,2.5]$ for Apple. Its existing RAW exposure and spatial light policy are held fixed. No sensor reconstruction, automatic white balance, demosaicing or decoder tone mapping was derived here.

### Existing joint RAW response

For clarity the EV term above includes a separate calculation already present in the ProRAW experiment at `9af83ff`. It is **not** the bitmap field. At normalized settings $h,s$, define $o=\max(0,\min(-h,s))$ and $a=(h+0.15o,s-0.085o)$. Obtain a histogram of 128 bins from $\log_2(\operatorname{clip}_{[2^{-12},2]}(Y_{\rm P3}))$ on a guide up to 384 pixels.

A 14-element vector $v$ contains a constant, brightness, contrast, mean linear light in stops, four soft range fractions, five means of percentile bands relative to the mean and a local contrast coordinate. The percentile bands span 0–7%, 15–35%, 40–60%, 65–85% and 93–100%. Write $W_i$ for each of the 12 existing two-output coefficient matrices. The last coordinate is $j/4$ for $j=-13,\ldots,13$.

$$
r_{ij}=\operatorname{clip}_{[0,8]}(W_i v_j)\cdot a,\quad
b_{ij}=i\delta+r_{ij},\quad
g_{ij}=\tfrac12\left(\max_{k\le i} b_{kj}+\min_{k\ge i} b_{kj}\right)-i\delta
$$

Here $\delta=(0.98-\max_i\sum_c\max(0,W_{i,c,13}a_c)/4)\,13.5/11$ uses zero-based indices. The projection leaves an ordered row unchanged. The small 12×27 field is calculated per image. It is an evaluation cache for this regression. The response matrices remain part of the calibration.

The existing six-band bilateral approximation supplies local log brightness $B$ and a wider Gaussian supplies surround $U$. With mean log brightness $\mu$, bilinearly interpolate $g$ at column $(B-0.75(\mu+6)+12)11/13.5$ and signed row $U-B$, clamped to the grid. Add this correction in stops to the requested exposure **before** evaluating the base curve. In these trials no custom `linearSpaceFilter` was supplied. The configured decoder's unboosted output remains upstream of this calculation.
