"""The accuracy check must reject incomplete or mismatched Lightroom measurements."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_curve_primary_accuracy as accuracy


class CurvePrimaryAccuracyTests(unittest.TestCase):
  def setUp(self):
    self.group = 'primaries-and-curve'
    cases = accuracy.read_study(accuracy.EDITION, 'validation')[self.group]
    key, case = next(iter(cases.items()))
    self.expected = {key: case}
    self.standard = dict(case, implementation='standard', **dict.fromkeys(accuracy.METRICS, 0.04))
    revisions = ''.join(f'calibration={accuracy.EDITION}-{name}-v1;' for name in ('color', 'curve'))
    self.grading = dict(case, implementation='grading-' + self.group, configuration=revisions,
                        **dict.fromkeys(accuracy.METRICS, 0.0001))

  def check(self, *rows):
    return accuracy.check(rows, self.expected, self.group)

  def test_composite_uses_both_recipes_and_only_known_controls(self):
    self.assertEqual(self.check(self.grading, self.standard)['count'], 1)
    self.assertIsNone(accuracy.family({'RedHue': 3, 'Exposure2012': 1}))
    self.assertEqual(accuracy.family({'ShadowTint': 5}), 'shadow-tint')
    self.assertEqual(accuracy.family({'ShadowTint': 5, 'BlueHue': 7}), 'color-calibration')
    with self.assertRaisesRegex(ValueError, 'wrong curve'):
      self.check(self.standard, dict(self.grading, configuration=f'calibration={accuracy.EDITION}-color-v1;'))

  def test_missing_repeated_and_mismatched_measurements_fail(self):
    with self.assertRaisesRegex(ValueError, 'missing measurement'):
      self.check(self.grading)
    with self.assertRaisesRegex(ValueError, 'repeated'):
      self.check(self.standard, self.grading, self.grading)
    for field in ('neutralReferenceSHA256', 'inputSHA256', 'parameters', 'role', 'outputSettingsSHA256'):
      with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
        self.check(self.standard, dict(self.grading, **{field: None}))

  def test_every_edited_case_must_improve_and_stay_in_bounds(self):
    for error in [float('nan'), -0.01, 0.0006, 0.1]:
      with self.subTest(error=error), self.assertRaises(ValueError):
        self.check(self.standard, dict(self.grading, responseMAE=error))
    with self.assertRaisesRegex(ValueError, 'regression'):
      self.check(self.standard, dict(self.grading, responseP99=0.003))


if __name__ == '__main__':
  unittest.main()
