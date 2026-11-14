#!/usr/bin/env python3
"""Import synthetic references, verify their bytes, and materialize replay directories."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ASSET = re.compile(r'assets/([a-f0-9]{64})\.(tif|xmp|icc)')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n')


def assets(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from assets(child)
    elif isinstance(value, list):
        for child in value:
            yield from assets(child)
    elif isinstance(value, str) and value.startswith('assets/'):
        if not ASSET.fullmatch(value):
            raise ValueError(f'Unexpected asset path: {value}')
        yield value


def import_data(source):
    if (ROOT / 'catalog.json').exists() or (ROOT / 'assets').exists():
        raise ValueError('Import into a fresh checkout; do not overwrite a frozen dataset')
    archives = sorted((source / 'replay').glob('*.zip')) + sorted((source / 'previous/packs').glob('*.zip'))
    if not archives:
        raise ValueError('Expected an extracted lightroom-agent-v2 directory')
    pairs = json.loads((source / 'evidence/parent-pairs.json').read_text())
    for name in ['previous-single-pairs.json', 'previous-mixer-pairs.json']:
        pairs.extend(json.loads((source / 'evidence' / name).read_text()))
    audit = json.loads((source / 'evidence/case-audit.json').read_text())
    catalog = {'schema': 1, 'selection': 'kind=chart; original roles/splits retained', 'studies': [], 'excluded': []}
    inventory = {}
    for archive in archives:
        relative = archive.relative_to(source).as_posix()
        with zipfile.ZipFile(archive) as z:
            cases_doc = json.loads(z.read('cases.json'))
            refs_doc = json.loads(z.read('references.json'))
            cases = [c for c in cases_doc['cases'] if c.get('kind') == 'chart']
            if not cases:
                catalog['excluded'].append({'archive': relative, 'reason': 'no synthetic chart cases'})
                continue
            ids = {c['id'] for c in cases}
            refs = [r for r in refs_doc['references'] if r['id'] in ids]
            if len(refs) != len(cases) or len(ids) != len(cases):
                raise ValueError(f'Missing or duplicate registration: {relative}')
            by_id = {r['id']: r for r in refs}
            for c in cases:
                if c['settingsSHA256'] != by_id[c['id']]['settingsSHA256']:
                    raise ValueError(f'Settings mismatch: {c["id"]}')
            cases_doc = dict(cases_doc, cases=cases)
            refs_doc = dict(refs_doc, references=refs)
            used = sorted(set(assets([cases_doc, refs_doc])))
            for name in used:
                match = ASSET.fullmatch(name)
                dest = ROOT / name
                if not dest.exists():
                    dest.parent.mkdir(exist_ok=True)
                    with z.open(name) as src, dest.open('xb') as out:
                        shutil.copyfileobj(src, out)
                    if digest(dest) != match[1]:
                        raise ValueError(f'Asset hash mismatch: {relative}: {name}')
                    inventory[name] = {'sha256': match[1], 'bytes': dest.stat().st_size}
            study = relative.removesuffix('.zip').replace('/', '--')
            directory = ROOT / 'studies' / study
            write_json(directory / 'cases.json', cases_doc)
            write_json(directory / 'references.json', refs_doc)
            selected_pairs = [p for p in pairs if p['case'] in ids and p.get('pack', relative) == relative]
            # Parents must remain in the selected study to make replay self-contained.
            if any(p['parent'] not in ids for p in selected_pairs):
                raise ValueError(f'Parent missing after selection: {relative}')
            write_json(directory / 'parent-pairs.json', selected_pairs)
            write_json(directory / 'case-audit.json', {k: v for k, v in audit.items() if k in ids})
            # Preserve upstream registration hash as provenance, not as a hash of our filtered file.
            write_json(directory / 'provenance.json', {
                'archive': relative, 'archiveSHA256': digest(archive),
                'originalCasesSHA256': hashlib.sha256(z.read('cases.json')).hexdigest(),
                'originalReferencesSHA256': hashlib.sha256(z.read('references.json')).hexdigest(),
                'selection': 'kind=chart', 'upstreamRegistrationSHA256': cases_doc.get('registrationSHA256'),
            })
            catalog['studies'].append({'id': study, 'cases': len(cases), 'assets': used,
                                      'roles': sorted({c.get('role', 'unspecified') for c in cases})})
    catalog['assets'] = inventory
    catalog['assetBytes'] = sum(a['bytes'] for a in inventory.values())
    catalog['caseRegistrations'] = sum(s['cases'] for s in catalog['studies'])
    write_json(ROOT / 'catalog.json', catalog)
    print(f"Imported {len(catalog['studies'])} studies, {catalog['caseRegistrations']} registrations, "
          f"{len(inventory)} assets, {catalog['assetBytes']:,} bytes")


def verify():
    catalog = json.loads((ROOT / 'catalog.json').read_text())
    expected = set(catalog['assets'])
    actual = {p.relative_to(ROOT).as_posix() for p in (ROOT / 'assets').iterdir() if p.is_file()}
    if expected != actual:
        raise ValueError('Asset inventory differs from disk')
    for name, entry in catalog['assets'].items():
        if not ASSET.fullmatch(name) or digest(ROOT / name) != entry['sha256'] or (ROOT / name).stat().st_size != entry['bytes']:
            raise ValueError(f'Asset mismatch: {name}')
    registrations = 0
    for study in catalog['studies']:
        directory = ROOT / 'studies' / study['id']
        cases_doc = json.loads((directory / 'cases.json').read_text())
        refs_doc = json.loads((directory / 'references.json').read_text())
        cases = cases_doc['cases']; refs = refs_doc['references']
        ids = {c['id'] for c in cases}
        if len(ids) != len(cases) or ids != {r['id'] for r in refs} or len(refs) != len(cases):
            raise ValueError('Case/reference coverage mismatch')
        if any(c.get('kind') != 'chart' for c in cases):
            raise ValueError('Non-chart case in synthetic dataset')
        by_id = {r['id']: r for r in refs}
        for c in cases:
            ref = by_id[c['id']]
            if c['settingsSHA256'] != ref['settingsSHA256']:
                raise ValueError('Settings hashes differ')
            for key, row in [('input', c), ('settings', c), ('reference', ref)]:
                if ASSET.fullmatch(row[key])[1] != row[key+'SHA256']:
                    raise ValueError('Registration hash differs from asset name')
        needed = set(assets([cases_doc, refs_doc]))
        if needed != set(study['assets']) or not needed <= expected:
            raise ValueError('Study assets differ from inventory')
        pairs = json.loads((directory / 'parent-pairs.json').read_text())
        if any(p['case'] not in ids or p['parent'] not in ids for p in pairs):
            raise ValueError('Missing pair endpoint')
        if study['cases'] != len(cases):
            raise ValueError('Study count differs')
        registrations += len(cases)
    if registrations != catalog['caseRegistrations'] or sum(a['bytes'] for a in catalog['assets'].values()) != catalog['assetBytes']:
        raise ValueError('Catalog totals differ')
    print(f'Verified {registrations} registrations and {len(expected)} asset hashes; synthetic only')


def materialize(study, output):
    catalog = json.loads((ROOT / 'catalog.json').read_text())
    entry = next(s for s in catalog['studies'] if s['id'] == study)
    output.mkdir(parents=True, exist_ok=False)
    for name in ['cases.json', 'references.json']:
        shutil.copyfile(ROOT / 'studies' / study / name, output / name)
    for name in entry['assets']:
        src = ROOT / name
        if digest(src) != catalog['assets'][name]['sha256']:
            raise ValueError(f'Asset mismatch: {name}')
        dest = output / name
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(src, dest)
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    imp = commands.add_parser('import'); imp.add_argument('source', type=Path)
    commands.add_parser('verify')
    mat = commands.add_parser('materialize'); mat.add_argument('study'); mat.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.command == 'import': import_data(args.source)
    elif args.command == 'verify': verify()
    else: materialize(args.study, args.output)

if __name__ == '__main__':
    main()
