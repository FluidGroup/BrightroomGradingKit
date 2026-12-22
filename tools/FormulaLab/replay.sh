#!/bin/bash
# Reproduce the registered comparison with a fresh output directory on macOS.
set -euo pipefail
if [[ $# -lt 1 || $# -gt 2 || "$1" != /* || ( $# == 2 && "$2" != /* ) ]]; then
  echo "usage: bash replay.sh /new/output [/registered/probes]" >&2
  exit 2
fi
cd "$(dirname "$0")"
root=$(cd ../.. && pwd)
base=$1
probes=${2:-}
mkdir "$base"
export OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
unset FORMULA_EXTRA FORMULA_SCENES FORMULA_RANGES FORMULA_METER FORMULA_CHALLENGE CHALLENGE_STUDY
export LAB="$base/data" OUT="$base/metal"
python3 -Werror -m unittest -q test_formula
python3 ../../scripts/references.py verify
if [[ -n "$probes" ]]; then
  for folder in extra extension ranges meter; do
    python3 - "$probes/$folder/corpus" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, "../../scripts")
import references
references.ROOT = Path(sys.argv[1])
references.verify()
PY
  done
fi

python3 corpus.py
bash render.sh
bash Metal/build.sh
python3 vectors.py "$OUT/Color.metallib"

score_study() {
  echo "Scoring $LAB"
  python3 -Werror score.py identity
  for role in validation calibration; do
    python3 -Werror score.py current --role "$role"
    python3 -Werror score.py formula --role "$role"
  done
  python3 -Werror check_metal.py --prepare
  "$root/.build/release/formula-metal" render "${FORMULA_CHALLENGE:-$root}" \
    "$LAB" "$OUT/Color.metallib" validation
  python3 -Werror check_metal.py
}

score_study
if [[ -z "$probes" ]]; then
  python3 report.py "$base/results" --main-only --metal --calibration
  exit
fi

python3 surrounds.py
"$root/.build/debug/formula-render" "$root" "$LAB/previous--packs--white-surrounds"
probe() (
  export FORMULA_CHALLENGE="$probes/$1/corpus" CHALLENGE_STUDY="$2" LAB="$base/$1/$3"
  python3 corpus.py
  "$root/.build/debug/formula-render" "$FORMULA_CHALLENGE" "$LAB"
  score_study
  if [[ "$2" == formula-scenes ]]; then
    python3 -Werror score_grain.py
  fi
)
probe extra formula data
probe extra formula-fields fields
probe extra formula-balance balance
probe extension formula-scenes data
probe ranges formula-ranges data
probe meter formula-meter data
python3 report.py "$base/results" --metal --calibration
python3 -Werror diagnose.py
cp "$LAB/inversion.csv" "$LAB/surrounds.csv" "$base/extension/data/grain-statistics.csv" "$base/results/"
