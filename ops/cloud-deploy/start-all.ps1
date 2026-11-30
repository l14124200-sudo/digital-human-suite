# ============================================================================
#  start-all.ps1 - Launch the whole stack in the right order:
#    1. OmniVoice TTS inside WSL (via start_server.sh, nohup - keeps running)
#    2. Wait until http://127.0.0.1:9877 answers 200
#       (on failure, prints the tail of ~/omnivoice-wsl/server.log)
#    3. Xiaoya bridge in a NEW PowerShell window (python -m src.main)
#    4. Wait for the bridge, then open the stage page in the browser
#
#  Usage:
#    powershell -ExecutionPolicy Bypass -File .\start-all.ps1 [-RepoDir C:\xiaoya] [-Distro Ubuntu-22.04] [-TimeoutSec 300]
#
#  Notes:
#    - First ever start downloads the ~10GB OmniVoice model via hf-mirror;
#      that can take far longer than -TimeoutSec. Watch server.log then.
#    - Stop: close the bridge window; stop TTS with
#        wsl -d <Distro> -- bash -lc "pkill -f demo_flashinfer.py"
# ============================================================================
[CmdletBinding()]
param(
    [string]$RepoDir = "C:\xiaoya",
    [string]$Distro = "",
    [int]$TimeoutSec = 300
)

$ErrorActionPreference = "Stop"

function Step($n, $msg) { Write-Host ""; Write-Host "==> [$n] $msg" -ForegroundColor Cyan }
function Note($msg)     { Write-Host "    $msg" }
function Fail($msg)     { Write-Host "[FAIL] $msg" -ForegroundColor Red; exit 1 }

function Test-Http200($url) {
    try {
        $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

if (-not (Test-Path $RepoDir)) { Fail "repo dir not found: $RepoDir" }
$venvPy = Join-Path $RepoDir ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { Fail ".venv missing in $RepoDir - run win-setup.ps1 first" }

# ---------------------------------------------------------------- distro
if (-not $Distro) {
    $lxss = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
    if (Test-Path $lxss) {
        foreach ($k in (Get-ChildItem $lxss -ErrorAction SilentlyContinue)) {
            $p = Get-ItemProperty $k.PSPath -ErrorAction SilentlyContinue
            if ($p.DistributionName -match '^Ubuntu') { $Distro = [string]$p.DistributionName; break }
        }
    }
}
if (-not $Distro) { Fail "no Ubuntu distro found - install WSL first (see DEPLOY.md), or pass -Distro <name>" }
Note "using WSL distro: $Distro"

# ---------------------------------------------------------------- 1. TTS
Step 1 "start OmniVoice inside WSL"
& wsl.exe -d $Distro -- bash -lc "export HF_ENDPOINT=https://hf-mirror.com; bash ~/omnivoice-wsl/start_server.sh"
if ($LASTEXITCODE -ne 0) { Fail "start_server.sh exited with code $LASTEXITCODE - run wsl-setup.sh first if the env is not built" }

# ---------------------------------------------------------------- 2. probe
Step 2 "wait for TTS on :9877 (timeout ${TimeoutSec}s)"
$ok = $false
$deadline = (Get-Date).AddSeconds($TimeoutSec)
while ((Get-Date) -lt $deadline) {
    if (Test-Http200 "http://127.0.0.1:9877/") { $ok = $true; break }
    Start-Sleep -Seconds 5
    Write-Host "." -NoNewline
}
Write-Host ""
if (-not $ok) {
    # NAT-mode fallback: probe the WSL internal IP directly
    $wslIp = (& wsl.exe -d $Distro -- hostname -I 2>$null | Out-String).Trim().Split(" ")[0]
    if ($wslIp -and (Test-Http200 "http://${wslIp}:9877/")) {
        $ok = $true
        Note "TTS answers on the WSL IP $wslIp (localhost forwarding not active)."
        Note "If the bridge cannot reach 127.0.0.1:9877, set tts.omnivoice_base in"
        Note "config.json to http://${wslIp}:9877 (note: this IP changes on WSL restart)."
    }
}
if (-not $ok) {
    Write-Host "[FAIL] TTS did not come up within ${TimeoutSec}s. Last 30 lines of server.log:" -ForegroundColor Red
    & wsl.exe -d $Distro -- bash -lc "tail -30 ~/omnivoice-wsl/server.log"
    Write-Host "If the log shows a model download in progress, just wait and re-run this script."
    exit 1
}
Note "TTS is up (9877 -> 200)"

# ---------------------------------------------------------------- 3. bridge
Step 3 "start bridge in a new window"
$ffBin = $null
foreach ($cand in @("$RepoDir\ffmpeg\bin", "$PSScriptRoot\ffmpeg\bin", "C:\ffmpeg\bin")) {
    if (Test-Path (Join-Path $cand "ffmpeg.exe")) { $ffBin = $cand; break }
}
$bridgeCmd = "Set-Location '$RepoDir'; "
if ($ffBin) { $bridgeCmd += "`$env:Path = '$ffBin;' + `$env:Path; " }
$bridgeCmd += ".\.venv\Scripts\python.exe -m src.main"
Start-Process powershell.exe -ArgumentList '-NoExit', '-ExecutionPolicy', 'Bypass', '-Command', $bridgeCmd
Note "bridge window opened (keep it open; closing it stops the bridge)"

# ---------------------------------------------------------------- 4. stage
Step 4 "wait for bridge, open stage page"
$ok = $false
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline) {
    if (Test-Http200 "http://127.0.0.1:8795/stage") { $ok = $true; break }
    Start-Sleep -Seconds 3
}
if (-not $ok) { Fail "bridge did not answer on :8795 within 60s - check the bridge window for errors" }
Start-Process "http://127.0.0.1:8795/stage"
Note "stage page opened: http://127.0.0.1:8795/stage"

Write-Host ""
Write-Host "==============================================================" -ForegroundColor Green
Write-Host " ALL UP: TTS :9877 + bridge :8795 + stage page in browser."
Write-Host " Before connecting Vidu from the stage page, run the offline"
Write-Host " selfcheck once:  .\.venv\Scripts\python.exe tools\selfcheck.py"
Write-Host "==============================================================" -ForegroundColor Green
