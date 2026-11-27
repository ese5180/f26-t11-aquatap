<# Sets up the Windows bench tools. Hapimatic core itself needs a Linux host. #>
param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$python = Join-Path $repo 'build/bench-venv/Scripts/python.exe'
if (!$CheckOnly) {
    if (!(Test-Path -LiteralPath $python)) {
        python -m venv (Join-Path $repo 'build/bench-venv')
        if ($LASTEXITCODE) { throw 'Creating the bench Python environment failed' }
    }
    & $python -m pip --isolated install --disable-pip-version-check --no-input --retries 0 --timeout 15 --index-url https://pypi.org/simple -r (Join-Path $PSScriptRoot 'requirements.txt')
    if ($LASTEXITCODE) { throw 'Could not install the Saleae API. Check the network connection and rerun this script.' }
}
if (!(Test-Path -LiteralPath $python)) { throw 'Run setup-bench.ps1 first to create the bench Python environment.' }
& $python (Join-Path $repo 'tools/bench.py') status
exit $LASTEXITCODE
