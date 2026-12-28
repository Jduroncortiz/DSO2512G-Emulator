#!/usr/bin/env bash
# Launch DSO2512G-Emulator GUI on Linux without manual PYTHONPATH configuration.
set -euo pipefail
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="${REPO_DIR}/src${PYTHONPATH:+:${PYTHONPATH}}"
if [[ -x "${REPO_DIR}/.venv/bin/python" ]]; then
    exec "${REPO_DIR}/.venv/bin/python" -m dso_emu --gui "$@"
fi
exec python3 -m dso_emu --gui "$@"
