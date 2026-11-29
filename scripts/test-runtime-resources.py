#!/usr/bin/env python3
"""After swift test, verify each required runtime resource fails closed when absent."""
import os
from pathlib import Path
import subprocess


root = Path(__file__).resolve().parents[1]
products = root / '.build/debug'
bundle_name = 'BrightroomGradingKit_BrightroomGradingKit.bundle'
embedded = products / 'BrightroomGradingKitTests.xctest/Contents/Resources' / bundle_name
bundle = embedded if embedded.is_dir() else products / bundle_name
if (bundle / 'Contents/Resources').is_dir():
  bundle = bundle / 'Contents/Resources'
models = [
  'ColorMixerCalibration.lzfse', 'TonalPointCalibration.lzfse',
  'StrongWhitesCalibration.lzfse', 'SaturationCalibration.lzfse', 'VibranceCalibration.lzfse',
  'ColorGradingCalibration.bin', 'HighlightShadowCalibration.json', 'HighlightStrength.bin',
]
for name in ['GradingKernels-macos.metallib', *models]:
  path = bundle / name
  backup = path.with_suffix(path.suffix + '.unavailable')
  if not path.is_file() or backup.exists():
    raise RuntimeError(f'Expected a clean, built resource: {path}')
  if name in models:
    environment = dict(os.environ, GRADING_EXPECT_MISSING_MODEL=name)
    test = 'missingRequiredModelThrowsInsteadOfDelegating'
  else:
    environment = dict(os.environ, GRADING_EXPECT_MISSING_RESOURCE='1')
    test = 'missingRequiredLibraryThrowsInsteadOfDelegating'
  print(f'Testing missing {name}', flush=True)
  path.rename(backup)
  try:
    subprocess.run(['swift', 'test', '--skip-build', '--filter', test],
      cwd=root, env=environment, check=True)
  finally:
    backup.rename(path)
