"""Locate build inputs, independently of the research tools' checkout."""
import json
import os
from pathlib import Path


def brightroom_checkout():
  override = os.environ.get('BRIGHTROOM_CHECKOUT')
  if override:
    checkout = Path(override).resolve()
  else:
    build = Path(__file__).resolve().parents[2] / '.build'
    state = build / 'workspace-state.json'
    if not state.is_file():
      raise ValueError('Build GradingKit first or set BRIGHTROOM_CHECKOUT to a Brightroom checkout')
    dependencies = json.loads(state.read_text())['object']['dependencies']
    dependency = next(d for d in dependencies if d['packageRef']['identity'] == 'brightroom')
    checkout = (build / 'checkouts' / dependency['subpath']).resolve()
  if not (checkout / 'Dev/Brightroom.xcodeproj').is_dir():
    raise ValueError(f'Not a Brightroom checkout: {checkout}')
  return checkout
