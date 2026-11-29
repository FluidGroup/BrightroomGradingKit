#!/usr/bin/env python3
"""Gate full-image Exposure accuracy against fixed, pre-change measurements."""

import json
import math
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]


def check(paths):
  evidence = json.loads((ROOT / 'docs/calibration/exposure-v3-results.json').read_text())
  frozen = {row['id']: row for row in evidence['after']
    if row['implementation'] != 'standard' and set(row['parameters']) == {'Exposure2012'}}
  baseline = {row['id']: row for row in evidence['before']
    if row['implementation'] != 'standard' and row['id'] in frozen}
  rows = [row for path in paths for row in json.loads(path.read_text()) if row['implementation'] != 'standard']
  assert len(rows) == len(baseline) == 11
  assert {row['id'] for row in rows} == set(baseline)
  for row in rows:
    previous = baseline[row['id']]
    for key in ['role', 'parameters', 'inputSHA256', 'referenceSHA256', 'parentID',
      'neutralReferenceSHA256', 'requestedSettingsSHA256', 'outputSettingsSHA256',
      'outputICC_SHA256', 'outputBits', 'width', 'height', 'processVersion', 'captureVersion']:
      assert row[key] == frozen[row['id']][key], (row['id'], key)
    assert 'calibration=gk3-sdr-positive-exposure-v1;shoulder=0.75' in row['configuration']
    for metric in ['absoluteMAE', 'responseMAE', 'absoluteP99', 'responseP99']:
      assert math.isfinite(row[metric]) and row[metric] >= 0
      assert row[metric] <= previous[metric] + 0.00001, (row['id'], metric, row[metric])
  for role, count, limit in [('calibration', 9, 0.035), ('validation', 2, 0.040)]:
    selected = [row for row in rows if row['role'] == role]
    assert len(selected) == count
    for metric in ['absoluteMAE', 'responseMAE']:
      value = mean(row[metric] for row in selected)
      assert value < limit, (role, metric, value)
      print(f'{role}: {count} cases, {metric}={value:.6f} < {limit}')


if __name__ == '__main__':
  check([Path(path) for path in sys.argv[1:]])
