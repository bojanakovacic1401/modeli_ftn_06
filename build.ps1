$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Failed to create virtual environment" }
}
& ".\.venv\Scripts\python.exe" -m pip install -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency install failed" }
& ".\.venv\Scripts\python.exe" -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
& ".\.venv\Scripts\python.exe" build_exe.py
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
Write-Host "Executable: dist\mppm.exe"
