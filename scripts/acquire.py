#!/usr/bin/env python3
"""Prepare a Lightroom job and register audited exports as portable reference data."""
import argparse
import copy
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

import contrast_plan
import curve_primary_plan
import light_plan

ROOT = Path(__file__).resolve().parents[1]
CRS = '{http://ns.adobe.com/camera-raw-settings/1.0/}'
RDF = '{http://www.w3.org/1999/02/22-rdf-syntax-ns#}'
for prefix, url in [('x', 'adobe:ns:meta/'), ('rdf', RDF[1:-1]), ('crs', CRS[1:-1])]:
  ET.register_namespace(prefix, url)


def require(condition, message):
  if not condition: raise ValueError(message)


def digest(path):
  with path.open('rb') as stream:
    return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
  return json.loads(path.read_text())


def write(path, value):
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n')


def tool(name):
  target = ROOT / '.tmp/bin' / name
  target.parent.mkdir(parents=True, exist_ok=True)
  source = ROOT / ('generators/chart-suite.swift' if name == 'chart-suite' else f'tools/{name}.swift')
  cache = ROOT / '.tmp/module-cache'
  cache.mkdir(exist_ok=True)
  if not target.exists() or target.stat().st_mtime < source.stat().st_mtime:
    subprocess.run(['xcrun', 'swiftc', str(source), '-o', str(target), '-module-cache-path', str(cache)], check=True)
  return target


def lua_string(text):
  require('\n' not in text and '\r' not in text, 'Unexpected newline in a path')
  equals = ''
  while ']' + equals + ']' in text: equals += '='
  return '[' + equals + '[' + text + ']' + equals + ']'


CHART_STUDIES = {
    light_plan.EDITION: ('--light', light_plan.plan),
    curve_primary_plan.EDITION: ('--curves-primaries', curve_primary_plan.plan),
    contrast_plan.EDITION: ('--contrast', contrast_plan.plan),
    contrast_plan.METER: ('--contrast-meter', lambda: contrast_plan.plan(contrast_plan.METER)),
}


def acquisition_plan(edition):
  if edition in CHART_STUDIES:
    plan = CHART_STUDIES[edition][1]()
    data = json.dumps(plan, ensure_ascii=False, indent=2, sort_keys=True) + '\n'
    return plan, hashlib.sha256(data.encode()).hexdigest()
  require(edition in ('gk3-smoke', 'gk3-sdr'), 'Unknown acquisition edition')
  path = ROOT / 'acquisition/plan.json'
  return read(path), digest(path)


def prepare(output, catalog, edition):
  output = output.resolve()
  require(catalog.is_file(), 'Catalog must exist')
  output.mkdir(parents=True, exist_ok=False)
  sources = output / 'sources'
  options = [CHART_STUDIES[edition][0]] if edition in CHART_STUDIES else []
  plan, plan_hash = acquisition_plan(edition)
  subprocess.run([str(tool('chart-suite')), str(sources), *options], check=True)
  if not options:
    historical = next(c for c in read(ROOT/'studies/replay--basic/cases.json')['cases'] if c['id'] == 'v2-chart-neutral')
    shutil.copyfile(ROOT / historical['input'], sources / 'historical-rgb.tif')
  selected = plan['cases']
  if edition == 'gk3-smoke':
    probes = [next(c for c in selected if c['sourceID'] == 'rgb-fit' and c['parameters'] == params) for params in [
      {'Exposure2012': 1}, {'WhiteBalance': 'Custom', 'IncrementalTemperature': 50}, {'RedHue': 50},
      {'ToneCurveName2012': 'Custom', 'ToneCurvePV2012': ['0, 18', '255, 232']}]]
    probes.append(next(c for c in selected if c['sourceID'] == 'grain-fit' and c['parameters'] == {'GrainAmount': 20} and c['repeat'] == 0))
    probes.append(next(c for c in selected if c['sourceID'] == 'grain-fit' and c['parameters'] == {'GrainAmount': 20} and c['repeat'] == 1))
    ids = {c['id'] for c in probes}
    ids.update(c['parentID'] for c in probes)
    selected = [c for c in selected if c['id'] in ids]
  baseline = ET.parse(ROOT / 'acquisition/neutral.xmp').getroot()
  records = []
  for case in selected:
    record = copy.deepcopy(case)
    packet = copy.deepcopy(baseline)
    description = packet.find('.//' + RDF + 'Description')
    for key, value in case['parameters'].items():
      for old in list(description):
        if old.tag == CRS + key: description.remove(old)
      description.attrib.pop(CRS + key, None)
      child = ET.SubElement(description, CRS + key)
      if isinstance(value, list):
        sequence = ET.SubElement(child, RDF + 'Seq')
        for item in value: ET.SubElement(sequence, RDF + 'li').text = str(item)
      else: child.text = str(value)
    settings = output / 'settings' / (case['id'] + '.xmp')
    settings.parent.mkdir(exist_ok=True)
    settings.write_bytes(ET.tostring(packet, encoding='utf-8', xml_declaration=True))
    record.update(input=str(sources / (case['sourceID'] + '.tif')), settings=str(settings),
                  prepared=str(output / 'inputs' / (case['id'] + '.tiff')))
    record['inputSHA256'] = digest(Path(record['input']))
    record['settingsSHA256'] = digest(settings)
    records.append(record)
  base_cases = {(c['sourceID'], json.dumps(c['parameters'], sort_keys=True)): c for c in records if c['repeat'] == 0}
  for record in records:
    if record['repeat']:
      original = base_cases[(record['sourceID'], json.dumps(record['parameters'], sort_keys=True))]
      require(record['settingsSHA256'] == original['settingsSHA256'], 'Repeat changed authored settings')
      record['reuseID'] = original['id']
      record['prepared'] = original['prepared']
  manifest = dict(schema=1, edition=edition,
                  catalog=str(catalog.resolve()), planSHA256=plan_hash,
                  baselineSHA256=digest(ROOT/'acquisition/neutral.xmp'),
                  generatorSHA256=digest(ROOT/'generators/chart-suite.swift'),
                  exporterSHA256=digest(ROOT/'acquisition/ReferenceExporter.lrplugin/Run.lua'), cases=records)
  write(output/'cases.json', manifest)
  write(output/'embedding-cases.json', {'cases': [c for c in records if not c.get('reuseID')]})
  subprocess.run([str(tool('embed-inputs')), str(output/'embedding-cases.json')], check=True)
  proof = read(output/'inputs.json')
  by_id = {c['id']: c for c in proof}
  for record in records:
    if record.get('reuseID'):
      proof.append(dict(by_id[record['reuseID']], id=record['id'], exportedFromCaseID=record['reuseID']))
  write(output/'inputs.json', proof)
  plugin = output / 'GradingKitCapture.lrplugin'
  shutil.copytree(ROOT/'acquisition/ReferenceExporter.lrplugin', plugin)
  info = plugin/'Info.lua'
  info.write_text(info.read_text().replace('org.brightroom.gradingkit.reference-exporter',
      'org.brightroom.gradingkit.' + hashlib.sha256(str(output).encode()).hexdigest()[:12]))
  rows = []
  for record in records:
    prepared = Path(record['prepared'])
    rows.append('    { id = %s, input = %s, sha256 = %s, reuseID = %s },' % (
      lua_string(record['id']), lua_string(str(prepared)), lua_string(digest(prepared)),
      lua_string(record['reuseID']) if record.get('reuseID') else 'nil'))
  (plugin/'Job.lua').write_text('return {\n  catalog = %s,\n  inputs = %s,\n  output = %s,\n  cases = {\n%s\n  },\n}\n' % (
      lua_string(str(catalog.resolve())), lua_string(str(output/'inputs')),
      lua_string(str(output/'exports')), '\n'.join(rows)))
  print(json.dumps({'cases': len(records), 'plugin': str(plugin), 'catalog': str(catalog.resolve()),
                    'exports': str(output/'exports')}, indent=2))


def normalized(text):
  text = (text or '').strip()
  if text.lower() in ['true', 'false']: return text.lower()
  if ',' in text: return ','.join(normalized(x) for x in text.split(','))
  try: return str(Decimal(text).normalize())
  except InvalidOperation: return text


def settings(data):
  description = ET.fromstring(data).find('.//' + RDF + 'Description')
  require(description is not None, 'Missing root XMP description')
  result = {k[len(CRS):]: normalized(v) for k,v in description.attrib.items() if k.startswith(CRS)}
  for child in description:
    if child.tag.startswith(CRS):
      result[child.tag[len(CRS):]] = [normalized(n.text) for n in child.iter(RDF+'li')] if len(child) else normalized(child.text)
  return result


IDENTITY = ['0,0', '255,255']
IGNORED = {'AlreadyApplied', 'RawFileName', 'Version', 'CompatibleVersion', 'CameraProfileDigest'}
DEPENDENTS = {
  'Sharpness': ['SharpenRadius', 'SharpenDetail', 'SharpenEdgeMasking'],
  'LuminanceSmoothing': ['LuminanceNoiseReductionDetail', 'LuminanceNoiseReductionContrast'],
  'ColorNoiseReduction': ['ColorNoiseReductionDetail', 'ColorNoiseReductionSmoothness'],
  'PostCropVignetteAmount': ['PostCropVignetteStyle', 'PostCropVignetteMidpoint', 'PostCropVignetteFeather',
                           'PostCropVignetteRoundness', 'PostCropVignetteHighlightContrast'],
}


def omitted_inactive_settings(expected, actual):
  inactive = set()
  for amount, dependent in DEPENDENTS.items():
    if expected.get(amount) == actual.get(amount) == '0':
      inactive.update(k for k in dependent if k not in actual)
  if expected.get('ToneCurvePV2012') == actual.get('ToneCurvePV2012') == IDENTITY and 'CurveRefineSaturation' not in actual:
    inactive.add('CurveRefineSaturation')
  # Adobe limits vignette Highlights to negative Amount in styles 1/2.
  # https://helpx.adobe.com/lightroom-classic/desktop/process-and-develop-photos/retouch-photos.html
  highlight = 'PostCropVignetteHighlightContrast'
  if highlight not in actual and expected.get(highlight) == '0':
    if Decimal(expected.get('PostCropVignetteAmount', '0')) >= 0 or expected.get('PostCropVignetteStyle') == '3':
      inactive.add(highlight)
  return inactive


def mismatches(expected, actual):
  inactive = omitted_inactive_settings(expected, actual)
  return {k: [v, actual.get(k)] for k,v in expected.items()
          if k not in IGNORED | inactive and actual.get(k) != v}


def export_path(run, case):
  if case.get('reuseID'):
    return run/'exports'/case['id']/(case['reuseID']+'.tif')
  return run/'exports'/(case['id']+'.tif')


def register(run, study):
  require(study.replace('-', '').replace('_', '').isalnum(), 'Use a simple study name')
  destination = ROOT / 'studies' / study
  require(not destination.exists(), 'Study exists; do not replace frozen evidence')
  manifest = read(run/'cases.json')
  plan, plan_hash = acquisition_plan(manifest['edition'])
  require(manifest['planSHA256'] == plan_hash, 'Acquisition plan changed')
  require(manifest['baselineSHA256'] == digest(ROOT/'acquisition/neutral.xmp'), 'Baseline changed')
  cases = manifest['cases']
  planned = {c['id']: c for c in plan['cases']}
  require(len({c['id'] for c in cases}) == len(cases), 'Duplicate acquisition case')
  for case in cases:
    require(case['id'] in planned and all(case.get(k) == v for k,v in planned[case['id']].items()), 'Case differs from frozen plan')
  if manifest['edition'] != 'gk3-smoke':
    require({c['id'] for c in cases} == set(planned), 'Full acquisition is incomplete')
  log = (run/'exports/acquisition.log').read_text()
  require(f'complete\t{len(cases)}\n' in log and 'failed\t' not in log, 'Acquisition is not complete')
  index = 1
  while (run/f'inspection-{index:03d}').exists(): index += 1
  inspection = run/f'inspection-{index:03d}'
  inspection.mkdir()
  images = {}
  for start in range(0, len(cases), 100):
    out = inspection/str(start)
    paths = [export_path(run, c) for c in cases[start:start+100]]
    require(all(p.is_file() for p in paths), 'Missing Lightroom exports')
    subprocess.run([str(tool('inspect')), str(out), *map(str, paths)], check=True)
    for case, row in zip(cases[start:start+100], read(out/'images.json'), strict=True): images[case['id']] = row
  inputs = {row['id']: row for row in read(run/'inputs.json')}
  audit = {}
  actual_by_id = {}
  for case in cases:
    identity = case['id']
    require(digest(Path(case['input'])) == case['inputSHA256'], 'Source input changed')
    require(digest(Path(case['settings'])) == case['settingsSHA256'], 'Authored settings changed')
    require(digest(Path(case['prepared'])) == inputs[identity]['fileSHA256'], 'Prepared TIFF changed')
    row = images[identity]
    require(digest(Path(row['input'])) == row['sha256'] and digest(Path(row['metadata'])) == row['metadataSHA256']
            and digest(Path(row['icc'])) == row['iccSHA256'], 'Inspection evidence changed')
    require(row['bits'] == 16 and row['profile'] == 'ProPhoto RGB' and row['alphaInfo'] == 0,
            f'Wrong export precision/profile/alpha: {identity}')
    require((row['width'], row['height']) == (inputs[identity]['width'], inputs[identity]['height']), 'Resized export')
    expected = settings(Path(case['settings']).read_bytes())
    actual = settings(Path(row['metadata']).read_bytes())
    require(actual.get('AlreadyApplied') == 'true', 'Reference settings were not applied')
    actual_by_id[identity] = actual
    delta = mismatches(expected, actual)
    creator = ET.fromstring(Path(row['metadata']).read_bytes()).find('.//{http://ns.adobe.com/xap/1.0/}CreatorTool')
    inactive_requested = []
    if 'PostCropVignetteHighlightContrast' in case['parameters']:
      if Decimal(expected['PostCropVignetteAmount']) >= 0 or expected.get('PostCropVignetteStyle') == '3':
        inactive_requested.append('PostCropVignetteHighlightContrast')
    audit[identity] = dict(omittedInactiveSettings=sorted(omitted_inactive_settings(expected, actual)),
                           inactiveRequestedControls=inactive_requested, creator=creator.text if creator is not None else None, status='authored-target-confirmed' if not delta else 'resolved-different',
                           requestedVsExported=delta, captureVersion=actual.get('Version'),
                           processVersion=actual.get('ProcessVersion'))
  # Every new control emitted by this Lightroom version must stay at its neutral value.
  neutrals = {c['sourceID']: actual_by_id[c['id']] for c in cases if not c['parameters']}
  baseline_keys = set(settings((ROOT/'acquisition/neutral.xmp').read_bytes()))
  for case in cases:
    actual = actual_by_id[case['id']]
    neutral = neutrals[case['sourceID']]
    extra = {k: [neutral.get(k), actual.get(k)] for k in set(neutral) | set(actual)
             if k not in baseline_keys | IGNORED | set(case['parameters']) and neutral.get(k) != actual.get(k)}
    # Inactive dependent controls appear only when their owning effect is active.
    inactive_keys = {k for owner, keys in DEPENDENTS.items() for k in keys if owner in case['parameters']}
    extra = {k:v for k,v in extra.items() if k not in inactive_keys}
    if extra:
      audit[case['id']]['unexpectedOutputChanges'] = extra
      audit[case['id']]['status'] = 'resolved-different'
  write(run/'audit.json', audit)
  bad = [k for k,v in audit.items() if v['status'] != 'authored-target-confirmed']
  require(not bad, f'{len(bad)} cases differ from requested settings; see {run}/audit.json. No corpus data was changed')
  capture_versions = {a['captureVersion'] for a in audit.values()}
  require(len(capture_versions) == 1 and None not in capture_versions, 'Missing or mixed Camera Raw versions')
  catalog = read(ROOT/'catalog.json')
  require(not any(s['id'] == study for s in catalog['studies']), 'Study already in catalog')
  exported_cases, references, paths = [], [], {}
  def asset(path):
    name = 'assets/' + digest(path) + path.suffix.lower()
    paths[name] = path
    return name
  for case in cases:
    identity = case['id']; row = images[identity]
    portable = {k:v for k,v in case.items() if k not in ['prepared', 'input', 'settings']}
    portable.update(input=asset(Path(case['input'])), settings=asset(Path(case['settings'])))
    exported_cases.append(portable)
    info = {k:v for k,v in row.items() if k not in ['input', 'metadata', 'icc']}
    info['metadata'] = asset(Path(row['metadata']))
    references.append(dict(id=identity, kind='chart', group=case['group'], reference=asset(Path(row['input'])),
        referenceSHA256=row['sha256'], settingsSHA256=case['settingsSHA256'], inspection=info,
        resolvedSettings=actual_by_id[identity], outputICC={'path': asset(Path(row['icc'])), 'sha256': row['iccSHA256']}))
  for name, path in paths.items():
    dest = ROOT/name
    if not dest.exists(): shutil.copyfile(path, dest)
    require(digest(dest) == Path(name).stem, 'Stored asset mismatch')
    catalog['assets'][name] = {'bytes': dest.stat().st_size, 'sha256': Path(name).stem}
  write(destination/'cases.json', {'packVersion': 1, 'cases': exported_cases})
  write(destination/'references.json', {'packVersion': 1, 'export': {'format': 'TIFF', 'bits': 16, 'profile': 'ProPhoto RGB',
        'resize': False, 'outputSharpening': False, 'watermark': False, 'HDR': False}, 'references': references})
  write(destination/'case-audit.json', audit)
  write(destination/'parent-pairs.json', [{'case': c['id'], 'parent': c['parentID'], 'source': c['sourceID'],
        'split': c['split'], 'caseStatus': audit[c['id']]['status'], 'parentStatus': audit[c['parentID']]['status']}
        for c in cases if c['parentID']])
  write(destination/'provenance.json', {'edition': manifest['edition'], 'planSHA256': manifest['planSHA256'],
        'baselineSHA256': manifest['baselineSHA256'],
        'generatorSHA256': manifest['generatorSHA256'], 'exporterSHA256': manifest['exporterSHA256'],
        'cameraRawVersion': next(iter(capture_versions)),
        'processVersion': '15.4', 'acquisitionLogSHA256': digest(run/'exports/acquisition.log'),
        'inputProof': {c['id']: inputs[c['id']] for c in cases}})
  # Keep portable input proof, not machine-local paths.
  provenance = read(destination/'provenance.json')
  for row in provenance['inputProof'].values(): row.pop('path', None)
  write(destination/'provenance.json', provenance)
  catalog['studies'].append({'id': study, 'cases': len(cases), 'assets': sorted(paths), 'roles': sorted({c['role'] for c in cases})})
  catalog['caseRegistrations'] += len(cases)
  catalog['assetBytes'] = sum(a['bytes'] for a in catalog['assets'].values())
  write(ROOT/'catalog.json', catalog)
  subprocess.run([sys.executable, str(ROOT/'scripts/references.py'), 'verify'], check=True)
  print(f'Registered {len(cases)} audited Lightroom exports as {study}')


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  commands = parser.add_subparsers(dest='command', required=True)
  prep = commands.add_parser('prepare'); prep.add_argument('output', type=Path)
  prep.add_argument('--catalog', required=True, type=Path)
  subset = prep.add_mutually_exclusive_group()
  prep.set_defaults(edition='gk3-sdr')
  subset.add_argument('--smoke', dest='edition', action='store_const', const='gk3-smoke')
  for edition, (option, _) in CHART_STUDIES.items():
    subset.add_argument(option, dest='edition', action='store_const', const=edition)
  reg = commands.add_parser('register'); reg.add_argument('run', type=Path); reg.add_argument('--study', required=True)
  args = parser.parse_args()
  if args.command == 'prepare': prepare(args.output, args.catalog, args.edition)
  else: register(args.run.resolve(), args.study)

if __name__ == '__main__': main()
