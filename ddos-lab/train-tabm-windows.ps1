param(
    [ValidateSet('compact', 'official-default')][string]$Architecture = 'compact',
    [string]$Output = 'artifacts/mlp/tabm-windows'
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    # CPU training is sufficient for these small datasets; uses the same recipe as Mac.
    uv run --python 3.12 --with-requirements ddos-lab/requirements-tabm.txt python `
        ddos-lab/train_tabm.py artifacts/datasets/mlp-v4-20261121 `
        --baseline artifacts/mlp/mlp-v4-20261121 --output $Output --architecture $Architecture
    if ($LASTEXITCODE -ne 0) { throw "TabM training failed with exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}
