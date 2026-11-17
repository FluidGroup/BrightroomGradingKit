import importlib.util
import json
from pathlib import Path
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


if __name__ == '__main__':
  unittest.main()
