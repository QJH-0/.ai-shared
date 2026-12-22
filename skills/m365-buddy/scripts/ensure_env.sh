#!/usr/bin/env bash
# ensure_env.sh — Provision the `buddy-365` Python environment (macOS/Linux).
#
# Strategy: prefer conda/miniforge/mamba (the tenant's default), fall back to a
# venv when no conda is present. Idempotent and fast on the happy path.
#
# Contract: this script prints logs to STDERR only, and writes exactly ONE line
# to STDOUT — the absolute path of the resolved Python interpreter. The entry
# wrapper captures that line and uses it to run the CLI. Keeping stdout clean is
# essential; everything else (conda/pip chatter) must be redirected to stderr.

set -euo pipefail

ENV_NAME="buddy-365"
PY_VERSION="3.11"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REQ_FILE="${SCRIPT_DIR}/requirements.txt"
STATE_DIR="${BUDDY365_HOME:-${HOME}/.buddy-365}"
mkdir -p "${STATE_DIR}"

log() { echo "[buddy-365] $*" >&2; }

sha256_of() {
  if command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print $1}'
  elif command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  else
    echo "nohash-$(date +%s)"
  fi
}

PY=""
MANAGER=""

# ---------- 1. Prefer conda ----------
CONDA_BIN=""
if command -v conda >/dev/null 2>&1; then
  CONDA_BIN="conda"
else
  # conda may be installed but not on PATH in a non-interactive shell.
  for c in \
    "${HOME}/miniforge3/bin/conda" \
    "${HOME}/miniconda3/bin/conda" \
    "${HOME}/anaconda3/bin/conda" \
    "${HOME}/opt/miniconda3/bin/conda" \
    "${HOME}/opt/anaconda3/bin/conda" \
    "/opt/homebrew/Caskroom/miniconda/base/bin/conda" \
    "/opt/miniconda3/bin/conda" \
    "/opt/anaconda3/bin/conda"; do
    if [[ -x "$c" ]]; then CONDA_BIN="$c"; break; fi
  done
fi

if [[ -n "$CONDA_BIN" ]]; then
  MANAGER="conda"
  CONDA_BASE="$("$CONDA_BIN" info --base)"
  PY="${CONDA_BASE}/envs/${ENV_NAME}/bin/python"
  if [[ ! -x "$PY" ]]; then
    log "Creating conda env '${ENV_NAME}' (python=${PY_VERSION})..."
    "$CONDA_BIN" create -n "${ENV_NAME}" "python=${PY_VERSION}" -y >&2
  else
    log "conda env '${ENV_NAME}' already exists."
  fi
else
  # ---------- 2. Fallback to venv ----------
  MANAGER="venv"
  SYS_PY=""
  for p in python3 python; do
    if command -v "$p" >/dev/null 2>&1; then SYS_PY="$p"; break; fi
  done
  if [[ -z "$SYS_PY" ]]; then
    cat >&2 <<'EOF'
[buddy-365] ERROR: no conda/miniforge and no system python3 was found.

This skill needs a Python environment. Easiest options:
  - Install Miniforge (recommended): https://github.com/conda-forge/miniforge
  - OR install Python 3.9+:           https://www.python.org/downloads/
Then re-run the skill.
EOF
    exit 2
  fi
  VENV_DIR="${STATE_DIR}/venv"
  PY="${VENV_DIR}/bin/python"
  if [[ ! -x "$PY" ]]; then
    log "No conda found; creating venv at ${VENV_DIR} ($("$SYS_PY" --version 2>&1))..."
    "$SYS_PY" -m venv "${VENV_DIR}" >&2
  else
    log "venv already exists at ${VENV_DIR}."
  fi
fi

# ---------- 3. Dependencies (hash marker to skip when unchanged) ----------
REQ_HASH="$(sha256_of "${REQ_FILE}")"
MARKER="${STATE_DIR}/deps.${MANAGER}.sha256"
if [[ ! -f "$MARKER" ]] || [[ "$(cat "$MARKER")" != "$REQ_HASH" ]]; then
  log "Installing/updating dependencies (${MANAGER})..."
  "$PY" -m pip install -q --upgrade pip >&2 || true
  "$PY" -m pip install -q -r "${REQ_FILE}" >&2
  echo "$REQ_HASH" > "$MARKER"
else
  log "Dependencies already satisfied."
fi

log "OK: manager=${MANAGER}, python=${PY}"
# STDOUT: only the interpreter path.
echo "$PY"
