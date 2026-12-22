#!/usr/bin/env bash
# m365.sh — Unified entry wrapper (macOS/Linux).
#
# Ensures the `buddy-365` env exists and up to date, then runs the CLI inside it,
# passing through all arguments. Every capability is a subcommand:
#   m365.sh login ...    m365.sh files list ...    (future) m365.sh mail ...
#
# Always invoke the CLI through this wrapper so the correct isolated interpreter
# is used — never call the Python package with the system interpreter directly.

set -euo pipefail

ENTRY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BOOTSTRAP="${ENTRY_DIR}/ensure_env.sh"
CLI="${ENTRY_DIR}/m365_cli.py"

# Resolve interpreter (stdout of ensure_env is exactly the python path).
PY="$(bash "${BOOTSTRAP}")"

# Run the CLI by path: Python puts its directory first on sys.path, so the
# sibling m365_*.py modules import cleanly without changing the caller's cwd.
# Bytecode writing is off so no __pycache__ subdirectory appears in scripts/.
export PYTHONDONTWRITEBYTECODE=1
exec "${PY}" "${CLI}" "$@"
