"""Recover both directions of the primary tone mapping from the 16.1 calibration cases.

Usage: python3 scripts/fit_primary_tone.py /new/path/PrimaryToneSamples.swift
Requires NumPy, SciPy and tifffile. Run scripts/references.py verify first.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import scipy.sparse as sparse
import tifffile

from curve_primary_plan import EDITION, PRIMARIES, plan

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / 'studies' / EDITION
KNOTS = (1 - np.cos(np.linspace(0, np.pi, 257))) / 2


def read(name):
  return json.loads((STUDY / (name + '.json')).read_text())


def pairs():
  """The 36 calibration pairs with primary changes and zero shadow tint."""
  cases = {c['id']: c for c in read('cases')['cases']}
  refs = {r['id']: r for r in read('references')['references']}
  audit = read('case-audit')
  expected = plan()['cases']
  for row in expected:
    c = cases[row['id']]
    if any(c[k] != v for k, v in row.items()):
      raise ValueError(f"Frozen case does not match acquisition plan: {c['id']}")

  def pixels(identity):
    ref = refs[identity]
    info = audit[identity]
    if (info['status'] != 'authored-target-confirmed' or info['inactiveRequestedControls']
        or info['captureVersion'] != '19.1' or info['processVersion'] != '15.4'
        or ref['settingsSHA256'] != cases[identity]['settingsSHA256']
        or ref['inspection']['profile'] != 'ProPhoto RGB' or ref['inspection']['bits'] != 16):
      raise ValueError(f'Unconfirmed reference: {identity}')
    path = ROOT / ref['reference']
    if hashlib.sha256(path.read_bytes()).hexdigest() != ref['referenceSHA256']:
      raise ValueError(f'Reference changed: {identity}')
    values = tifffile.imread(path)
    if values.shape != (64, 128, 3) or values.dtype != np.uint16:
      raise ValueError(f'Unexpected chart: {identity}')
    return (values.reshape(-1, 3) / 65535.0) ** 1.8

  neutral = next(c for c in expected if c['sourceID'] == 'compact-fit' and c['role'] == 'control')
  original = pixels(neutral['id'])
  for case in expected:
    params = case['parameters']
    if case['role'] != 'calibration' or not set(params).intersection(PRIMARIES) or params.get('ShadowTint', 0):
      continue
    if (case['sourceID'] != 'compact-fit' or case['parentID'] != neutral['id']
        or not set(params) <= set(PRIMARIES) | {'ShadowTint'}):
      raise ValueError(f"Not a paired primary measurement: {case['id']}")
    yield original, pixels(case['id']), primary_matrix(params)


def primary_matrix(params):
  hue, saturation = np.eye(3), np.eye(3)
  for i, channel in enumerate(('Red', 'Green', 'Blue')):
    h = 0.0033 * params.get(channel + 'Hue', 0)
    s = 0.004 * params.get(channel + 'Saturation', 0)
    for j, direction in (((i + 1) % 3, 1), ((i + 2) % 3, -1)):
      hue[j, i] += h * direction
      hue[j, j] -= h * direction
      saturation[j, i] -= s
      saturation[j, j] += s
  return saturation @ hue


def secant(rgb):
  """Represent each channel as a weighted sum of the two inward samples."""
  lo, hi = rgb.min(axis=1, keepdims=True), rgb.max(axis=1, keepdims=True)
  span = hi - lo
  position = (rgb - lo) / np.maximum(span, 1e-12)
  middle = position.sum(axis=1, keepdims=True) - position.max(axis=1, keepdims=True)
  inset = 0.5 * middle * (1 - middle)
  lower = inset * (1 - middle)
  return lo + lower * span, hi - inset * middle * span, (position - lower) / (1 - inset)


def equations(x, y, matrix):
  """Linear constraints for the inverse response F: matrix @ F(x) == F(y)."""
  a, b, wx = secant(x)
  c, d, wy = secant(y)
  wx = wx @ matrix.T
  # Clipping can invalidate the inverse. Without it, the relative position of
  # the middle channel is preserved by each secant, including after the matrix.
  mapped = x @ matrix.T
  position = ((mapped - mapped.min(axis=1, keepdims=True))
              / np.maximum(np.ptp(mapped, axis=1, keepdims=True), 1e-8))
  reconstructed = y.min(axis=1, keepdims=True) + position * np.ptp(y, axis=1, keepdims=True)
  valid = ((x.min(axis=1) > 1e-5) & (x.max(axis=1) < 0.99996)
           & (y.min(axis=1) > 1e-4) & (y.max(axis=1) < 0.9999)
           & ((b - a).ravel() > 3e-4) & (abs(y - reconstructed).max(axis=1) < 8e-5))
  points = np.concatenate([a, b, c, d], axis=1)[valid].repeat(3, axis=0)
  u, v = wx[valid].ravel(), wy[valid].ravel()
  weights = np.column_stack([1 - u, u, v - 1, -v])
  weights /= np.maximum(points[:, 1:2], 0.005) ** 0.35
  upper = np.clip(np.searchsorted(KNOTS, points, side='right'), 1, len(KNOTS) - 1)
  t = (points - KNOTS[upper - 1]) / (KNOTS[upper] - KNOTS[upper - 1])
  values = np.column_stack([weights * (1 - t), weights * t])
  columns = np.column_stack([upper - 1, upper])
  rows = np.arange(len(points)).repeat(8)
  return sparse.csr_matrix((values.ravel(), (rows, columns.ravel())), shape=(len(points), len(KNOTS)))


def fit():
  n = len(KNOTS)
  normal = np.zeros((n, n))
  count = 0
  for x, y, matrix in pairs():
    equations_for_pair = equations(x, y, matrix)
    normal += (equations_for_pair.T @ equations_for_pair).toarray()
    count += 1
  if count != 36:
    raise ValueError(f'Expected 36 pairs, found {count}')
  # Penalize slope changes mildly where the color chart has sparse coverage.
  dx = np.diff(KNOTS)
  slopes = np.diff(np.eye(n), axis=0) / dx[:, None]
  smooth = np.diff(slopes, axis=0) * np.minimum(dx[:-1], dx[1:])[:, None]
  normal += 5 * smooth.T @ smooth
  # The equations are invariant to a shared scale and offset. Fix two interior
  # points while solving, then normalize black and white to the unit interval.
  low, high = n // 6, 3 * n // 4
  free = np.setdiff1d(np.arange(n), [low, high])
  values = np.zeros(n)
  values[high] = 1
  values[free] = np.linalg.solve(normal[np.ix_(free, free)], -normal[free, high])
  values = (values - values[0]) / (values[-1] - values[0])
  if not np.all(np.diff(values) > 0):
    raise ValueError('The fitted tone response must be strictly increasing')
  return values


def swift_source(values):
  lines = [
    '// Generated by scripts/fit_primary_tone.py from gk4-curves-primaries.',
    '// Inverse tone samples at (1 - cos(pi * i / 256)) / 2.',
    'enum PrimaryToneSamples {',
    '  static let inverse: [Double] = [',
  ]
  for start in range(0, len(values), 6):
    lines.append('    ' + ', '.join(f'{x:.8f}' for x in values[start:start+6]) + ',')
  return '\n'.join(lines + ['  ]', '}', ''])


if __name__ == '__main__':
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('output', type=Path)
  args = parser.parse_args()
  source = swift_source(fit())
  with args.output.open('x') as stream:
    stream.write(source)
