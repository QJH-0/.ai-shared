# ensure_env.ps1 — Provision the `buddy-365` Python environment (Windows).
#
# Mirror of ensure_env.sh: prefer conda/miniforge, fall back to venv. Logs go to
# the host (Write-Host); the ONLY value written to the success/output stream is
# the resolved Python interpreter path, which the entry wrapper captures.

$ErrorActionPreference = "Stop"

$EnvName = "buddy-365"
$PyVersion = "3.11"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ReqFile = Join-Path $ScriptDir "requirements.txt"
$StateDir = if ($env:BUDDY365_HOME) { $env:BUDDY365_HOME } else { Join-Path $env:USERPROFILE ".buddy-365" }
New-Item -ItemType Directory -Force -Path $StateDir | Out-Null

function Log($m) { Write-Host "[buddy-365] $m" }

$py = $null
$manager = $null

# ---------- 1. Prefer conda ----------
$condaBin = $null
if (Get-Command conda -ErrorAction SilentlyContinue) {
  $condaBin = "conda"
} else {
  $cands = @(
    (Join-Path $env:USERPROFILE "miniforge3\Scripts\conda.exe"),
    (Join-Path $env:USERPROFILE "miniconda3\Scripts\conda.exe"),
    (Join-Path $env:USERPROFILE "anaconda3\Scripts\conda.exe"),
    "C:\ProgramData\miniconda3\Scripts\conda.exe",
    "C:\ProgramData\anaconda3\Scripts\conda.exe"
  )
  foreach ($c in $cands) { if (Test-Path $c) { $condaBin = $c; break } }
}

if ($condaBin) {
  $manager = "conda"
  $condaBase = (& $condaBin info --base).Trim()
  $py = Join-Path $condaBase "envs\$EnvName\python.exe"
  if (-not (Test-Path $py)) {
    Log "Creating conda env '$EnvName' (python=$PyVersion)..."
    & $condaBin create -n $EnvName "python=$PyVersion" -y | Out-Host
  } else {
    Log "conda env '$EnvName' already exists."
  }
} else {
  # ---------- 2. Fallback to venv ----------
  $manager = "venv"
  $sysPy = $null
  foreach ($p in @("python", "python3", "py")) {
    if (Get-Command $p -ErrorAction SilentlyContinue) { $sysPy = $p; break }
  }
  if (-not $sysPy) {
    Write-Host "[buddy-365] ERROR: no conda/miniforge and no system python found."
    Write-Host "Install Miniforge (https://github.com/conda-forge/miniforge) or Python 3.9+ (https://www.python.org/downloads/), then retry."
    exit 2
  }
  $venvDir = Join-Path $StateDir "venv"
  $py = Join-Path $venvDir "Scripts\python.exe"
  if (-not (Test-Path $py)) {
    Log "No conda found; creating venv at $venvDir ..."
    & $sysPy -m venv $venvDir | Out-Host
  } else {
    Log "venv already exists at $venvDir."
  }
}

# ---------- 3. Dependencies (hash marker) ----------
$reqHash = (Get-FileHash -Algorithm SHA256 $ReqFile).Hash
$marker = Join-Path $StateDir "deps.$manager.sha256"
$need = $true
if (Test-Path $marker) {
  if (((Get-Content $marker -Raw).Trim()) -eq $reqHash) { $need = $false }
}
if ($need) {
  Log "Installing/updating dependencies ($manager)..."
  & $py -m pip install -q --upgrade pip | Out-Host
  & $py -m pip install -q -r $ReqFile | Out-Host
  Set-Content -Path $marker -Value $reqHash
} else {
  Log "Dependencies already satisfied."
}

Log "OK: manager=$manager, python=$py"
# Output stream: only the interpreter path.
Write-Output $py
