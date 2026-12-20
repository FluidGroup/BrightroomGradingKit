"""Exercise registration with frozen historical exports, never a new Adobe capture."""
from pathlib import Path
from collections import Counter
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/'scripts'))
import acquire
import contrast_plan
import curve_primary_plan
import light_plan


class ChartPlanTests(unittest.TestCase):
  def test_plan_matches_registered_cases_and_preserves_the_split(self):
    for edition, counts in [
        (curve_primary_plan.EDITION, dict(calibration=182, validation=57, control=2)),
        (contrast_plan.EDITION, dict(calibration=146, validation=46, control=71)),
        (contrast_plan.METER, dict(calibration=82, validation=24, control=94)),
        (light_plan.EDITION, dict(calibration=435, validation=114, control=21)),
    ]:
      with self.subTest(edition=edition):
        self.check_plan(edition, counts)

  def check_plan(self, edition, counts):
    plan, checksum = acquire.acquisition_plan(edition)
    study = REPO / 'studies' / edition
    provenance = acquire.read(study / 'provenance.json')
    self.assertEqual(checksum, provenance['planSHA256'])
    records = acquire.read(study / 'cases.json')['cases']
    registered = {c['id']: c for c in records}
    self.assertEqual(len(records), len(registered))
    self.assertEqual(set(registered), {c['id'] for c in plan['cases']})
    self.assertEqual(Counter(c['role'] for c in records), counts)
    inputs = {}
    for case in plan['cases']:
      record = registered[case['id']]
      self.assertEqual(case, {key: record[key] for key in case})
      inputs.setdefault(case['split'], set()).add(record['inputSHA256'])
      if case['role'] == 'control':
        self.assertIsNone(case['parentID'])
        self.assertEqual({}, case['parameters'])
      else:
        neutral = registered[case['parentID']]
        self.assertEqual(neutral['role'], 'control')
        self.assertEqual(neutral['split'], case['role'])
        self.assertEqual(neutral['inputSHA256'], record['inputSHA256'])
    self.assertTrue(inputs['calibration'].isdisjoint(inputs['validation']))


class RegistrationTests(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.inspect = acquire.tool('inspect')

  def setUp(self):
    self.temp = tempfile.TemporaryDirectory()
    self.root = Path(self.temp.name)
    self.run = self.root/'run'
    self.run.mkdir()
    (self.run/'exports').mkdir()
    (self.root/'assets').mkdir()
    (self.root/'scripts').mkdir()
    shutil.copyfile(REPO/'scripts/references.py', self.root/'scripts/references.py')
    acquire.ROOT = self.root
    self.original_tool = acquire.tool
    acquire.tool = lambda name: self.inspect
    old_cases = acquire.read(REPO/'studies/replay--basic/cases.json')['cases']
    old_refs = {r['id']: r for r in acquire.read(REPO/'studies/replay--basic/references.json')['references']}
    selected = [next(c for c in old_cases if c['id'] == identity) for identity in ['v2-chart-neutral', 'v2-chart-Exposure2012-1']]
    proof, cases, planned = [], [], []
    for old in selected:
      expected = dict(id=old['id'], kind='chart', sourceID='rgb-chart', group=old['group'],
                      parameters=old['parameters'], role=old['role'], split='calibration', repeat=0,
                      parentID=None if old['id'].endswith('neutral') else 'v2-chart-neutral')
      planned.append(expected)
      case = dict(expected, input=str(REPO/old['input']), settings=str(REPO/old['settings']),
                  prepared=str(REPO/old['input']), inputSHA256=old['inputSHA256'], settingsSHA256=old['settingsSHA256'])
      cases.append(case)
      ref = old_refs[old['id']]
      shutil.copyfile(REPO/ref['reference'], self.run/'exports'/(old['id']+'.tif'))
      proof.append({'id': old['id'], 'fileSHA256': old['inputSHA256'],
                    'width': ref['inspection']['width'], 'height': ref['inspection']['height']})
    acquire.write(self.root/'acquisition/plan.json', {'cases': planned})
    baseline = self.root/'acquisition/neutral.xmp'
    shutil.copyfile(REPO/selected[0]['settings'], baseline)
    acquire.write(self.root/'catalog.json', {'schema': 1, 'studies': [], 'assets': {}, 'caseRegistrations': 0, 'assetBytes': 0})
    acquire.write(self.run/'cases.json', {'edition': 'gk3-sdr', 'cases': cases,
        'planSHA256': acquire.digest(self.root/'acquisition/plan.json'),
        'baselineSHA256': acquire.digest(baseline), 'generatorSHA256': 'fixture', 'exporterSHA256': 'fixture'})
    acquire.write(self.run/'inputs.json', proof)
    (self.run/'exports/acquisition.log').write_text('fixture: historical outputs, no new capture\ncomplete\t2\n')

  def tearDown(self):
    acquire.ROOT = REPO
    acquire.tool = self.original_tool
    self.temp.cleanup()

  def test_historical_exports_register_portably(self):
    acquire.register(self.run, 'historical-fixture')
    study = self.root/'studies/historical-fixture'
    documents = (study/'cases.json').read_text() + (study/'references.json').read_text()
    self.assertNotIn(str(REPO), documents)
    self.assertNotIn(str(self.run), documents)
    self.assertEqual(acquire.read(self.root/'catalog.json')['caseRegistrations'], 2)

  def test_inspection_keeps_duplicate_export_basenames_separate(self):
    images = []
    for index, identity in enumerate(['v2-chart-neutral', 'v2-chart-Exposure2012-1']):
      dest = self.run/str(index)/'same-name.tif'
      dest.parent.mkdir()
      shutil.copyfile(self.run/'exports'/(identity+'.tif'), dest)
      images.append(dest)
    output = self.run/'duplicate-name-inspection'
    subprocess.run([str(self.inspect), str(output), *map(str, images)], check=True)
    records = acquire.read(output/'images.json')
    self.assertNotEqual(records[0]['metadata'], records[1]['metadata'])
    for row in records:
      self.assertEqual(acquire.digest(Path(row['metadata'])), row['metadataSHA256'])
      self.assertEqual(acquire.digest(Path(row['icc'])), row['iccSHA256'])

  def test_neutral_export_substituted_for_exposure_is_rejected(self):
    shutil.copyfile(self.run/'exports/v2-chart-neutral.tif', self.run/'exports/v2-chart-Exposure2012-1.tif')
    with self.assertRaisesRegex(ValueError, 'differ from requested settings'):
      acquire.register(self.run, 'rejected')
    self.assertEqual(acquire.read(self.root/'catalog.json')['studies'], [])
    self.assertFalse((self.root/'studies/rejected').exists())

  def test_verifier_rejects_cross_bound_output_metadata(self):
    acquire.register(self.run, 'historical-fixture')
    file = self.root/'studies/historical-fixture/references.json'
    document = acquire.read(file)
    first, second = document['references']
    first['inspection']['metadata'] = second['inspection']['metadata']
    acquire.write(file, document)
    result = subprocess.run([sys.executable, str(self.root/'scripts/references.py'), 'verify'], capture_output=True, text=True)
    self.assertNotEqual(result.returncode, 0)
    self.assertIn('metadata hash differs', result.stderr)

  def test_only_inactive_zero_vignette_highlights_may_be_omitted(self):
    expected = {'PostCropVignetteAmount': '-50', 'PostCropVignetteStyle': '3', 'PostCropVignetteHighlightContrast': '0'}
    actual = {'PostCropVignetteAmount': '-50', 'PostCropVignetteStyle': '3'}
    self.assertFalse(acquire.mismatches(expected, actual))
    self.assertIn('PostCropVignetteHighlightContrast', acquire.omitted_inactive_settings(expected, actual))
    self.assertIn('PostCropVignetteHighlightContrast', acquire.mismatches(dict(expected, PostCropVignetteStyle='1'), dict(actual, PostCropVignetteStyle='1')))
    self.assertIn('PostCropVignetteHighlightContrast', acquire.mismatches(dict(expected, PostCropVignetteHighlightContrast='75'), actual))

  def test_changed_plan_case_is_rejected_before_inspection(self):
    manifest = acquire.read(self.run/'cases.json')
    manifest['cases'][1]['parameters'] = {'Exposure2012': 2}
    acquire.write(self.run/'cases.json', manifest)
    with self.assertRaisesRegex(ValueError, 'differs from frozen plan'):
      acquire.register(self.run, 'rejected')
    self.assertEqual(acquire.read(self.root/'catalog.json')['studies'], [])


if __name__ == '__main__': unittest.main()
