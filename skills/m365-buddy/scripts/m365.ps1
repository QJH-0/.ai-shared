# m365.ps1 — Unified entry wrapper (Windows).
#
# Ensures the `buddy-365` env, then runs the CLI inside it, passing through args.
# Every capability is a subcommand: m365.ps1 login ... / m365.ps1 files list ...

$ErrorActionPreference = "Stop"

$EntryDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Bootstrap = Join-Path $EntryDir "ensure_env.ps1"
$Cli = Join-Path $EntryDir "m365_cli.py"

# Resolve interpreter (last output line of ensure_env is the python path).
$py = (& $Bootstrap | Select-Object -Last 1).ToString().Trim()

# Run the CLI by path: Python puts its directory first on sys.path, so the
# sibling m365_*.py modules import cleanly without changing the caller's cwd.
# Bytecode writing is off so no __pycache__ subdirectory appears in scripts\.
$env:PYTHONDONTWRITEBYTECODE = "1"
& $py $Cli @args
exit $LASTEXITCODE
