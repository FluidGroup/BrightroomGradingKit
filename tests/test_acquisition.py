"""Exercise registration with frozen historical exports, never a new Adobe capture."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/'scripts'))
import acquire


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

  def test_neutral_export_substituted_for_exposure_is_rejected(self):
    shutil.copyfile(self.run/'exports/v2-chart-neutral.tif', self.run/'exports/v2-chart-Exposure2012-1.tif')
    with self.assertRaisesRegex(ValueError, 'differ from requested settings'):
      acquire.register(self.run, 'rejected')
    self.assertEqual(acquire.read(self.root/'catalog.json')['studies'], [])
    self.assertFalse((self.root/'studies/rejected').exists())

  def test_changed_plan_case_is_rejected_before_inspection(self):
    manifest = acquire.read(self.run/'cases.json')
    manifest['cases'][1]['parameters'] = {'Exposure2012': 2}
    acquire.write(self.run/'cases.json', manifest)
    with self.assertRaisesRegex(ValueError, 'differs from frozen plan'):
      acquire.register(self.run, 'rejected')
    self.assertEqual(acquire.read(self.root/'catalog.json')['studies'], [])


if __name__ == '__main__': unittest.main()
