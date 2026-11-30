# One-time setup on Windows (PowerShell), from the repository root:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1            # downloads the prebuilt database
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -SkipData  # code only (build data yourself)
param([switch]$SkipData, [string]$DataUrl = "", [string]$DataFile = "")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$py = (Get-Command py -ErrorAction SilentlyContinue)
if ($py) { $pyExe = "py"; $pyArgs = @("-3") } else { $pyExe = "python"; $pyArgs = @() }
$ver = & $pyExe @pyArgs -c "import sys; print('%d.%d' % sys.version_info[:2])"
Write-Host "Python $ver"
if ([version]$ver -lt [version]"3.10") { throw "Python 3.10 or newer is required" }

if (-not (Test-Path ".venv")) { & $pyExe @pyArgs -m venv .venv }
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
& $venvPy -m pip install --upgrade pip
& $venvPy -m pip install -r requirements.txt

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "Node.js 20+ (npm) is required: https://nodejs.org" }
Push-Location apps\web
npm install
Pop-Location

if (-not $SkipData) {
  $fetchArgs = @("scripts\fetch_data.py")
  if ($DataUrl) { $fetchArgs += @("--url", $DataUrl) }
  if ($DataFile) { $fetchArgs += @("--file", $DataFile) }
  & $venvPy @fetchArgs
}
Write-Host "`nSetup complete. Start everything with: powershell -ExecutionPolicy Bypass -File scripts\start.ps1"
