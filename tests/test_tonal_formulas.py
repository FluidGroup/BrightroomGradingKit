import importlib.util
import json
from pathlib import Path
import runpy
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('tonal', ROOT / 'scripts/tonal-formulas.py')
TONAL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TONAL)


class TonalFormulaTests(unittest.TestCase):

  @classmethod
  def setUpClass(cls):
    cls.models = json.loads((ROOT / 'docs/calibration/tonal-formula-models.json').read_text())['selected']

  def test_zero_amount_is_identity(self):
    rgb = np.random.default_rng(42).uniform(0, 1, (256, 3))
    for model in self.models.values():
      np.testing.assert_allclose(TONAL.predict(rgb, 0, model), rgb, atol=1e-12)

  def test_gray_curves_are_monotone_between_strengths(self):
    ramp = np.linspace(0, 1, 4097)
    for model in self.models.values():
      for s in np.linspace(0, 1, 101):
        result = TONAL.curve(ramp, float(s), model)
        self.assertGreaterEqual(float(np.diff(result).min()), -1e-10)
        np.testing.assert_allclose(result[[0, -1]], [0, 1], atol=1e-12)

  def test_color_correction_vanishes_on_gray(self):
    x = np.linspace(0, 1, 101)
    np.testing.assert_array_equal(TONAL.color_basis(x, x, .63, 2), 0)

  def test_formula_output_is_finite_in_sdr(self):
    rgb = np.random.default_rng(42).uniform(0, 1, (1024, 3))
    for model in self.models.values():
      for s in [.01, .37, .63, 1]:
        self.assertTrue(np.isfinite(TONAL.predict(rgb, s, model)).all())

  def test_gray_axis_remains_approximately_achromatic(self):
    rgb = np.repeat(np.linspace(0, 1, 257)[:, None], 3, axis=1)
    for model in self.models.values():
      self.assertLess(np.ptp(TONAL.predict(rgb, .63, model), axis=1).max(), 1e-6)

  def test_metrics_separate_neutral_response(self):
    x = np.zeros((3, 3))
    result = TONAL.metrics(x + .1, x, x + .2, x + .1)
    self.assertAlmostEqual(result['absoluteMAE'], .1)
    self.assertAlmostEqual(result['responseMAE'], 0)

  def test_nonfinite_output_is_rejected(self):
    x = np.zeros((3, 3))
    with self.assertRaises(ValueError):
      TONAL.metrics(x + np.nan, x, x, x)

  def test_validation_cannot_be_fitted_by_renaming_file(self):
    with tempfile.TemporaryDirectory() as directory:
      root = Path(directory)
      (root / 'blacks-calibration.json').write_text(json.dumps([{'role': 'validation'}]))
      with self.assertRaisesRegex(ValueError, 'only calibration'):
        TONAL.fit(root)

  def test_duplicate_cases_are_rejected(self):
    with tempfile.TemporaryDirectory() as directory:
      root = Path(directory)
      row = dict(id='duplicate', role='calibration', implementation='grading-shoulder-0.75')
      (root / 'blacks-calibration.json').write_text(json.dumps([row, row]))
      with self.assertRaisesRegex(ValueError, 'duplicate'):
        TONAL.load(root, 'blacks', 'calibration')

  def test_validation_model_is_rejected(self):
    with tempfile.TemporaryDirectory() as directory:
      root = Path(directory)
      path = root / 'model.json'
      path.write_text(json.dumps({'role': 'validation'}))
      with self.assertRaisesRegex(ValueError, 'calibration-fitted'):
        TONAL.evaluate(root, path)

  def test_evidence_is_not_overwritten(self):
    with tempfile.TemporaryDirectory() as directory:
      path = Path(directory) / 'evidence.json'
      TONAL.write_new(path, {'first': True})
      with self.assertRaises(FileExistsError):
        TONAL.write_new(path, {'second': True})


class NegativeBlacksFoldTests(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.fold = runpy.run_path(str(ROOT / 'scripts/negative-blacks-folds.py'))

  def test_holdout_excludes_every_background_at_the_same_strength(self):
    cases = [(dict(id=str(i), role='calibration', parameters={'Blacks2012': p}),)
      for i, p in enumerate([-25, -50, -50, -50, -75, -100])]
    train, held = self.fold['split'](cases, 50)
    self.assertEqual(train, [cases[i] for i in (0, 4, 5)])
    self.assertEqual(held, cases[1:4])
    for change in [dict(role='validation'), dict(parameters={'Blacks2012': -37}),
        dict(parameters={'Blacks2012': -50, 'Whites2012': 1})]:
      with self.assertRaises(ValueError):
        self.fold['split']([({**cases[1][0], **change},)], 50)

  def test_linear_and_quadratic_weights_recover_polynomials(self):
    for count in [2, 3]:
      for at in [25, 50, 75, 100]:
        knots = sorted({0, 25, 50, 75, 100}-{at})
        w = self.fold['weights'](knots, at, count)
        self.assertNotIn(at, w)
        for d in range(count):
          self.assertAlmostEqual(sum(v*k**d for k, v in w.items()), at**d)

  def test_strength_warp_preserves_both_knots_and_identity_warp(self):
    pw = self.fold['power_weights']
    self.assertEqual(pw([50, 100], 50, 2.3), {50: 1, 100: 0})
    self.assertEqual(pw([50, 100], 100, 2.3), {50: 0, 100: 1})
    self.assertEqual(pw([50, 100], 75, 1), {50: .5, 100: .5})

  def test_toe_clips_at_encoded_black_point_and_preserves_white(self):
    x = np.linspace(0, 1, 4097)
    y = self.fold['toe'](x, [.125, .4, 2.5])
    self.assertTrue(np.all(y[x <= .125**2] == 0))
    self.assertTrue(np.all(np.diff(y) >= 0))
    self.assertEqual(y[-1], 1)


if __name__ == '__main__':
  unittest.main()
