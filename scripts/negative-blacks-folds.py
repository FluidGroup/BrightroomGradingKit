#!/usr/bin/env python3
"""Calibration-only strength ablation on the frozen negative-Blacks SDR samples."""

import argparse
import json
from pathlib import Path
import runpy

import numpy as np

TONAL = runpy.run_path(str(Path(__file__).with_name('tonal-formulas.py')))
M = TONAL['P3_TO_ROMM']
STRENGTHS = (25, 50, 75, 100)


def split(cases, amount):
  def magnitude(case):
    row = case[0]
    if row['role'] != 'calibration' or set(row['parameters']) != {'Blacks2012'}:
      raise ValueError('Only isolated calibration cases may enter a fold')
    p = -row['parameters']['Blacks2012']
    if p not in STRENGTHS:
      raise ValueError('Unexpected Blacks setting')
    return p
  return ([c for c in cases if magnitude(c) != amount],
    [c for c in cases if magnitude(c) == amount])


def weights(knots, at, count):
  # Nearest anchors, weaker strength first for ties. Zero is exact identity.
  selected = sorted(sorted(knots, key=lambda k: (abs(k-at), k))[:count])
  return {k: float(np.prod([(at-j)/(k-j) for j in selected if j != k])) for k in selected}


def power_weights(pair, at, power):
  lo, hi = sorted(pair)
  t = (at**power-lo**power)/(hi**power-lo**power)
  return {lo: 1-t, hi: t}


def fit_power(charts):
  from scipy.optimize import minimize_scalar

  levels = sorted([0, *charts])
  gray_deltas = {}
  grid = None
  for k, (_, x, target, neutral) in charts.items():
    mask = np.ptp(x, axis=1) < 2e-6
    levels_x, indices = np.unique(x[mask, 0], return_index=True)
    if grid is None:
      grid = levels_x
    elif not np.array_equal(levels_x, grid):
      raise ValueError('Gray ramps differ')
    gray_deltas[k] = (target-neutral)[mask][indices].mean(axis=1)
  gray_deltas[0] = np.zeros_like(grid)
  def loss(power):
    errors = []
    for lo, at, hi in zip(levels, levels[1:], levels[2:]):
      w = power_weights([lo, hi], at, power)
      errors.append(np.mean((w[lo]*gray_deltas[lo]+w[hi]*gray_deltas[hi]-gray_deltas[at])**2))
    return np.mean(errors)
  fit = minimize_scalar(loss, bounds=(.25, 8), method='bounded')
  if not fit.success:
    raise ValueError('Strength fit did not converge')
  return float(fit.x)


def toe(x, params):
  b, depth, recovery = params
  u = np.maximum((np.sqrt(np.clip(x, 0, 1))-b)/(1-b), 0)
  return np.where((x >= 0) & (x <= 1), (u*(1-depth*(1-u)**recovery))**2, x)


def endpoints(x, gray, correction):
  rgb = x @ M.T
  lo, hi = rgb.min(axis=1), rgb.max(axis=1)
  delta = chroma(lo, hi) @ correction
  low, high = gray(lo)+delta[:, 0], gray(hi)+delta[:, 1]
  out = low[:, None] + (rgb-lo[:, None])*((high-low)/np.maximum(hi-lo, 1e-12))[:, None]
  return out @ np.linalg.inv(M).T


def chroma(lo, hi):
  return (hi-lo)[:, None]*np.stack([np.ones_like(lo), lo, hi], axis=1)


def fit_anchor(case):
  from scipy.optimize import least_squares

  row, x, target, neutral = case
  y = x+(target-neutral)
  gray = np.ptp(x, axis=1) < 2e-6
  gx, ix = np.unique(x[gray, 0], return_index=True)
  gy = y[gray][ix].mean(axis=1)
  fit = least_squares(lambda c: toe(gx, c)-gy, [.02, .2, 2.],
    bounds=([0., 0., .1], [.75, 1., 20.]))
  if not fit.success:
    raise ValueError('Toe fit did not converge')
  at = np.linspace(0, len(x)-1, 8192, dtype=int)
  rgb, output = x[at] @ M.T, y[at] @ M.T
  order = np.argsort(rgb, axis=1)
  lo, _, hi = np.take_along_axis(rgb, order, axis=1).T
  low, _, high = np.take_along_axis(output, order, axis=1).T
  basis = chroma(lo, hi)
  correction = np.linalg.lstsq(basis, np.stack([low-toe(lo, fit.x), high-toe(hi, fit.x)], axis=1),
    rcond=1e-9)[0]
  return dict(params=fit.x.tolist(), correction=correction.tolist(),
    grayAnchorMAE=float(abs(toe(gx, fit.x)-gy).mean()))


def predict_anchor(x, anchor):
  return endpoints(x, lambda t: toe(t, anchor['params']), np.asarray(anchor['correction']))


def measure(actual, case):
  _, x, target, neutral = case
  result = TONAL['metrics'](actual, x, target, neutral)
  shadow = (np.ptp(x, axis=1) < 2e-6) & (x.max(axis=1) <= .05)
  errors = abs((actual[shadow]-x[shadow])-(target[shadow]-neutral[shadow])).max(axis=1)
  result['darkGrayPixels'] = len(errors)
  result['darkGrayResponseMAE'] = float(errors.mean()) if len(errors) else None
  result['darkGrayResponseP99'] = float(np.quantile(errors, .99, method='lower')) if len(errors) else None
  return result


def run(root):
  prior = Path(__file__).resolve().parents[1]/'docs/calibration/tonal-formula-models.json'
  hashes = json.loads(prior.read_text())['provenance']
  manifest = root/'blacks-calibration.json'
  def verify(path):
    if TONAL['digest'](path) != hashes[str(path.relative_to(root))]:
      raise ValueError(f'Input differs from the frozen experiment: {path.name}')
  verify(manifest)
  cases = [c for c in TONAL['load'](root, 'blacks', 'calibration') if c[0]['parameters']['Blacks2012'] < 0]
  for row, *_ in cases:
    for label in ['input', 'target', 'neutral', 'grading']:
      verify(root/'blacks-calibration'/f"{row['id']}-{label}.f32")

  folds = []
  for amount in STRENGTHS:
    train, held = split(cases, amount)
    charts = {-c[0]['parameters']['Blacks2012']: c for c in train if c[0]['id'].startswith('gk3-rgb-fit-')}
    if set(charts) != set(STRENGTHS)-{amount}:
      raise ValueError('Missing training chart')
    if len(held) != (3 if amount in [50, 100] else 1):
      raise ValueError('Unexpected number of excluded inputs')
    anchors = {k: fit_anchor(c) for k, c in charts.items()}
    fold = dict(heldMagnitude=amount, trainingIDs=[c[0]['id'] for c in charts.values()],
      excludedIDs=[c[0]['id'] for c in held], anchors=anchors, weights={}, cases=[])
    for method, count in [('linear', 2), ('quadratic', 3)]:
      fold['weights'][method] = weights([0, *anchors], amount, count)
    fold['power'] = fit_power(charts)
    fold['weights']['power'] = power_weights(fold['weights']['linear'], amount, fold['power'])
    for case in held:
      row, x, target, neutral = case
      raw = np.fromfile(root/'blacks-calibration'/f"{row['id']}-grading.f32", '<f4')
      result = dict(id=row['id'], lut=measure(raw.reshape(-1, 4)[:, :3], case))
      predictions = {0: x, **{k: predict_anchor(x, a) for k, a in anchors.items()}}
      for method, w in fold['weights'].items():
        result['toe-'+method] = measure(sum(v*predictions[k] for k, v in w.items()), case)
        if row['id'].startswith('gk3-rgb-fit-'):
          # Same-pixel diagnostic only; never apply chart coordinates to a surround.
          direct = x.copy()
          for k, v in w.items():
            if not k:
              continue
            _, source, output, parent = charts[k]
            if not np.array_equal(x, source) or not np.array_equal(neutral, parent):
              raise ValueError('Unmatched chart or neutral in reference interpolation')
            direct += v*(output-parent)
          result['reference-'+method] = measure(direct, case)
          if amount == 75 and method in ['linear', 'power']:
            # -75 is the only tested setting between two shipped nonzero LUT knots.
            mixed = np.zeros_like(x)
            for k, v in w.items():
              path = root/'blacks-calibration'/f"{charts[k][0]['id']}-grading.f32"
              mixed += v*np.fromfile(path, '<f4').reshape(-1, 4)[:, :3].astype(float)
            result['lut-endpoints-'+method] = measure(mixed, case)
      fold['cases'].append(result)
    folds.append(fold)
  return dict(role='within-calibration development', sourceModelSHA256=TONAL['digest'](prior),
    sourceManifestSHA256=TONAL['digest'](manifest), folds=folds)


if __name__ == '__main__':
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('samples', type=Path)
  parser.add_argument('output', type=Path)
  args = parser.parse_args()
  if args.output.exists():
    parser.error('Use a new evidence path')
  TONAL['write_new'](args.output, run(args.samples))
