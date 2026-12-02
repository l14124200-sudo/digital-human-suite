# ============================================================================
#  start-lt.ps1 - TEMPLATE for C:\dh\shared\livetalking\start-lt.ps1
#
#  start-client.ps1 calls this when renderer.mode=livetalking and port
#  8010 is not listening yet. Copy this file next to the LiveTalking
#  install and adapt the launch line to the actual package layout
#  (Windows all-in-one package or source install). It must leave
#  LiveTalking listening on 8010 in THIS window - closing the window
#  stops the renderer for every client.
#
#  ASCII only on purpose (PS 5.1 console codepage mangles CJK literals).
# ============================================================================
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (Test-Path ".\run.bat")   { & .\run.bat;   exit $LASTEXITCODE }
if (Test-Path ".\start.bat") { & .\start.bat; exit $LASTEXITCODE }
if (Test-Path ".\app.py") {
    $py = ".\.venv\Scripts\python.exe"
    if (-not (Test-Path $py)) { $py = "python" }
    # Default avatar is only the fallback - each session picks its own
    # avatar on the LiveTalking page (?avatar=<client avatar_id>).
    & $py app.py --model musetalk --listenport 8010
    exit $LASTEXITCODE
}
Write-Host "[FAIL] no LiveTalking entrypoint found in $PSScriptRoot (looked for run.bat / start.bat / app.py) - adapt this template" -ForegroundColor Red
exit 1
