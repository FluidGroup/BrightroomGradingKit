"""Self-contained checks. Neither Lightroom nor a study cache is needed."""

import unittest
import warnings

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

from balance import recover
from common import chord, p3, romm
from exposure import gain, stops
from formula import BASIC, MIXER, PARAMETRIC, PRIMARY, apply
from light import combine, protect
from mixer import CENTERS, amounts
from points import black_depth, drop, lift, parameters, raise_white, roll
from prepared import prepare_pass
from raw_base import develop, lightness, models
from scene import Scene
from spatial import guide
from tone import contrast, pivot


class Curves(unittest.TestCase):
    def test_primaries_and_chord(self):
        x = np.random.default_rng(721).uniform(-0.2, 1.2, (20, 10, 3))
        assert_allclose(p3(romm(x)), x, atol=1e-14)
        assert_allclose(chord(x, lambda t: t, clip=False), x, atol=1e-14)
        assert_array_equal(chord(np.ones((1, 3)), lambda t: t), np.ones((1, 3)))
        a = np.array([0.05, 0.32, 0.91])
        b = chord(a, lambda t: t * t)
        self.assertAlmostEqual((a[1] - a[0]) / (a[2] - a[0]), (b[1] - b[0]) / (b[2] - b[0]))

    def test_monotone_scene_and_inverse(self):
        curve = Scene()
        for dtype, e in ((np.float32, 5e-6), (np.float64, 2e-12)):
            x = np.linspace(0, 1, 65537, dtype=dtype)
            z = curve(x)
            self.assertGreater(np.diff(z).min(), 0)
            assert_allclose(curve.display(z), x, atol=e, rtol=0)
            assert_allclose(curve(curve.display(x)), x, atol=e, rtol=0)
        self.assertEqual(curve(0), 0)
        self.assertEqual(curve(1), 1)
        for d in ([0, 1], [1], [-1, 1], [1, np.inf]):
            with self.assertRaises(ValueError):
                Scene({"x": [0, 1], "y": [0, 1], "slope": d})

    def test_exposure(self):
        q = np.linspace(0, 1, 2001)
        for dtype in (np.float32, np.float64):
            rows = np.stack([gain(q.astype(dtype), e) for e in np.linspace(-5, 5, 201)])
            self.assertGreaterEqual(np.min(np.diff(rows, axis=0)), -2e-7)
            self.assertGreaterEqual(np.min(np.diff(rows, axis=1)), -2e-7)
            self.assertTrue((rows[:, 0] == 0).all())
        for e in [0.01, 0.10, 0.55, 0.93, 1]:
            d = q * 6.0
            assert_allclose(stops(stops(d, e), -e), d, atol=1e-7, rtol=0)
        assert_allclose(gain(q, 3.8), gain(gain(q, 2.0), 1.8), atol=1e-12)
        assert_allclose(gain(q / 32, 2), q / 8, atol=1e-12)

    def test_black_and_white_monotonicity_on_gray(self):
        p = parameters()
        q = np.linspace(0, 1, 2049)
        for fn, sign in [
            (lambda s: raise_white(q, 2 ** (4 * s ** np.sqrt(2)) - 1), 1),
            (lambda s: q * (1 + roll(q, s, p["roll"])), -1),
            (lambda s: q * (1 + lift(q, s, p["lift"])), 1),
            (lambda s: drop(q, s, p), -1),
        ]:
            a = np.stack([fn(s) for s in np.linspace(0, 1, 101)])
            self.assertGreaterEqual(np.min(sign * np.diff(a, axis=0)), -1e-9)
            self.assertGreaterEqual(np.min(np.diff(a, axis=1)), -1e-9)
            self.assertTrue(np.all(a[:, 0] == 0) and np.all(a[:, -1] == 1))
        self.assertEqual(black_depth(0, p["black"]), 0)

    def test_extreme_contrast_on_unequal_inputs(self):
        ramp = np.repeat(np.linspace(0, 1, 1024)[:, None], 3, axis=1)
        for exponent in (0.45, 1, 2.5, 5):
            for s in (-100, -45, 45, 100):
                y = contrast(ramp, s, exponent)
                self.assertGreaterEqual(float(np.diff(y, axis=0).min()), -1e-8)

    def test_periodic_hue(self):
        p = {
            "HueAdjustmentRed": -70,
            "SaturationAdjustmentBlue": 80,
            "LuminanceAdjustmentMagenta": -48,
            "HueAdjustmentOrange": 56,
        }
        for h in CENTERS:
            u = np.array([h - 1e-7, h, h + 1e-7])
            vals = np.array(amounts(u, p))
            self.assertLess(abs(np.diff(vals, axis=1)).max(), 1e-6)
            assert_allclose(np.array(amounts(u + 6, p)), vals, atol=1e-12)

    def test_balance_ties(self):
        x = np.random.default_rng(7).uniform(0, 1, (8, 8, 3))
        assert_array_equal(recover(x, np.ones(3)), x)
        for g in [[0.7, 1, 1], [0.7, 0.7, 1], [1, 1, 1]]:
            a, b = (recover(x, g + s * np.array([1e-9, -1e-9, 0])) for s in (-1, 1))
            assert_allclose(a, b, atol=1e-6)

    def test_highlight_shadow_superposition(self):
        d = np.linspace(-2, 2, 301)
        r = np.clip(d / 2.0, -1.0, 1.0)
        assert_allclose(combine(-1, 1, d, 0.5, r), -d * protect(np.sign(d) * r))
        for h, s in [(0, 0), (0.5, 0.25), (-0.3, -0.7), (-0.55, 0.55), (0.25, -0.66)]:
            ev = combine(h, s, d, 0.3, r)
            assert_allclose(0.5 * ev, combine(h * 0.5, s * 0.5, d, 0.3, r))
            assert_allclose(ev, combine(h + 1e-8, s, d, 0.3, r), atol=1e-7)

    def test_raw_profiles(self):
        x = np.linspace(-15, 5, 50001)
        for model in models().values():
            l = lightness(x, model)
            self.assertGreaterEqual(np.diff(l).min(), -1e-10)
            assert_allclose(l[[0, -1]], [0, 100], atol=1e-10)
        x = np.broadcast_to(np.exp2(np.arange(-12.0, 4.0))[:, None, None], (16, 2, 3))
        for apple in (False, True):
            z = develop(x, 0, apple_embedded=apple)
            self.assertTrue(np.isfinite(z).all())
            assert_allclose(z[0], 0, atol=1e-8)
            assert_allclose(z[-1], 1, atol=1e-8)
            assert_allclose(develop(x, 1, apple_embedded=apple), develop(2 * x, 0, apple_embedded=apple))
            assert_allclose(develop(x, np.zeros(x.shape[:2]), apple_embedded=apple), z)


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rgb = np.random.default_rng(340).uniform(-0.25, 1.4, (47, 61, 3)).astype(np.float32)

    def test_exact_neutral(self):
        p = {k: 0 for k in BASIC | PRIMARY | PARAMETRIC | MIXER}
        p.update(
            ShadowTint=100,
            WhiteBalance="Custom",
            Vibrance=0,
            Saturation=0,
            GrainAmount=0,
            GrainSize=87,
            ColorGradeMidtoneHue=125,
            SplitToningBalance=55,
            Clarity2012=0,
            Texture=0,
            Dehaze=0,
            PostCropVignetteAmount=0,
            ToneCurvePV2012=["0,0", "12, 12", "255, 255"],
            ToneCurveName2012="Custom",
        )
        self.assertIs(apply(self.rgb, p), self.rgb)
        self.assertIs(apply(self.rgb, {}), self.rgb)

    def test_malformed_input(self):
        for p in [
            {"Unsupported": 0},
            {"Exposure2012": 5.01},
            {"WhiteBalance": "As Shot"},
            {"Contrast2012": True},
            {"Blacks2012": np.nan},
            {"GrainAmount": -1},
            {"PostCropVignetteStyle": 3, "PostCropVignetteHighlightContrast": 35},
            {"ToneCurvePV2012": []},
            {"ToneCurvePV2012": ["0,1", "2,1", "2,2"]},
            {"ToneCurvePV2012": ["0,0", "255,nan"]},
            {"ToneCurvePV2012Red": ["1,2", "256,3"]},
            {"ParametricMidtoneSplit": 75},
            {"CurveRefineSaturation": 10},
            {"IncrementalTemperature": 1j},
            {"Shadows2012": float("inf")},
        ]:
            with self.subTest(parameters=p), self.assertRaises(ValueError):
                apply(self.rgb, p)
        for pixels in [
            np.zeros((1, 2, 4)),
            np.zeros((1, 0, 3)),
            np.zeros((2, 2, 3), dtype="uint8"),
            np.full((1, 1, 3), np.nan),
        ]:
            with self.assertRaises(ValueError):
                apply(pixels, {})

    def test_neutral_limit_for_extended_values(self):
        for key in [
            "IncrementalTemperature",
            "IncrementalTint",
            "Blacks2012",
            "Whites2012",
            "Vibrance",
            "Saturation",
            "RedHue",
            "LuminanceAdjustmentBlue",
            "Highlights2012",
            "Shadows2012",
            "Texture",
            "Dehaze",
            "Clarity2012",
            "GrainAmount",
            "PostCropVignetteAmount",
            "Exposure2012",
            "ColorGradeGlobalSat",
        ]:
            with self.subTest(key=key):
                assert_allclose(apply(self.rgb, {key: 1e-7}), self.rgb, atol=1e-5, rtol=0)

    def test_uniforms_depend_on_input_only_for_metered_passes(self):
        bright = self.rgb
        dim = np.full_like(self.rgb, 0.002)
        for edit, metered in [
            ({"Exposure2012": 2.2}, True),
            ({"Exposure2012": -1.3}, False),
            ({"Contrast2012": 30}, True),
            ({"IncrementalTint": 15, "IncrementalTemperature": -35}, False),
            ({"PostCropVignetteAmount": -80}, False),
            ({"ParametricLights": 30}, False),
        ]:
            with self.subTest(edit=edit):
                a = prepare_pass(bright, edit)
                b = prepare_pass(dim, edit)
                self.assertEqual(a != b, metered)
                self.assertLessEqual(len(a["parameters"]), 8)
                self.assertTrue(all(len(v) == 4 for v in a["parameters"]))

    def test_combined_edit_does_not_mutate_input_or_depend_on_key_order(self):
        p = {
            "IncrementalTemperature": 20,
            "BlueHue": -25,
            "Exposure2012": 2.2,
            "Highlights2012": -45,
            "Shadows2012": 9,
            "Whites2012": 23,
            "Blacks2012": -2,
            "Contrast2012": 8,
            "Texture": 14,
            "Clarity2012": -25,
            "Dehaze": 23,
            "ParametricDarks": -30,
            "ToneCurvePV2012": ["0,0", "94,70", "255,255"],
            "Saturation": 5,
            "Vibrance": -17,
            "LuminanceAdjustmentBlue": -19,
            "HueAdjustmentBlue": 8,
            "ColorGradeGlobalHue": 44,
            "ColorGradeGlobalSat": 22,
            "PostCropVignetteAmount": -28,
            "GrainAmount": 20,
        }
        for dtype in (np.float32, np.float64):
            x = self.rgb.astype(dtype)
            x.setflags(write=False)
            a = apply(x, p)
            b = apply(x, dict(reversed(list(p.items()))))
            assert_array_equal(a, b)
            self.assertTrue(np.isfinite(a).all())
            self.assertEqual(a.shape, x.shape)
            self.assertGreater(np.mean(abs(a - x)), 0.01)

    def test_grain_reproducible(self):
        p = {"GrainAmount": 75, "GrainSize": 40, "GrainFrequency": 55}
        a = apply(self.rgb, p, seed=87)
        assert_array_equal(apply(self.rgb, p, seed=87), a)
        self.assertGreater(np.std(apply(self.rgb, p, seed=88) - a), 0.01)

    def test_degenerate_frames(self):
        p = {
            "Exposure2012": -0.5,
            "Shadows2012": 100,
            "Highlights2012": -100,
            "Contrast2012": 90,
            "Whites2012": 100,
            "Blacks2012": -75,
            "HueAdjustmentPurple": -75,
            "IncrementalTint": 42,
            "ColorGradeGlobalSat": 70,
            "Vibrance": -100,
            "RedSaturation": 40,
            "ParametricDarks": -60,
            "Saturation": -30,
            "ToneCurvePV2012": ["0,0", "128,166", "255,255"],
            "Texture": -60,
            "Clarity2012": 100,
            "Dehaze": -100,
            "GrainAmount": 30,
            "PostCropVignetteAmount": -75,
            "PostCropVignetteRoundness": -100,
        }
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            for h, w in [(1, 1), (1000, 1), (1, 1500), (5, 7)]:
                for value in [0.0, 0.5, 1.0]:
                    src = np.full((h, w, 3), value, np.float32)
                    src.setflags(write=False)
                    self.assertGreater(guide(src).size, 0)
                    self.assertTrue(np.isfinite(pivot(src)))
                    a = apply(src, p)
                    self.assertEqual(a.shape, src.shape)
                    self.assertTrue(np.isfinite(a).all())


if __name__ == "__main__":
    unittest.main()
