"""Replay signed single and paired bitmap controls against audited Lightroom exports."""
import argparse
import json
from pathlib import Path
from statistics import mean
import subprocess

import response_accuracy as audit

SIZES = {'gk3-sdr': (42, 22), 'gk6-light': (435, 114)}
VERSIONS = {'legacy': 'b92ea6b110b9e920e90109974d54f20b4b06f50d', 'joint': 'gk6-light-v1'}


def family(params):
  if params and set(params) <= {'Highlights2012', 'Shadows2012'}:
    return 'light'


def check(directory, edition, role, count, renderer=None):
  expected = audit.read_study(edition, role, family)['light']
  if len(expected) != count:
    raise ValueError('Incomplete light study')
  report, errors = {}, {}
  for mode, version in VERSIONS.items():
    path = directory / f'{edition}-{role}-{mode}.json'
    if renderer:
      option = ['--legacy-light'] if mode == 'legacy' else []
      subprocess.run([renderer, audit.ROOT, path, role, 'light', '0.75', *option, '--study', edition],
                     check=True, stdout=subprocess.DEVNULL)
    rows = json.loads(path.read_text())
    # Individual outliers remain visible. Guard aggregate fit separately.
    limit = 0.14 if mode == 'joint' else 1.0
    summary = audit.check(rows, expected, 'light', {'light': version},
                          max_mae=limit, max_p99=0.36 if mode == 'joint' else 2, diagnostic=True)
    report['standard'] = summary['standard']
    report[mode] = summary['grading']
    errors[mode] = {row['id']: row['responseMAE'] for row in rows if row['implementation'] == 'grading-light'}
  if report['joint']['responseMAE'] >= min(report[k]['responseMAE'] for k in ('legacy', 'standard')):
    raise ValueError(f'{edition} {role} response regression')
  for key, item in expected.items():
    params = item['parameters']
    yield dict(id=key, group='pair' if len(params) == 2 else next(iter(params)),
               **{mode: table[key] for mode, table in errors.items()}, parameters=params)


def comparisons(directory, renderer=None):
  if renderer:
    directory.mkdir(parents=True, exist_ok=False)
  report = {}
  for index, role in enumerate(('calibration', 'validation')):
    rows = []
    for edition, counts in SIZES.items():
      rows.extend(check(directory, edition, role, counts[index], renderer))
    for group in ('Highlights2012', 'Shadows2012', 'pair', 'all'):
      subset = [r for r in rows if group in ('all', r['group'])]
      values = {mode: mean(r[mode] for r in subset) for mode in VERSIONS}
      if values['joint'] >= 0.85 * values['legacy']:
        raise ValueError(f'{role} {group} lost the improvement')
      name = role + '-' + group
      report[name] = dict(count=len(subset), improved=sum(r['joint'] < r['legacy'] for r in subset),
                          worst=max(subset, key=lambda r: r['joint']), **values)
      print(f"{name} ({len(subset)}) {values['legacy']:.7f} → {values['joint']:.7f}")
  return report


if __name__ == '__main__':
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('directory', type=Path)
  parser.add_argument('--renderer', type=Path)
  parser.add_argument('--report', type=Path)
  args = parser.parse_args()
  results = comparisons(args.directory, args.renderer)
  if args.report:
    with args.report.open('x') as output:
      json.dump(results, output, sort_keys=True, indent=2)
      output.write('\n')
