"""Verify case identity, parent pairing and error bounds for a runtime replay."""
from collections import defaultdict
import json
import math
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
METRICS = ('responseMAE', 'absoluteMAE', 'responseP99', 'absoluteP99')


def read_study(edition, role, family):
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


def check(rows, expected, group, recipes, *, max_mae, max_p99, diagnostic=False):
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
      for recipe, version in recipes.items():
        if f'calibration={version};' not in row['configuration']:
          raise ValueError(f'{key}: wrong {recipe} implementation')
    pairs[key][name] = row
  for key, pair in pairs.items():
    if len(pair) != 2:
      raise ValueError(f'{key}: missing measurement')
    measured = pair[grading]
    if not diagnostic and measured['responseMAE'] >= pair['standard']['responseMAE']:
      raise ValueError(f'{key}: no response improvement')
    if max(measured['responseMAE'], measured['absoluteMAE']) >= max_mae or measured['responseP99'] >= max_p99:
      raise ValueError(f'{key}: accuracy regression')
  means = {label: {metric: mean(p[name][metric] for p in pairs.values()) for metric in METRICS}
           for label, name in [('standard', 'standard'), ('grading', grading)]}
  return dict(count=len(pairs), diagnostic=diagnostic, **means)
