"""Signed single and paired Lightroom controls on independent RGB scenes."""
import hashlib
import json

EDITION = 'gk6-light'


def plan():
  cases = []
  for index in range(21):
    validation = index >= 15
    split = 'validation' if validation else 'calibration'
    source = f'light-{index}'
    levels = [-83, -37, -17, 13, 41, 68] if validation else [-100, -75, -50, -25, -10, 10, 25, 50, 75, 100]
    pairs = ([(-11, 30), (-37, 17), (-71, 64), (-94, 38), (63, -57), (36, 77), (-44, -68)]
             if validation else [(-100, 100), (-50, 50), (-25, 75), (-75, 25), (-10, 10),
                                 (50, -50), (100, -100), (50, 50), (-50, -50)])
    parent = None
    for h, s in [(0, 0)] + [(x, 0) for x in levels] + [(0, x) for x in levels] + pairs:
      params = {}
      if h:
        params['Highlights2012'] = h
      if s:
        params['Shadows2012'] = s
      group = 'joint' if h and s else next(iter(params), 'neutral')
      key = json.dumps([source, params], sort_keys=True, separators=(',', ':'))
      identity = 'gk6-' + source + '-' + hashlib.sha256(key.encode()).hexdigest()[:12]
      cases.append(dict(id=identity, sourceID=source, kind='chart', group=group, parameters=params,
                        role=split if params else 'control', split=split, parentID=parent, repeat=0))
      if not params:
        parent = identity
  return dict(edition=EDITION, cases=cases)


if __name__ == '__main__':
  print(json.dumps(plan(), indent=2, sort_keys=True))
