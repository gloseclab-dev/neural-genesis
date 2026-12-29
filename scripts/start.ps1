$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
& python (Join-Path $PSScriptRoot "start.py") @args
exit $LASTEXITCODE
