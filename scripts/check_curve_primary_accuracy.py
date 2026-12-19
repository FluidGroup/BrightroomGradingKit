#!/usr/bin/env python3
"""Render or audit the frozen Lightroom curve and primary comparisons."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
from statistics import mean
import subprocess

from curve_primary_plan import EDITION, PRIMARIES, REGIONS, SPLITS

ROOT = Path(__file__).resolve().parents[1]
METRICS = ('responseMAE', 'absoluteMAE', 'responseP99', 'absoluteP99')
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
  directory = ROOT / 'studies' / edition
  cases = {c['id']: c for c in json.loads((directory / 'cases.json').read_text())['cases']}
  refs = {r['id']: r for r in json.loads((directory / 'references.json').read_text())['references']}
  audit = json.loads((directory / 'case-audit.json').read_text())
  expected = defaultdict(dict)
  for identity, case in cases.items():
    group = family(case['parameters'])
    if case['role'] != role or not group:
      continue
    parent = cases[case['parentID']]
    if parent['parameters'] or parent['inputSHA256'] != case['inputSHA256']:
      raise ValueError(f'{identity}: missing matched neutral')
    for key in (identity, parent['id']):
      if audit[key]['status'] != 'authored-target-confirmed' or audit[key]['inactiveRequestedControls']:
        raise ValueError(f'{key}: unconfirmed reference')
    ref = refs[identity]
    info = ref['inspection']
    expected[group][identity] = dict(
      id=identity, role=role, parameters=case['parameters'], inputSHA256=case['inputSHA256'],
      parentID=parent['id'], neutralReferenceSHA256=refs[parent['id']]['referenceSHA256'],
      referenceSHA256=ref['referenceSHA256'], requestedSettingsSHA256=case['settingsSHA256'],
      outputSettingsSHA256=info['metadataSHA256'], outputICC_SHA256=info['iccSHA256'],
      outputBits=info['bits'], width=info['width'], height=info['height'],
      processVersion=audit[identity]['processVersion'], captureVersion=audit[identity]['captureVersion'])
  return expected


def check(rows, expected, group):
  grading = 'grading-' + group
  pairs = {key: {} for key in expected}
  for row in rows:
    key, name = row['id'], row['implementation']
    if key not in pairs or name not in ('standard', grading) or name in pairs[key]:
      raise ValueError(f'{key}: unexpected or repeated measurement {name}')
    for field, value in expected[key].items():
      if row.get(field) != value:
        raise ValueError(f'{key}: {field} differs from the capture')
    if any(not math.isfinite(row[k]) or row[k] < 0 for k in METRICS):
      raise ValueError(f'{key}: invalid error')
    if name == grading:
      for recipe in RECIPES[group]:
        if f'calibration={EDITION}-{recipe}-v1;' not in row['configuration']:
          raise ValueError(f'{key}: wrong {recipe} implementation')
    pairs[key][name] = row
  for key, pair in pairs.items():
    if len(pair) != 2:
      raise ValueError(f'{key}: missing measurement')
    measured = pair[grading]
    if group != 'shadow-tint' and measured['responseMAE'] >= pair['standard']['responseMAE']:
      raise ValueError(f'{key}: no response improvement')
    if max(measured['responseMAE'], measured['absoluteMAE']) >= 0.0005 or measured['responseP99'] >= 0.002:
      raise ValueError(f'{key}: accuracy regression')
  means = {label: {metric: mean(p[name][metric] for p in pairs.values()) for metric in METRICS}
           for label, name in [('standard', 'standard'), ('grading', grading)]}
  return dict(count=len(pairs), diagnostic=group == 'shadow-tint', **means)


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
