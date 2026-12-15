$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = "C:\Users\CHAITANYA\AppData\Local\Programs\Python\Python313\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}
Write-Host "Starting SmartDoc at http://127.0.0.1:8000 ..."
Set-Location (Join-Path $Root "backend")
& $Python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
