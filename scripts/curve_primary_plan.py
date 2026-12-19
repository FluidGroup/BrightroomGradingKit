"""Frozen compact SDR study. No image I/O or Lightroom installation required."""
import hashlib
import json

EDITION = 'gk4-curves-primaries'
REGIONS = ('ParametricShadows', 'ParametricDarks', 'ParametricLights', 'ParametricHighlights')
SPLITS = ('ParametricShadowSplit', 'ParametricMidtoneSplit', 'ParametricHighlightSplit')
PRIMARIES = tuple(p + c for p in ('Red', 'Green', 'Blue') for c in ('Hue', 'Saturation'))


def curve(amounts, splits=(25, 50, 75)):
  values = dict(zip(REGIONS, amounts, strict=True))
  values.update(zip(SPLITS, splits, strict=True))
  return values


def primary(amounts):
  return dict(zip(PRIMARIES, amounts, strict=True))


def plan():
  cases = {}

  def add(role, group, params):
    source = 'compact-fit' if role == 'calibration' else 'compact-validation'
    key = json.dumps([source, params], sort_keys=True, separators=(',', ':'))
    identity = 'gk4-' + source + '-' + hashlib.sha256(key.encode()).hexdigest()[:12]
    if identity in cases:
      raise ValueError('Duplicate measurement: ' + identity)
    cases[identity] = dict(id=identity, sourceID=source, kind='chart', group=group,
                           parameters=params, role=role if params else 'control',
                           split=role, parentID=controls[role] if params else None, repeat=0)
    return identity

  controls = {role: add(role, 'neutral', {}) for role in ('calibration', 'validation')}

  # Keep all seven curve controls independent. Include tiny amounts, endpoints
  # and strong moves on both sides of the default and displaced splits.
  for key in REGIONS:
    for amount in (-100, -85, -65, -50, -35, -15, -5, 5, 15, 35, 50, 65, 85, 100):
      add('calibration', 'parametric-curve', {key: amount})
    for amount in (-73, 9, 44):
      add('validation', 'parametric-curve', {key: amount})
  for splits in [(10, 30, 50), (20, 40, 85), (15, 60, 75), (40, 65, 90), (35, 50, 65)]:
    for index in range(4):
      for amount in (-80, 80):
        add('calibration', 'parametric-split', curve([amount if i == index else 0 for i in range(4)], splits))
    for amounts in [(-50, 80, 25, -60), (40, -65, -55, 75), (50, 50, 50, 50), (-50, -50, -50, -50)]:
      add('calibration', 'parametric-split', curve(amounts, splits))
  for low, high in [(-100, 100), (100, -100), (50, -50), (-50, 50), (100, 100), (-100, -100)]:
    for amounts in [(low, high, 0, 0), (0, low, high, 0), (0, 0, low, high), (low, high, low, high)]:
      add('calibration', 'parametric-curve', curve(amounts))
  for splits in [(12, 33, 72), (24, 61, 86), (37, 53, 68), (25, 50, 75)]:
    for amounts in [(11, -24, 32, -19), (-68, 17, -48, 53), (78, -83, 66, -75),
                    (52, 61, 45, 38), (-81, -64, -51, -33)]:
      add('validation', 'parametric-split', curve(amounts, splits))

  # Probe both hue and saturation of each primary and isolate Shadow Tint.
  for key in (*PRIMARIES, 'ShadowTint'):
    for amount in (-85, -10, 10, 85):
      add('calibration', 'color-calibration', {key: amount})
    for amount in (-56, 24):
      add('validation', 'color-calibration', {key: amount})
  for amounts in [(50, 50, 0, 0, 0, 0), (0, 0, -50, 50, 0, 0), (0, 0, 0, 0, 50, -50),
                  (-80, 60, -50, 30, 80, -90), (60, 20, -10, -50, 30, 70),
                  (-70, -70, 70, 70, 70, -70), (20, -25, -30, 35, -40, 45),
                  (0, -100, 0, -100, 0, -100), (0, 100, 0, 100, 0, 100),
                  (-100, 0, -100, 0, -100, 0), (100, 0, 100, 0, 100, 0)]:
    add('calibration', 'calibration-interaction', primary(amounts))
  for amounts in [(17, -14, 8, -6, -12, 23), (-62, 31, 29, -42, 38, 54),
                  (38, -51, -53, 19, 31, -63), (81, 76, -89, -76, 53, -42),
                  (-32, -71, 48, 67, 28, 19), (0, 47, 0, -52, 0, 18),
                  (-41, 0, 3, 0, 26, 0), (-86, -42, -69, 92, 64, 45)]:
    add('validation', 'calibration-interaction', primary(amounts))
  for tint in (0, -100, 100):
    add('calibration', 'calibration-interaction', dict(primary((20, 15, -25, -20, 35, 40)), ShadowTint=tint))

  # Held out end to end: different presets combining the two features.
  for amounts, rgb in [((-21, 19, 33, -24), (12, -8, 27, 9, -32, 34)),
                       ((18, -31, -24, 45), (-23, 18, 0, 22, 34, -46)),
                       ((47, -36, 51, -38), (46, -34, 28, -52, 21, -27))]:
    add('validation', 'primaries-and-curve', curve(amounts, (19, 48, 81)) | primary(rgb))
  return {'edition': EDITION, 'cases': list(cases.values())}


if __name__ == '__main__':
  print(json.dumps(plan(), ensure_ascii=False, indent=2, sort_keys=True))
