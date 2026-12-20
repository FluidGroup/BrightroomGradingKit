#!/usr/bin/env python3
"""Compare both signs of Contrast2012 against the three frozen chart studies."""

import argparse
import json
from pathlib import Path
import subprocess

import contrast_plan
import response_accuracy

SIZES = {
    contrast_plan.EDITION: {'calibration': 146, 'validation': 46},
    contrast_plan.METER: {'calibration': 82, 'validation': 24},
    'gk3-sdr': {'calibration': 17, 'validation': 6},
}


def family(parameters):
  # Mixed Light settings have their own ordering and are not single-control evidence.
  return 'contrast' if set(parameters) == {'Contrast2012'} else None


def check(rows, expected):
  return response_accuracy.check(rows, expected, 'contrast', {'contrast': 'gk5-contrast-v1'},
                                 max_mae=0.006, max_p99=0.016)


def comparisons(directory, renderer=None):
  if renderer:
    directory.mkdir(parents=True, exist_ok=False)
  report = {}
  for edition, roles in SIZES.items():
    for role, count in roles.items():
      expected = response_accuracy.read_study(edition, role, family)['contrast']
      if len(expected) != count:
        raise ValueError(f'{edition} {role}: unexpected case selection')
      name = f'{edition}-{role}'
      path = directory / (name + '.json')
      if renderer:
        extra = [] if edition == contrast_plan.EDITION else ['--study', edition]
        subprocess.run([renderer, response_accuracy.ROOT, path, role, 'contrast', '0.75', *extra],
                       check=True, stdout=subprocess.DEVNULL)
      summary = check(json.loads(path.read_text()), expected)
      print(f"{name} ({count})  {summary['standard']['responseMAE']:.7f} → {summary['grading']['responseMAE']:.7f}")
      report[name] = dict(study=edition, role=role, **summary)
  return report


if __name__ == '__main__':
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('directory', type=Path, help='Existing results or a new directory with --renderer')
  parser.add_argument('--renderer', type=Path, help='Path to grading-compare')
  parser.add_argument('--report', type=Path, help='New file for aggregate errors')
  args = parser.parse_args()
  results = comparisons(args.directory, args.renderer)
  if args.report:
    with args.report.open('x') as output:
      json.dump(results, output, sort_keys=True, indent=2)
      output.write('\n')
