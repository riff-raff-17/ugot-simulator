# Installs a branch of the simulator from GitHub into a throwaway Python
# environment and starts it, for a hand test on Windows before the
# branch is merged or released. The environment is deleted when the
# simulator stops, and pip keeps no cache of what it downloads.
#
# Usage (on Windows, in PowerShell, from the folder the simulator is to
# start in, its arena folder; needs Python 3.11 or later and internet):
#   powershell -ExecutionPolicy Bypass -File try-branch.ps1 [BRANCH] [UGOT-SIM ARGUMENTS]...
#
# BRANCH is the branch's name on GitHub, `main` if left out; the
# arguments after it go to `ugot-sim`, such as `--arena "my arena.json"`.
# Without a checkout, download the script first:
#   Invoke-WebRequest https://raw.githubusercontent.com/riff-raff-17/ugot-simulator/main/scripts/try-branch.ps1 -OutFile try-branch.ps1
#
# A program to run against it needs the same environment's Python: before
# the simulator starts, the script prints the command, and one that
# downloads an example program from the branch.
#
# Plain ASCII: Windows PowerShell 5.1 reads a file without a byte order
# mark in the computer's own code page.

# Read from `$args` rather than a param block, so that arguments meant
# for ugot-sim pass through untouched.
$Branch = if ($args.Count -gt 0) { $args[0] } else { 'main' }
$SimArgs = @($args | Select-Object -Skip 1)
$ErrorActionPreference = 'Stop'

$Python = Get-Command py -ErrorAction SilentlyContinue
if (-not $Python) { $Python = Get-Command python -ErrorAction SilentlyContinue }
if (-not $Python) { throw 'No Python found: install Python 3.11 or later from python.org.' }

$Name = 'ugot-sim-try-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$Environment = Join-Path ([System.IO.Path]::GetTempPath()) $Name
$Archive = "https://github.com/riff-raff-17/ugot-simulator/archive/refs/heads/$Branch.zip"
$Example = "https://raw.githubusercontent.com/riff-raff-17/ugot-simulator/$Branch/examples/strafe_and_arc.py"

Write-Host "Making a throwaway Python environment in $Environment"
& $Python.Source -m venv $Environment
if ($LASTEXITCODE -ne 0) { throw 'Making the environment failed.' }
try {
    $EnvironmentPython = Join-Path $Environment 'Scripts\python.exe'
    Write-Host "Installing the simulator from the branch $Branch"
    & $EnvironmentPython -m pip install --quiet --disable-pip-version-check --no-cache-dir $Archive
    if ($LASTEXITCODE -ne 0) { throw "Installing $Archive failed: is $Branch on GitHub?" }

    Write-Host ''
    Write-Host 'To run a program against it, in another window:'
    Write-Host "  & `"$EnvironmentPython`" my_program.py"
    Write-Host 'Or an example, from the branch:'
    Write-Host "  Invoke-WebRequest $Example -OutFile strafe_and_arc.py"
    Write-Host "  & `"$EnvironmentPython`" strafe_and_arc.py"
    Write-Host ''
    & (Join-Path $Environment 'Scripts\ugot-sim.exe') @SimArgs
} finally {
    Write-Host "Deleting $Environment"
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $Environment
}
