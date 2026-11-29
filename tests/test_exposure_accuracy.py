import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('accuracy', ROOT / 'scripts/check-exposure-accuracy.py')
ACCURACY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ACCURACY)


class ExposureAccuracyTests(unittest.TestCase):

  def setUp(self):
    report = json.loads((ROOT / 'docs/calibration/exposure-v3-results.json').read_text())
    self.rows = [row for row in report['after'] if set(row['parameters']) == {'Exposure2012'}]

  def check(self):
    with tempfile.TemporaryDirectory() as directory:
      path = Path(directory) / 'measurements.json'
      path.write_text(json.dumps(self.rows))
      ACCURACY.check([path])

  def test_frozen_replay_passes(self):
    self.check()

  def test_missing_case_is_not_a_better_score(self):
    self.rows.pop()
    with self.assertRaises(AssertionError):
      self.check()

  def test_regression_fails(self):
    self.rows[1]['responseMAE'] = 0.5
    with self.assertRaises(AssertionError):
      self.check()

  def test_nonfinite_error_fails(self):
    self.rows[1]['absoluteMAE'] = float('nan')
    with self.assertRaises(AssertionError):
      self.check()

  def test_changed_neutral_fails(self):
    self.rows[1]['neutralReferenceSHA256'] = 'changed'
    with self.assertRaises(AssertionError):
      self.check()

  def test_changed_role_fails(self):
    self.rows[1]['role'] = 'validation'
    with self.assertRaises(AssertionError):
      self.check()


if __name__ == '__main__':
  unittest.main()
