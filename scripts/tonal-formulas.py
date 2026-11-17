#!/usr/bin/env python3
"""Research-only compact tonal curves; fit calibration, then evaluate a frozen model."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

P3_TO_ROMM = np.array([
  [.63169122, .21392818, .15438059],
  [.08320432, .88585751, .03093817],
  [-.00127273, .05075510, .95051763],
])
FAMILIES = {
  'black-positive': ('blacks', True),
  'black-negative': ('blacks', False),
  'white-negative': ('negative-whites', False),
}


def digest(path):
  return hashlib.sha256(path.read_bytes()).hexdigest()


def write_new(path, value):
  with path.open('x') as output:
    json.dump(value, output, indent=2, allow_nan=False)
    output.write('\n')


def load(root, control, role):
  rows = json.loads((root / f'{control}-{role}.json').read_text())
  if not rows or any(row['role'] != role for row in rows):
    raise ValueError(f'Expected only {role} measurements')
  key = 'Blacks2012' if control == 'blacks' else 'Whites2012'
  selected = [r for r in rows if r['implementation'] == 'grading-shoulder-0.75']
  if not selected or len({r['id'] for r in selected}) != len(selected):
    raise ValueError('Missing or duplicate installed-renderer cases')
  result = []
  for row in selected:
    if set(row['parameters']) != {key}:
      raise ValueError('Only isolated controls are supported')
    if control == 'negative-whites' and row['parameters'][key] >= 0:
      raise ValueError('Positive Whites is outside this experiment')
    arrays = []
    for name in ['input', 'target', 'neutral']:
      values = np.fromfile(root / f'{control}-{role}' / f"{row['id']}-{name}.f32", '<f4')
      if values.size != row['width'] * row['height'] * 4:
        raise ValueError('Sample dimensions do not match provenance')
      values = values.reshape(-1, 4)
      if not np.isfinite(values).all() or not np.all(values[:, 3] == 1):
        raise ValueError('Expected finite opaque SDR samples')
      arrays.append(values[:, :3].astype(float))
    result.append((row, *arrays))
  return result


def strength(row):
  return abs(next(iter(row['parameters'].values()))) / 100


def curve(x, s, model):
  t = np.clip(x, 0, 1)
  c = np.asarray(model['coefficients'], dtype=x.dtype)
  if model['kind'].startswith('beta'):
    sign = 1 if model['family'] == 'black-positive' else -1
    amplitude = s * np.exp(c[0] + c[1]*s + c[2]*s*s)
    a = np.exp(c[3] + (c[5]*s if len(c) > 5 else 0))
    b = np.exp(c[4] + (c[6]*s if len(c) > 5 else 0))
    delta = sign * amplitude * t**a * (1-t)**b
  else:
    u = t**(1/model['gamma'])
    powers = np.stack([u**i for i in range(model['degree'])], axis=-1)
    coefficients = np.stack([s, s*s, s*s*s], axis=-1).astype(x.dtype) @ c.reshape(3, -1)
    delta = t*(1-t)*np.sum(powers * coefficients, axis=-1)
  return np.where(x >= 0, np.maximum(x + delta, 0), x)


def color_basis(lo, hi, s, degree):
  return np.stack([(hi-lo)*s**k*lo**i*hi**j
    for k in [1, 2] for i in range(degree+1) for j in range(degree+1-i)], axis=-1)


def predict(x, s, model):
  matrix = (P3_TO_ROMM if model['space'] == 'romm' else np.eye(3)).astype(x.dtype)
  rgb = x @ matrix.T
  lo = rgb.min(axis=1, keepdims=True)
  hi = rgb.max(axis=1, keepdims=True)
  mapping = model['mapping']
  if 'correction' in model:
    basis = color_basis(lo[:, 0], hi[:, 0], s, model['correctionDegree'])
    delta = basis @ np.asarray(model['correction'], dtype=x.dtype)
    low = curve(lo, s, model) + delta[:, :1]
    high = curve(hi, s, model) + delta[:, 1:]
    out = low + (high-low)*(rgb-lo)/np.maximum(hi-lo, 1e-12)
  elif mapping == 'channels':
    out = curve(rgb, s, model)
  elif mapping == 'maximum-scale':
    out = rgb * curve(hi, s, model)/np.maximum(hi, 1e-12)
  elif mapping == 'minimum-to-white':
    out = rgb + (1-rgb)*(curve(lo, s, model)-lo)/np.maximum(1-lo, 1e-12)
  elif mapping == 'minimum-offset':
    out = rgb + curve(lo, s, model)-lo
  elif mapping == 'maximum-offset':
    out = rgb + curve(hi, s, model)-hi
  elif mapping == 'luminance-scale':
    luminance = x @ np.array([.22897456, .69173852, .07928691], dtype=x.dtype)[:, None]
    return x * curve(luminance, s, model)/np.maximum(luminance, 1e-12)
  else:
    if mapping == 'encoded-extrema':
      encode = lambda value: np.maximum(value, 0)**(1/1.8)
      position = (encode(rgb)-encode(lo))/np.maximum(encode(hi)-encode(lo), 1e-12)
    else:
      position = (rgb-lo)/np.maximum(hi-lo, 1e-12)
    low, high = curve(lo, s, model), curve(hi, s, model)
    out = low + (high-low)*position
  return out @ np.linalg.inv(matrix).T


def fit_gray(cases, family):
  from scipy.optimize import least_squares

  X, S, Y = [], [], []
  for row, x, target, neutral in cases:
    if not row['id'].startswith('gk3-rgb-fit-'):
      continue
    gray = np.ptp(x, axis=1) < 2e-6
    gx, indices = np.unique(x[gray, 0], return_index=True)
    gy = (target-neutral+x)[gray][indices].mean(axis=1)
    X.extend(gx)
    Y.extend(gy)
    S.extend([strength(row)] * len(gx))
  x, s, y = np.array(X), np.array(S), np.array(Y)
  if len(x) == 0:
    raise ValueError('Missing calibration gray ramp')
  models = []
  for kind, count in [('beta', 5), ('beta-variable', 7)]:
    model = dict(family=family, kind=kind)
    def residual(coefficients):
      return curve(x, s, {**model, 'coefficients': coefficients})-y
    extra = count == 7
    fit = least_squares(residual, [-.9, 0, 0, 0, 0] + ([0, 0] if extra else []),
      bounds=([-7, -5, -5, -2.5, -2.5] + ([-2, -2] if extra else []),
        [2, 5, 5, 2.5, 2.5] + ([2, 2] if extra else [])), max_nfev=1000)
    model.update(coefficients=fit.x.tolist(), grayMAE=float(np.mean(abs(residual(fit.x)))))
    models.append(model)
  for degree in [4, 8]:
    for gamma in [1, 1.8]:
      u = x**(1/gamma)
      basis = np.stack([s**j*x*(1-x)*u**i for j in [1, 2, 3] for i in range(degree)], axis=1)
      coefficients = np.linalg.lstsq(basis, y-x, rcond=1e-9)[0]
      model = dict(family=family, kind='polynomial', degree=degree,
        gamma=gamma, coefficients=coefficients.tolist())
      model['grayMAE'] = float(np.mean(abs(curve(x, s, model)-y)))
      models.append(model)
  for model in models:
    model['minimumRampStep'] = min(float(np.diff(curve(np.linspace(0, 1, 4097), float(s), model)).min())
      for s in np.linspace(0, 1, 101))
  return models


def score(model, cases):
  errors = []
  for row, x, target, neutral in cases:
    actual = predict(x, strength(row), model)
    errors.append(float(abs(actual-target-(x-neutral)).max(axis=1).mean()))
  return float(np.mean(errors))


def provenance(root, role):
  hashes = {}
  for control in ['blacks', 'negative-whites']:
    path = root / f'{control}-{role}.json'
    hashes[path.name] = digest(path)
    for path in sorted((root / f'{control}-{role}').glob('*.f32')):
      hashes[str(path.relative_to(root))] = digest(path)
  return hashes


def fit(root):
  records, selected = [], {}
  for family, (control, positive) in FAMILIES.items():
    cases = [c for c in load(root, control, 'calibration')
      if (next(iter(c[0]['parameters'].values())) > 0) == positive]
    if len(cases) != 8:
      raise ValueError('Expected eight frozen calibration registrations per family')
    models = fit_gray(cases, family)
    small = []
    for row, x, target, neutral in cases:
      indices = np.linspace(0, len(x)-1, min(len(x), 8192), dtype=int)
      small.append((row, x[indices], target[indices], neutral[indices]))
    for model in models:
      for space in ['p3', 'romm']:
        for mapping in ['channels', 'extrema', 'maximum-scale', 'minimum-to-white',
            'minimum-offset', 'maximum-offset', 'luminance-scale', 'encoded-extrema']:
          candidate = {**model, 'space': space, 'mapping': mapping}
          candidate['selectionResponseMAE'] = score(candidate, small)
          records.append(candidate)
        if model['minimumRampStep'] < -1e-10:
          continue
        matrix = P3_TO_ROMM if space == 'romm' else np.eye(3)
        for degree in [1, 2]:
          B, Y = [], []
          for row, x, target, neutral in small:
            s = strength(row)
            rgb = x @ matrix.T
            response = (target-neutral+x) @ matrix.T
            order = np.argsort(rgb, axis=1)
            a, b = [np.take_along_axis(v, order, axis=1) for v in [rgb, response]]
            B.append(color_basis(a[:, 0], a[:, 2], s, degree))
            Y.append(np.stack([b[:, 0]-curve(a[:, 0], s, model),
              b[:, 2]-curve(a[:, 2], s, model)], axis=-1))
          coefficients = np.linalg.lstsq(np.concatenate(B), np.concatenate(Y), rcond=1e-9)[0]
          candidate = {**model, 'space': space, 'mapping': 'extrema',
            'correctionDegree': degree, 'correction': coefficients.tolist()}
          candidate['selectionResponseMAE'] = score(candidate, small)
          records.append(candidate)
    selected[family] = min([m for m in records
      if m['family'] == family and m['minimumRampStep'] >= -1e-10], key=lambda m: m['selectionResponseMAE'])
  return dict(role='calibration', selected=selected, candidates=records,
    provenance=provenance(root, 'calibration'))


def metrics(actual, x, target, neutral):
  if not np.isfinite(actual).all():
    raise ValueError('Nonfinite formula output')
  absolute = abs(actual-target).max(axis=1)
  response = abs(actual-target-(x-neutral)).max(axis=1)
  gray, color = np.ptp(x, axis=1) < 2e-6, np.ptp(x, axis=1) > .01
  return dict(absoluteMAE=float(absolute.mean()), responseMAE=float(response.mean()),
    absoluteP99=float(np.quantile(absolute, .99, method='lower')),
    responseP99=float(np.quantile(response, .99, method='lower')),
    grayResponseMAE=float(response[gray].mean()) if gray.any() else None,
    colorResponseMAE=float(response[color].mean()) if color.any() else None)


def evaluate(root, path):
  frozen = json.loads(path.read_text())
  if frozen.get('role') != 'calibration':
    raise ValueError('Only a calibration-fitted model can be evaluated')
  if frozen['provenance'] != provenance(root, 'calibration'):
    raise ValueError('Calibration inputs changed since the model was frozen')
  result = []
  for role in ['calibration', 'validation']:
    for control in ['blacks', 'negative-whites']:
      for row, x, target, neutral in load(root, control, role):
        amount = next(iter(row['parameters'].values()))
        family = 'white-negative' if control == 'negative-whites' else ('black-positive' if amount > 0 else 'black-negative')
        model = frozen['selected'][family]
        actual = np.concatenate([predict(chunk, strength(row), model) for chunk in np.array_split(x, 8)])
        actual32 = np.concatenate([predict(chunk.astype(np.float32), strength(row), model) for chunk in np.array_split(x, 8)])
        measured = {k: v for k, v in row.items() if k not in
          ['absoluteMAE', 'responseMAE', 'absoluteP99', 'responseP99']}
        measured.update(family=family, formula=metrics(actual, x, target, neutral),
          float32MaximumDifference=float(abs(actual32-actual).max()))
        for mode in ['grading', 'standard']:
          raw = np.fromfile(root / f'{control}-{role}' / f"{row['id']}-{mode}.f32", '<f4')
          if raw.size != len(x)*4 or not np.isfinite(raw).all():
            raise ValueError('Invalid rendered baseline')
          measured['lut' if mode == 'grading' else mode] = metrics(raw.reshape(-1, 4)[:, :3], x, target, neutral)
        result.append(measured)
  summary = []
  for family in FAMILIES:
    for role in ['calibration', 'validation']:
      rows = [r for r in result if r['family'] == family and r['role'] == role]
      item = dict(family=family, role=role, cases=len(rows),
        regressions=sum(r['formula']['responseMAE'] > r['lut']['responseMAE'] + 1e-5 for r in rows))
      for mode in ['formula', 'lut', 'standard']:
        item[mode] = {}
        for key in rows[0][mode]:
          values = [r[mode][key] for r in rows if r[mode][key] is not None]
          item[mode][key] = float(np.mean(values)) if values else None
      summary.append(item)
  return dict(modelSHA256=digest(path), summary=summary, cases=result,
    validationProvenance=provenance(root, 'validation'))


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  commands = parser.add_subparsers(dest='command', required=True)
  for command in ['fit', 'evaluate']:
    sub = commands.add_parser(command)
    sub.add_argument('samples', type=Path)
    if command == 'evaluate':
      sub.add_argument('model', type=Path)
    sub.add_argument('output', type=Path)
  args = parser.parse_args()
  if args.output.exists():
    parser.error('Output already exists; use a new evidence path')
  result = fit(args.samples) if args.command == 'fit' else evaluate(args.samples, args.model)
  write_new(args.output, result)


if __name__ == '__main__':
  main()
