param(
    [int]$Port = 8000,
    [string]$BindHost = "0.0.0.0"
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$existing = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($existing) {
    Write-Host "Port $Port is already listening (PID $($existing.OwningProcess))." -ForegroundColor Yellow
    Write-Host "Local:   http://127.0.0.1:$Port" -ForegroundColor Cyan
    exit 0
}

$lanIps = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' -and $_.PrefixOrigin -ne 'WellKnown' } |
    Select-Object -ExpandProperty IPAddress -Unique

Write-Host "Starting ESG Sustainability Intelligence Platform..." -ForegroundColor Green
Write-Host "  Local:   http://127.0.0.1:$Port" -ForegroundColor Cyan
foreach ($ip in $lanIps) {
    Write-Host "  Network: http://$ip`:$Port" -ForegroundColor Cyan
}

& ".\.venv\Scripts\uvicorn.exe" app.main:app --app-dir backend --host $BindHost --port $Port
