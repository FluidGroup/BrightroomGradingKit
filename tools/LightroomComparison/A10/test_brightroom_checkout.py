import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import brightroom_checkout


class CheckoutTests(unittest.TestCase):
  def test_explicit_checkout(self):
    with TemporaryDirectory() as directory:
      root = Path(directory).resolve()
      (root / 'Dev/Brightroom.xcodeproj').mkdir(parents=True)
      with patch.dict(os.environ, {'BRIGHTROOM_CHECKOUT': str(root)}):
        self.assertEqual(brightroom_checkout.brightroom_checkout(), root)

  def test_invalid_override_does_not_fall_back(self):
    with TemporaryDirectory() as directory:
      with patch.dict(os.environ, {'BRIGHTROOM_CHECKOUT': directory}):
        with self.assertRaisesRegex(ValueError, 'Not a Brightroom checkout'):
          brightroom_checkout.brightroom_checkout()

  def test_pinned_dependency_without_cwd_assumptions(self):
    with TemporaryDirectory() as directory:
      root = Path(directory).resolve()
      checkout = root / '.build/checkouts/custom-brightroom'
      (checkout / 'Dev/Brightroom.xcodeproj').mkdir(parents=True)
      (root / '.build/workspace-state.json').write_text(json.dumps({
        'object': {'dependencies': [{
          'packageRef': {'identity': 'brightroom'}, 'subpath': 'custom-brightroom',
        }]},
      }))
      script = root / 'tools/LightroomComparison/brightroom_checkout.py'
      with patch.dict(os.environ, {'BRIGHTROOM_CHECKOUT': ''}), \
           patch.object(brightroom_checkout, '__file__', str(script)):
        self.assertEqual(brightroom_checkout.brightroom_checkout(), checkout)

  def test_missing_build_explains_setup(self):
    with TemporaryDirectory() as directory:
      script = Path(directory) / 'tools/LightroomComparison/brightroom_checkout.py'
      with patch.dict(os.environ, {'BRIGHTROOM_CHECKOUT': ''}), \
           patch.object(brightroom_checkout, '__file__', str(script)):
        with self.assertRaisesRegex(ValueError, 'Build GradingKit first'):
          brightroom_checkout.brightroom_checkout()
