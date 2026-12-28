param(
    [string]$Dataset = (Join-Path (Split-Path -Parent $PSScriptRoot) '..\artifacts\datasets\mlp-v4-20261121'),
    [string]$Output = (Join-Path (Split-Path -Parent $PSScriptRoot) ('results\mlp-windows-' + (Get-Date -Format 'yyyyMMdd-HHmmss')))
)
$ErrorActionPreference = 'Stop'
$LabRoot = Split-Path -Parent $PSScriptRoot
$EnvironmentDirectory = Join-Path $LabRoot '.venv-mlp-win'
$PythonExecutable = Join-Path $EnvironmentDirectory 'Scripts\python.exe'
if (-not (Test-Path $PythonExecutable)) {
    py -3 -m venv $EnvironmentDirectory
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 or newer is required.' }
}
& $PythonExecutable -m pip install -r (Join-Path $LabRoot 'requirements-mlp.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$SavedPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "$LabRoot;$SavedPythonPath"
    & $PythonExecutable -m mlp.train_mlp $Dataset --output $Output
    if ($LASTEXITCODE -ne 0) { throw 'Training failed; inspect the output before retrying.' }
    Write-Host "Models and evaluation saved to $Output"

} finally {
    $env:PYTHONPATH = $SavedPythonPath
}
