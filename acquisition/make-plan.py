"""Define the developed-RGB SDR acquisition; no Lightroom or image I/O."""
import hashlib
import json
from pathlib import Path

cases = {}
source_splits = {
  name: ('validation' if 'validation' in name or name in ['surround-middle', 'vignette-square'] else 'calibration')
  for name in ['rgb-fit', 'rgb-validation', 'dark-colors', 'surround-dark', 'surround-light', 'surround-middle',
               'surround-validation', 'frequency-fit', 'frequency-validation', 'vignette-landscape',
               'vignette-portrait', 'vignette-square', 'grain-fit', 'grain-validation', 'historical-rgb']
}


def add(source, family, params, parent=None, repeat=0):
  signature = json.dumps([source, params, repeat], sort_keys=True, separators=(',', ':'))
  identity = 'gk3-' + source + '-' + hashlib.sha256(signature.encode()).hexdigest()[:12]
  if identity in cases:
    return identity
  parent_id = add(source, 'neutral', {}) if params else None
  if parent:
    parent_id = add(source, family, parent)
  cases[identity] = dict(id=identity, sourceID=source, kind='chart', group=family,
                         parameters=params, role='control' if not params else source_splits[source],
                         split=source_splits[source], parentID=parent_id, repeat=repeat)
  return identity


scalar = {
  'Exposure2012': [-4, -2, -1, -0.5, 0.5, 1, 2, 4],
  'Contrast2012': [-100, -75, -50, -25, 25, 50, 75, 100],
  'Highlights2012': [-100, -75, -50, -25, 25, 50, 75, 100],
  'Shadows2012': [-100, -75, -50, -25, 25, 50, 75, 100],
  'Whites2012': [-100, -75, -50, -25, 25, 50, 75, 100],
  'Blacks2012': [-100, -75, -50, -25, 25, 50, 75, 100],
  'Vibrance': [-100, -75, -50, -25, 25, 50, 75, 100],
  'Saturation': [-100, -75, -50, -25, 25, 50, 75, 100],
  'IncrementalTemperature': [-100, -50, -25, 25, 50, 100],
  'IncrementalTint': [-100, -50, -25, 25, 50, 100],
}
for key, values in scalar.items():
  for v in values:
    params = {key: v}
    if key.startswith('Incremental'): params['WhiteBalance'] = 'Custom'
    add('rgb-fit', key, params)
  for v in ([-1.3, 0.7] if key == 'Exposure2012' else [-37, 63]):
    params = {key: v}
    if key.startswith('Incremental'): params['WhiteBalance'] = 'Custom'
    add('rgb-validation', key, params)
for source in ['surround-dark', 'surround-light', 'surround-middle', 'surround-validation']:
  for key in ['Contrast2012', 'Highlights2012', 'Shadows2012', 'Whites2012', 'Blacks2012']:
    values = [-100, -50, 50, 100] if source_splits[source] == 'calibration' else [-37, 63]
    for v in values: add(source, key, {key: v})
  for h, s in [(-25, 25), (-50, 50), (-100, 100), (-75, 25), (-25, 75)]:
    add(source, 'tone-interaction', {'Highlights2012': h, 'Shadows2012': s})
for source in ['rgb-fit', 'rgb-validation']:
  add(source, 'white-balance', {'WhiteBalance': 'Custom', 'IncrementalTemperature': 35, 'IncrementalTint': -23})
  add(source, 'color-interaction', {'Vibrance': 35, 'Saturation': -27})
  add(source, 'tone-interaction', {'Exposure2012': 0.7, 'Contrast2012': 23, 'Highlights2012': -35,
                                  'Shadows2012': 42, 'Whites2012': 18, 'Blacks2012': -21})

for channel in ['', 'Red', 'Green', 'Blue']:
  shapes = [([[0, 0], [64, 98], [255, 255]], 'calibration'),
            ([[0, 0], [192, 157], [255, 255]], 'calibration'),
            ([[0, 18], [255, 232]], 'calibration'),
            ([[0, 0], [64, 43], [192, 214], [255, 255]], 'calibration'),
            ([[0, 11], [47, 63], [151, 130], [255, 244]], 'validation')]
  for points, split in shapes:
    add('rgb-fit' if split == 'calibration' else 'rgb-validation', 'point-curve',
        {'ToneCurveName2012': 'Custom', 'ToneCurvePV2012' + channel: [f'{x}, {y}' for x, y in points]})
for source in ['rgb-fit', 'rgb-validation']:
  add(source, 'point-curve-combined', {'ToneCurveName2012': 'Custom',
      'ToneCurvePV2012': ['0, 0', '64, 43', '192, 214', '255, 255'],
      'ToneCurvePV2012Red': ['0, 11', '128, 143', '255, 244'],
      'ToneCurvePV2012Green': ['0, 0', '128, 113', '255, 255'],
      'ToneCurvePV2012Blue': ['0, 0', '64, 79', '255, 255']})
for key in ['ParametricShadows', 'ParametricDarks', 'ParametricLights', 'ParametricHighlights']:
  for v in [-100, -50, -25, 25, 50, 100]: add('rgb-fit', 'parametric-curve', {key: v})
  for v in [-37, 63]: add('rgb-validation', 'parametric-curve', {key: v})
active = {'ParametricShadows': -35, 'ParametricDarks': 27, 'ParametricLights': 31, 'ParametricHighlights': -42}
for key, values in [('ParametricShadowSplit', [10, 40]), ('ParametricMidtoneSplit', [35, 65]), ('ParametricHighlightSplit', [60, 90])]:
  for v in values: add('rgb-fit', 'parametric-split', dict(active, **{key: v}), active)
add('rgb-validation', 'parametric-curve', dict(active, ParametricShadowSplit=17, ParametricMidtoneSplit=53, ParametricHighlightSplit=83))

for color in ['Red', 'Orange', 'Yellow', 'Green', 'Aqua', 'Blue', 'Purple', 'Magenta']:
  for axis in ['Hue', 'Saturation', 'Luminance']:
    key = axis + 'Adjustment' + color
    for v in [-100, -50, -25, 25, 50, 100]: add('rgb-fit', 'color-mixer', {key: v})
    for v in [-37, 63]: add('rgb-validation', 'color-mixer', {key: v})
for source in ['rgb-fit', 'rgb-validation']:
  add(source, 'color-mixer-interaction', {'HueAdjustmentRed': 31, 'HueAdjustmentOrange': -23,
      'SaturationAdjustmentOrange': -37, 'LuminanceAdjustmentRed': 21, 'LuminanceAdjustmentYellow': -29})
for key in ['RedHue', 'RedSaturation', 'GreenHue', 'GreenSaturation', 'BlueHue', 'BlueSaturation', 'ShadowTint']:
  for source in ['rgb-fit', 'dark-colors']:
    for v in [-100, -50, -25, 25, 50, 100]: add(source, 'color-calibration', {key: v})
  for v in [-37, 63]: add('rgb-validation', 'color-calibration', {key: v})
for source in ['rgb-fit', 'rgb-validation']:
  add(source, 'calibration-interaction', {'RedHue': 31, 'GreenHue': -23, 'BlueSaturation': 42, 'ShadowTint': -17})
  add(source, 'calibration-interaction', {'RedHue': 31, 'WhiteBalance': 'Custom', 'IncrementalTemperature': 35, 'IncrementalTint': -23})
  add(source, 'calibration-interaction', {'BlueSaturation': 42, 'HueAdjustmentBlue': -31, 'ColorGradeGlobalHue': 37, 'ColorGradeGlobalSat': 25})

wheels = [('SplitToningShadowHue', 'SplitToningShadowSaturation', 'ColorGradeShadowLum'),
          ('ColorGradeMidtoneHue', 'ColorGradeMidtoneSat', 'ColorGradeMidtoneLum'),
          ('SplitToningHighlightHue', 'SplitToningHighlightSaturation', 'ColorGradeHighlightLum'),
          ('ColorGradeGlobalHue', 'ColorGradeGlobalSat', 'ColorGradeGlobalLum')]
for hue, saturation, luminance in wheels:
  for h in [0, 60, 120, 180, 240, 300]:
    for s in [25, 50, 100]:
      add('rgb-fit', 'color-grading', {hue: h, saturation: s}, {hue: 0, saturation: s} if h else None)
  for v in [-100, -50, 50, 100]: add('rgb-fit', 'color-grading', {luminance: v})
  for h in [37, 211, 359]: add('rgb-validation', 'color-grading', {hue: h, saturation: 43, luminance: -17})
  anchor = {hue: 225, saturation: 50}
  for blend in [0, 25, 75, 100]: add('rgb-fit', 'grading-blending', dict(anchor, ColorGradeBlending=blend), anchor)
  for balance in [-100, -50, 50, 100]: add('rgb-fit', 'grading-balance', dict(anchor, SplitToningBalance=balance), anchor)
add('rgb-validation', 'color-grading-interaction', {'SplitToningShadowHue': 223, 'SplitToningShadowSaturation': 37,
    'ColorGradeMidtoneHue': 41, 'ColorGradeMidtoneSat': 23, 'SplitToningHighlightHue': 57,
    'SplitToningHighlightSaturation': 31, 'ColorGradeGlobalHue': 309, 'ColorGradeGlobalSat': 9,
    'ColorGradeBlending': 63, 'SplitToningBalance': -27})
for key in ['Texture', 'Clarity2012', 'Dehaze']:
  for source in ['rgb-fit', 'frequency-fit', 'surround-dark', 'surround-light']:
    for v in [-100, -50, -25, 25, 50, 100]: add(source, key, {key: v})
  for source in ['frequency-validation', 'surround-validation']:
    for v in [-37, 63]: add(source, key, {key: v})
for source in ['vignette-landscape', 'vignette-portrait', 'vignette-square']:
  for style in [1, 2, 3]:
    for amount in [-100, -50, 50, 100]:
      anchor = {'PostCropVignetteAmount': amount, 'PostCropVignetteStyle': style}
      add(source, 'vignette', anchor)
      if amount != -50: continue
      for key, values in [('PostCropVignetteMidpoint', [10, 90]), ('PostCropVignetteRoundness', [-75, 75]),
                           ('PostCropVignetteFeather', [0, 100]), ('PostCropVignetteHighlightContrast', [75])]:
        for v in values: add(source, 'vignette-shape', dict(anchor, **{key: v}), anchor)
for source in ['grain-fit', 'grain-validation']:
  for amount in [20, 50, 100]:
    anchor = {'GrainAmount': amount}
    for repeat in range(3): add(source, 'grain-repeat', anchor, repeat=repeat)
  anchor = {'GrainAmount': 20}
  for size in [0, 10, 50, 90, 100]: add(source, 'grain-size', dict(anchor, GrainSize=size), anchor)
  for frequency in [0, 10, 50, 90, 100]: add(source, 'grain-frequency', dict(anchor, GrainFrequency=frequency), anchor)
  add(source, 'grain-interaction', {'GrainAmount': 37, 'GrainSize': 63, 'GrainFrequency': 29})
for params in [{}, {'Exposure2012': 1}, {'Contrast2012': 50}, {'RedHue': 50}]:
  add('historical-rgb', 'version-overlap', params)

plan = dict(schema=1, edition='gk3-sdr', processVersion='15.4',
            scope='developed RGB SDR; no RAW, HDR, masks or AI controls',
            sources=[dict(id=k, split=v) for k,v in source_splits.items()],
            cases=sorted(cases.values(), key=lambda c:c['id']))
Path(__file__).with_name('plan.json').write_text(json.dumps(plan, sort_keys=True, indent=2)+'\n')
print(len(cases), 'cases;', len(source_splits), 'sources')
