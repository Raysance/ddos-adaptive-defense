param(
    [string]$Dataset = (Join-Path (Split-Path -Parent $PSScriptRoot) '..\artifacts\datasets\mlp-v4-20261121'),
    [string]$Models = (Join-Path (Split-Path -Parent $PSScriptRoot) '..\artifacts\mlp\mlp-v4-20261121'),
    [string]$Cache = (Join-Path (Split-Path -Parent $PSScriptRoot) '..\artifacts\qlearning\q-replay-v1-20261121\replay-inputs.json.gz'),
    [string]$Output = (Join-Path (Split-Path -Parent $PSScriptRoot) ('results\q-replay-windows-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [int]$Passes = 100,
    [int]$Seed = 314159
)
$ErrorActionPreference = 'Stop'
$LabRoot = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path $Cache)) { throw 'The archived replay cache is required. This script does not generate network traffic.' }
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
    & $PythonExecutable -m qlearning.train_q_replay $Dataset --models $Models --cache $Cache --output $Output --passes $Passes --seed $Seed
    if ($LASTEXITCODE -ne 0) { throw 'Replay training failed; inspect the output before retrying.' }
    Write-Host "Simulation Q tables saved to $Output. Live network validation is still required."

} finally {
    $env:PYTHONPATH = $SavedPythonPath
}
