param(
    [string]$Source = (Join-Path (Split-Path -Parent $PSScriptRoot) '..\artifacts\qlearning\q-replay-v1-20261121'),
    [string]$Output = (Join-Path (Split-Path -Parent $PSScriptRoot) ('results\q-v4-windows-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [int]$Passes = 80,
    [int]$Seed = 314159
)
$ErrorActionPreference = 'Stop'
$LabRoot = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path (Join-Path $Source 'replay-inputs.json.gz'))) { throw 'Archived replay data is required.' }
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
    & $PythonExecutable -m qlearning.train_q_v4 $Source --output $Output --passes $Passes --seed $Seed
    if ($LASTEXITCODE -ne 0) { throw 'Training failed. Existing output was preserved.' }
    $Selected = $Output + '-trained'
    & $PythonExecutable -m qlearning.finalize_q_v4 $Output --source $Source --output $Selected
    if ($LASTEXITCODE -ne 0) { throw 'Checkpoint recovery failed.' }
    Write-Host "Trained Q values and constrained action tables: $Selected"
    Write-Host 'CPU replay only; no GPU or attack traffic used. Test evaluation is a separate command.'

} finally {
    $env:PYTHONPATH = $SavedPythonPath
}
