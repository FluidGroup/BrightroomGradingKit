#!/usr/bin/env python3
"""Check the kernels under Tuist's external-package integration (runtime.md,
"Tuist external packages"). Needs mise.toml's `tuist` on PATH.

1. tools/TuistHost/Tuist/Package.swift holds runtime.md's settings verbatim.
2. A native build writes what every installed calculation renders on macOS
   (InstalledOutputTests).
3. The Tuist host builds the public integration tests against the package and
   runs them on macOS and on the iOS Simulator destination given.
4. The default library of each Tuist build holds the plugin library's kernels.
5. On macOS the Tuist build renders exactly the native build's pixels.

Usage: mise exec -- python3 scripts/test-tuist-host.py '<iOS Simulator destination>'
Outputs and DerivedData go to .tmp/tuist-host.
"""
import array
import difflib
import os
from pathlib import Path
import shutil
import subprocess
import sys


root = Path(__file__).resolve().parents[1]
host = root / 'tools/TuistHost'
work = root / '.tmp/tuist-host'
derived_data = work / 'DerivedData'
products = derived_data / 'Build/Products'
# What Tuist writes into this package, which the host uses by path.
generated = [root / 'BrightroomGradingKit.xcodeproj', root / 'Derived']


def run(arguments, cwd=root, **environment):
  print('$', ' '.join(arguments), flush=True)
  subprocess.run(arguments, cwd=cwd, env=dict(os.environ, **environment), check=True)


def output(arguments):
  return subprocess.run(arguments, cwd=root, capture_output=True, text=True, check=True).stdout


def settings(lines):
  """From `let packageSettings` to its closing parenthesis."""
  start = lines.index('let packageSettings = PackageSettings(')
  return lines[start:lines.index(')', start) + 1]


def documented_settings():
  lines = (root / 'runtime.md').read_text().splitlines()
  start = lines.index('```swift', lines.index('## Tuist external packages')) + 1
  return lines[start:lines.index('```', start)]


def kernels(library):
  symbols = [line.split() for line in output(['xcrun', 'metal-nm', str(library)]).splitlines()]
  return {symbol[2] for symbol in symbols if len(symbol) == 3 and symbol[1] == 'T'}


def plugin_library(name):
  bin_path = Path(output(['swift', 'build', '--show-bin-path']).strip())
  return min(bin_path.rglob(f'{name}.metallib'), key=lambda path: len(path.parts))


def default_library(configuration):
  framework = products / configuration / 'BrightroomGradingKit.framework'
  return next(framework.rglob('default.metallib'))


def test_host(destination, **environment):
  run([
    'xcodebuild', 'test', '-workspace', 'TuistHost.xcworkspace', '-scheme', 'TuistHostTests',
    '-destination', destination, '-derivedDataPath', str(derived_data),
    '-parallel-testing-enabled', 'NO', '-test-timeouts-enabled', 'YES',
    '-default-test-execution-time-allowance', '180', '-collect-test-diagnostics', 'never',
    '-skipMacroValidation', '-skipPackagePluginValidation',
  ], cwd=host, **environment)


def compare_outputs(native, tuist):
  names = sorted(path.name for path in native.glob('*.f32'))
  if not names or names != sorted(path.name for path in tuist.glob('*.f32')):
    raise SystemExit(f'Different outputs: {names} natively, {sorted(path.name for path in tuist.glob("*.f32"))} under Tuist')
  for name in names:
    if (native / name).read_bytes() == (tuist / name).read_bytes():
      continue
    lhs, rhs = array.array('f'), array.array('f')
    lhs.frombytes((native / name).read_bytes())
    rhs.frombytes((tuist / name).read_bytes())
    difference = max(abs(a - b) for a, b in zip(lhs, rhs)) if len(lhs) == len(rhs) else 'different sizes'
    raise SystemExit(f'{name} differs under Tuist: {difference}')
  print(f'{len(names)} calculations render the same pixels natively and under Tuist', flush=True)


def main():
  if len(sys.argv) != 2:
    raise SystemExit(__doc__)
  ios_destination = sys.argv[1]

  host_settings = settings((host / 'Tuist/Package.swift').read_text().splitlines())
  if host_settings != documented_settings():
    diff = '\n'.join(difflib.unified_diff(documented_settings(), host_settings, 'runtime.md', 'tools/TuistHost', lineterm=''))
    raise SystemExit(f'The host settings are not runtime.md\'s:\n{diff}')

  native, tuist = work / 'native-macos', work / 'tuist-macos'
  for directory in (native, tuist):
    shutil.rmtree(directory, ignore_errors=True)
  run(['swift', 'test', '--filter', 'InstalledOutputTests'], GRADINGKIT_OUTPUT_DIRECTORY=str(native))

  existing = [path for path in generated if path.exists()]
  try:
    run(['tuist', 'install'], cwd=host, TUIST_STATS_OPT_OUT='1')
    run(['tuist', 'generate', '--no-open'], cwd=host, TUIST_STATS_OPT_OUT='1')
    test_host('platform=macOS', TEST_RUNNER_GRADINGKIT_OUTPUT_DIRECTORY=str(tuist))
    test_host(ios_destination)
  finally:
    for path in generated:
      if path not in existing:
        shutil.rmtree(path, ignore_errors=True)

  for configuration, plugin in [('Debug', 'GradingKernels-macos'), ('Debug-iphonesimulator', 'GradingKernels-simulator')]:
    expected, actual = kernels(plugin_library(plugin)), kernels(default_library(configuration))
    if not expected or actual != expected:
      raise SystemExit(f'{configuration} default library kernels differ from {plugin}: '
        f'missing {sorted(expected - actual)}, extra {sorted(actual - expected)}')
    print(f'{configuration}: the default library holds the {len(expected)} kernels of {plugin}', flush=True)

  compare_outputs(native, tuist)


if __name__ == '__main__':
  main()
