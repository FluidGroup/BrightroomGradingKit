"""Isolate Contrast2012 on developed RGB ramps and different distributions."""
import hashlib
import json

EDITION = 'gk5-contrast'
METER = 'gk5-contrast-meter'


def plan(edition=EDITION):
  cases = []

  def series(source, amounts, role='calibration'):
    parent = None
    for amount in (0, *amounts):
      params = {'Contrast2012': amount} if amount else {}
      key = json.dumps([source, params], sort_keys=True, separators=(',', ':'))
      identity = 'gk5-' + source + '-' + hashlib.sha256(key.encode()).hexdigest()[:12]
      cases.append(dict(id=identity, sourceID=source, kind='chart',
                        group='Contrast2012' if amount else 'neutral', parameters=params,
                        role=role if amount else 'control', split=role, parentID=parent, repeat=0))
      if not amount:
        parent = identity

  if edition == METER:
    # Isolate the contribution of one field to the global contrast pivot.
    for i in range(16):
      series(f'toe-{i}', [100])
    for i in range(60):
      series(f'field-{i}', [100])
    for i in range(6):
      series(f'pattern-{i}', [100])
    for i in range(12):
      series(f'palette-{i}', [-64, 77], 'validation')
    return {'edition': METER, 'cases': cases}
  if edition != EDITION:
    raise ValueError(f'Unknown contrast study {edition}')

  # Exact endpoints, several small changes and both sides of zero.
  series('compact-fit', [-100, -90, -75, -60, -50, -35, -25, -15, -5, -1,
                         1, 5, 15, 25, 35, 50, 60, 75, 90, 100])
  series('compact-validation', [-94, -67, -43, -22, -8, -3, 4, 9, 18, 39, 72, 96], 'validation')

  # The same diagnostic wedge occupies 1/16 of each chart. Change the
  # remaining pixels to distinguish a global pivot from a local operation.
  for level in range(0, 101, 5):
    amounts = [-100, -50, 50, 100] if level in (5, 30, 50, 75, 95) else [-100, 100]
    series(f'gray-{level}', amounts)
  for level in (8, 24, 57, 82, 93):
    series(f'gray-{level}', [-36, 68], 'validation')
  for fraction in range(5, 100, 5):
    series(f'step-{fraction}', [-100, 100])
  for index in range(12):
    series(f'color-{index}', [-100, 100])
  for index in range(6):
    series(f'mix-{index}', [-100, 100])

  # Independent distributions, colors, frequencies, and strengths.
  for index in range(6):
    series(f'check-{index}', [-81, -8, 28, 84], 'validation')
  return {'edition': EDITION, 'cases': cases}


if __name__ == '__main__':
  print(json.dumps(plan(), ensure_ascii=False, indent=2, sort_keys=True))
