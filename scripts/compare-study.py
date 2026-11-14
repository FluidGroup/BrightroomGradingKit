#!/usr/bin/env python3
"""Compare host-rendered candidates against a frozen study, without Lightroom."""
import argparse
import json
from pathlib import Path
import subprocess
from acquire import ROOT, read, tool, write

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('study')
parser.add_argument('candidates', type=Path, help='16-bit tagged images named CASE_ID.tif or CASE_ID.png, including parent outputs')
parser.add_argument('output', type=Path, help='new report directory')
parser.add_argument('--case', action='append', dest='case_ids')
args = parser.parse_args()
catalog = read(ROOT/'catalog.json')
entry = next(s for s in catalog['studies'] if s['id'] == args.study)
directory = ROOT/'studies'/entry['id']
cases = read(directory/'cases.json')['cases']
refs = {r['id']: r for r in read(directory/'references.json')['references']}
parents = {p['case']: p['parent'] for p in read(directory/'parent-pairs.json')}
neutrals = {c['inputSHA256']: c['id'] for c in cases if c.get('role') == 'control' or c['id'].endswith('-neutral')}
if args.case_ids and not set(args.case_ids) <= {c['id'] for c in cases}:
  parser.error('Unknown case ID')
args.output.mkdir(parents=True, exist_ok=False)
comparator = tool('compare')


def candidate(identity):
  matches = [args.candidates/(identity+suffix) for suffix in ['.tif', '.png'] if (args.candidates/(identity+suffix)).is_file()]
  if len(matches) != 1: raise ValueError(f'Expected exactly one candidate for {identity}')
  return matches[0]


results = []
for case in cases:
  identity = case['id']
  if args.case_ids and identity not in args.case_ids: continue
  try:
    ref = refs[identity]
    rendered = candidate(identity)
    command = [str(comparator), str(ROOT/ref['reference']), str(rendered), str(args.output/identity)]
    parent = parents.get(identity) or case.get('parentID') or neutrals.get(case['inputSHA256'])
    if parent and parent != identity:
      command.extend([str(ROOT/refs[parent]['reference']), str(candidate(parent))])
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
    metrics = read(args.output/identity/'comparison.json')
    results.append({'id': identity, 'status': 'measured', 'parentID': parent,
                    'absolute': metrics['pixelMaxChannelError'],
                    'comparisonReport': identity+'/comparison.json'})
  except (ValueError, KeyError, subprocess.CalledProcessError) as error:
    results.append({'id': identity, 'status': 'inconclusive', 'reason': str(error)})
write(args.output/'summary.json', {'study': args.study, 'lightroomRequired': False,
    'units': 'Float32 extended-linear Display-P3; diffuse white=1; not perceptual Delta E',
    'results': results, 'measured': sum(r['status'] == 'measured' for r in results),
    'inconclusive': sum(r['status'] != 'measured' for r in results)})
print(json.dumps({'measured': sum(r['status'] == 'measured' for r in results), 'total': len(results),
                  'report': str(args.output/'summary.json')}, indent=2))
if any(r['status'] != 'measured' for r in results): raise SystemExit(2)
