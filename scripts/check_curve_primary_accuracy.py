#!/usr/bin/env python3
"""Render or audit the frozen Lightroom curve and primary comparisons."""

import argparse
import json
from pathlib import Path
import subprocess

import response_accuracy
from curve_primary_plan import EDITION, PRIMARIES, REGIONS, SPLITS

ROOT = Path(__file__).resolve().parents[1]
METRICS = response_accuracy.METRICS
RECIPES = {
  'parametric-curve': ('curve',), 'color-calibration': ('color',),
  'shadow-tint': ('color',), 'primaries-and-curve': ('color', 'curve'),
}
SIZES = {
  'calibration': {'parametric-curve': 140, 'color-calibration': 38, 'shadow-tint': 4},
  'validation': {'parametric-curve': 32, 'color-calibration': 20, 'primaries-and-curve': 3, 'shadow-tint': 2},
  'historical': {'parametric-curve': 9, 'color-calibration': 13, 'shadow-tint': 2},
}


def family(parameters):
  keys = set(parameters)
  primary = keys.intersection(PRIMARIES + ('ShadowTint',))
  curve = keys.intersection(REGIONS + SPLITS)
  if not keys or keys != primary | curve:
    return None
  if keys == {'ShadowTint'}:
    return 'shadow-tint'
  if primary and curve:
    return 'primaries-and-curve'
  return 'parametric-curve' if curve else 'color-calibration'


def read_study(edition, role):
  return response_accuracy.read_study(edition, role, family)


def check(rows, expected, group):
  recipes = {recipe: f'{EDITION}-{recipe}-v1' for recipe in RECIPES[group]}
  return response_accuracy.check(rows, expected, group, recipes, max_mae=0.0005, max_p99=0.002,
                                 diagnostic=group == 'shadow-tint')


def comparisons(directory, renderer=None):
  if renderer:
    directory.mkdir(parents=True, exist_ok=False)
  report = {}
  for split, sizes in SIZES.items():
    historical = split == 'historical'
    edition = 'gk3-sdr' if historical else EDITION
    role = 'validation' if historical else split
    expected = read_study(edition, role)
    if {k: len(v) for k, v in expected.items()} != sizes:
      raise ValueError(f'{edition} {role}: unexpected case selection')
    for group in sizes:
      name = f'{split}-{group}'
      path = directory / (name + '.json')
      if renderer:
        extra = ['--study', edition] if historical else []
        subprocess.run([renderer, ROOT, path, role, group, '0.75', *extra], check=True, stdout=subprocess.DEVNULL)
      summary = check(json.loads(path.read_text()), expected[group], group)
      print(f"{name} ({summary['count']})  {summary['standard']['responseMAE']:.7f} → {summary['grading']['responseMAE']:.7f}")
      report[name] = dict(study=edition, role=role, **summary)
  return report


if __name__ == '__main__':
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('directory', type=Path, help='Existing results, or a new directory with --renderer')
  parser.add_argument('--renderer', type=Path, help='Path to grading-compare to run the ten comparisons')
  parser.add_argument('--report', type=Path, help='New file for aggregate errors')
  args = parser.parse_args()
  results = comparisons(args.directory, args.renderer)
  if args.report:
    with args.report.open('x') as output:
      json.dump(results, output, sort_keys=True, indent=2)
      output.write('\n')
