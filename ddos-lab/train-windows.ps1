param(
    [string]$Dataset = (Join-Path $PSScriptRoot '..\artifacts\datasets\mlp-v1-20261119'),
    [string]$Output = (Join-Path $PSScriptRoot ('..\artifacts\mlp\windows-' + (Get-Date -Format 'yyyyMMdd-HHmmss')))
)
$ErrorActionPreference = 'Stop'
$EnvironmentDirectory = Join-Path $PSScriptRoot '.venv-mlp-win'
$PythonExecutable = Join-Path $EnvironmentDirectory 'Scripts\python.exe'
if (-not (Test-Path $PythonExecutable)) {
    py -3 -m venv $EnvironmentDirectory
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 or newer is required.' }
}
& $PythonExecutable -m pip install -r (Join-Path $PSScriptRoot 'requirements-mlp.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
& $PythonExecutable (Join-Path $PSScriptRoot 'train_mlp.py') $Dataset --output $Output
if ($LASTEXITCODE -ne 0) { throw 'Training failed; inspect the output before retrying.' }
Write-Host "Models and evaluation saved to $Output"
