param(
    [ValidateSet('compact', 'official-default')][string]$Architecture = 'compact',
    [string]$Output = 'artifacts/mlp/tabm-windows'
)
$ErrorActionPreference = 'Stop'
$LabRoot = Split-Path -Parent $PSScriptRoot
$Output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
Push-Location $LabRoot
try {
    # CPU training is sufficient for these small datasets; uses the same recipe as Mac.
    uv run --python 3.12 --with-requirements requirements-tabm.txt python `
        -m tabm_trial.train_tabm ../artifacts/datasets/mlp-v4-20261121 `
        --baseline ../artifacts/mlp/mlp-v4-20261121 --output $Output --architecture $Architecture
    if ($LASTEXITCODE -ne 0) { throw "TabM training failed with exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}
