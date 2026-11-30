# Start the API (port 8000) and the web app (port 5173) on Windows, then run the smoke test.
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1
#   ... -ApiPort 8010 -WebPort 5180     # other ports (the web app is pointed at the API automatically)
param([int]$ApiPort = 8000, [int]$WebPort = 5173)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { $venvPy = "python" }   # fall back to the system interpreter

# Vite allows one dev server per project folder (any port) — report a running one clearly.
$viteRunning = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*vite*" -and $_.CommandLine -like "*$Root*" }
if ($viteRunning) { throw "A web dev server for this project is already running (PID $($viteRunning.ProcessId -join ',')). Close that terminal or run: Stop-Process -Id $($viteRunning.ProcessId -join ',')" }
foreach ($p in $ApiPort, $WebPort) {
  $c = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue
  if ($c) { throw "Port $p is already in use by PID $($c.OwningProcess -join ','). Stop it (Stop-Process -Id <PID>) or pick another port." }
}

$env:PLATFORM_CORS_ORIGINS = "http://localhost:$WebPort,http://127.0.0.1:$WebPort"
$api = Start-Process -FilePath $venvPy -ArgumentList "-m", "uvicorn", "apps.api.main:app", "--port", $ApiPort -WorkingDirectory $Root -PassThru -NoNewWindow
$env:VITE_API_URL = "http://localhost:$ApiPort"
$web = Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev", "--", "--port", $WebPort, "--strictPort" -WorkingDirectory (Join-Path $Root "apps\web") -PassThru -NoNewWindow

try {
  & $venvPy scripts\smoke_test.py --api "http://localhost:$ApiPort" --web "http://localhost:$WebPort"
  Write-Host "`nOpen http://localhost:$WebPort  -  press Ctrl+C to stop both servers."
  Wait-Process -Id $api.Id
} finally {
  foreach ($p in $api, $web) { if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } }
  Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*vite*--port $WebPort*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}
