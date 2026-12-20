"""Contrast replay must keep the capture roles, paired neutrals and recipe identity."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_contrast_accuracy as contrast
import response_accuracy


class ContrastAccuracyTests(unittest.TestCase):

  def test_all_single_control_cases_are_selected(self):
    self.assertIsNone(contrast.family({}))
    self.assertIsNone(contrast.family({'Contrast2012': -8, 'Exposure2012': 1}))
    for study, sizes in contrast.SIZES.items():
      for role, count in sizes.items():
        records = response_accuracy.read_study(study, role, contrast.family)
        self.assertEqual(len(records['contrast']), count)
        self.assertTrue(all(c['role'] == role for c in records['contrast'].values()))

  def test_wrong_parent_wrong_version_and_outliers_fail(self):
    cases = response_accuracy.read_study('gk5-contrast', 'validation', contrast.family)['contrast']
    key, case = next(iter(cases.items()))
    expected = {key: case}
    standard = dict(case, implementation='standard', **dict.fromkeys(response_accuracy.METRICS, 0.04))
    grading = dict(case, implementation='grading-contrast', configuration='calibration=gk5-contrast-v1;',
                   **dict.fromkeys(response_accuracy.METRICS, 0.0001))
    self.assertEqual(contrast.check([standard, grading], expected)['count'], 1)
    for change in [dict(parentID='different'), dict(configuration='calibration=other;'),
                   dict(responseP99=0.02), dict(responseMAE=float('nan')), dict(absoluteMAE=0.008)]:
      with self.subTest(change=change), self.assertRaises(ValueError):
        contrast.check([standard, dict(grading, **change)], expected)


if __name__ == '__main__':
  unittest.main()
