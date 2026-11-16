#!/usr/bin/env python3
"""Calibration-only Exposure experiments and independent Lightroom sample extraction."""

import argparse
import json
from pathlib import Path

import numpy as np

P3_TO_ROMM = np.array([
  [.63169122, .21392818, .15438059],
  [.08320432, .88585751, .03093817],
  [-.00127273, .05075510, .95051763],
])


def curve(x, ev, exponent, power):
  gain = 2 ** (exponent * ev)
  return x * gain / (1 + (gain ** power - 1) * np.maximum(x, 0) ** power) ** (1 / power)


def predict(x, ev, exponent, power, space, interpolate):
  matrix = P3_TO_ROMM if space == 'romm' else np.eye(3)
  rgb = x @ matrix.T
  if interpolate:
    low = rgb.min(axis=1, keepdims=True)
    high = rgb.max(axis=1, keepdims=True)
    mapped_low = curve(low, ev, exponent, power)
    mapped_high = curve(high, ev, exponent, power)
    mapped = mapped_low + (mapped_high - mapped_low) * (rgb - low) / np.maximum(high - low, 1e-10)
  else:
    mapped = curve(rgb, ev, exponent, power)
  return mapped @ np.linalg.inv(matrix).T


def write_new(path, value):
  with path.open('x') as output:
    json.dump(value, output, indent=2, allow_nan=False)
    output.write('\n')


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('measurements', type=Path)
  parser.add_argument('samples', type=Path)
  parser.add_argument('output', type=Path)
  parser.add_argument('--fixture', type=Path)
  args = parser.parse_args()
  measurements = json.loads(args.measurements.read_text())
  if not measurements or any(row['role'] != 'calibration' for row in measurements):
    parser.error('Only calibration measurements are accepted; never fit validation')
  rows = [row for row in measurements if row['implementation'] == 'standard']
  if len(rows) != 9 or any(set(row['parameters']) != {'Exposure2012'} for row in rows):
    parser.error('Expected the nine frozen Exposure calibration cases')
  cases = []
  for row in rows:
    if row['parameters']['Exposure2012'] <= 0:
      continue
    arrays = [np.fromfile(args.samples / f"{row['id']}-{name}.f32", dtype='<f4').reshape(-1, 4)[:, :3]
      .astype(np.float64) for name in ['input', 'target', 'neutral']]
    assert all(len(array) == row['width'] * row['height'] for array in arrays)
    cases.append((row, *arrays))

  experiments = []
  candidates = [(k, p, 'romm', True) for k in [1.4, 1.5, 1.6] for p in [1, 1.125, 1.25]]
  candidates += [(1.5, 1.125, 'p3', True), (1.5, 1.125, 'romm', False)]
  for exponent, power, space, interpolate in candidates:
    measurements = []
    for row, source, target, neutral in cases:
      actual = predict(source, row['parameters']['Exposure2012'], exponent, power, space, interpolate)
      measurements.append({
        'id': row['id'],
        'absoluteMAE': float(np.abs(actual - target).max(axis=1).mean()),
        'responseMAE': float(np.abs(actual - target - (source - neutral)).max(axis=1).mean()),
      })
    experiments.append({
      'gainExponent': exponent, 'curvePower': power, 'space': space, 'interpolateMiddle': interpolate,
      'responseMAE': float(np.mean([row['responseMAE'] for row in measurements])),
      'cases': measurements,
    })
  write_new(args.output, {'role': 'calibration', 'experiments': experiments})

  if args.fixture:
    fixtures = []
    for row, source, target, neutral in cases:
      xs = ((np.arange(32) + .5) * row['width'] / 32).astype(int)
      ys = ((np.arange(8) + .5) * row['height'] / 8).astype(int)
      indices = (ys[:, None] * row['width'] + xs).reshape(-1)
      provenance = {key: value for key, value in row.items()
        if key not in ['implementation', 'implementationVersion', 'configuration',
          'absoluteMAE', 'responseMAE', 'absoluteP99', 'responseP99']}
      fixtures.append({**provenance, 'pixelIndices': indices.tolist(),
        'input': source[indices].tolist(), 'target': target[indices].tolist(),
        'neutral': neutral[indices].tolist()})
    write_new(args.fixture, {'space': 'extended-linear Display-P3',
      'sampling': '32 by 8 cell centers, decoded RGBAf; RGB retained; all alpha=1', 'cases': fixtures})


if __name__ == '__main__':
  main()
