# Start the CloudDiligence AI demonstration (Windows PowerShell).
#   .\demo\start_demo.ps1            prepare if needed, then serve on http://localhost:8501
#   .\demo\start_demo.ps1 -Reset     fresh demo store before recording
#   .\demo\start_demo.ps1 -CheckOnly preflight and preparation only
param([switch]$Reset, [switch]$CheckOnly, [int]$Port = 8501)
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { Write-Error "No virtual environment at $python. See docs\academic\demo-readiness\DEMO-SETUP-GUIDE.md"; exit 1 }
$argsList = @((Join-Path $root "demo\start_demo.py"), "--port", $Port)
if ($Reset) { $argsList += "--reset" }
if ($CheckOnly) { $argsList += "--check-only" }
& $python @argsList
exit $LASTEXITCODE
