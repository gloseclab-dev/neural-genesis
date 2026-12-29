$ErrorActionPreference = "Stop"
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    & .\.venv\Scripts\python.exe -m pytest -q
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & .\.venv\Scripts\python.exe scripts/release_audit.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Push-Location frontend
    try {
        & npm test
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & npm run build
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } finally {
        Pop-Location
    }
} finally {
    Pop-Location
}
