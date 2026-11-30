#!/usr/bin/env bash
# One-time setup on macOS / Linux, from the repository root:
#   bash scripts/setup.sh              # downloads the prebuilt database
#   bash scripts/setup.sh --skip-data  # code only
set -euo pipefail
cd "$(dirname "$0")/.."
SKIP_DATA=0; FETCH_ARGS=()
for a in "$@"; do case "$a" in --skip-data) SKIP_DATA=1 ;; *) FETCH_ARGS+=("$a") ;; esac; done

PY=${PYTHON:-python3}
"$PY" -c 'import sys; assert sys.version_info >= (3, 10), "Python 3.10+ required"'
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
# CPU wheel of torch on Linux (the default PyPI wheel bundles ~2 GB of CUDA libraries).
if [ "$(uname -s)" = "Linux" ]; then .venv/bin/pip install torch==2.14.0 --index-url https://download.pytorch.org/whl/cpu; fi
.venv/bin/pip install -r requirements.txt

command -v npm >/dev/null || { echo "Node.js 20+ (npm) is required: https://nodejs.org"; exit 1; }
(cd apps/web && npm install)

if [ "$SKIP_DATA" = 0 ]; then .venv/bin/python scripts/fetch_data.py "${FETCH_ARGS[@]}"; fi
echo; echo "Setup complete. Start everything with: bash scripts/start.sh"
