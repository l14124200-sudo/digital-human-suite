# ============================================================================
#  start-client.ps1 - One-click launch of ONE client instance, full stack:
#    1. douyinLive collector service (shared, ws://127.0.0.1:1088) if down
#    2. LiveTalking renderer (shared, port 8010) when the instance uses
#       renderer.mode=livetalking and it is not running yet
#    3. OmniVoice TTS in WSL            (only with -WithVoice)
#    4. Client bridge in a new window   (own port from client.json)
#    5. Danmaku forwarder in a new window
#         -Mode Relay  : bridge\tools\douyin_relay.py (simple, proven)
#         -Mode Reader : collector\reader.py (dedupe/throttle/filters;
#                        needs collector\.venv - falls back to Relay)
#    6. Opens the stage page (+ the LiveTalking page in livetalking mode)
#
#  Each service keeps its own window: closing a window stops that service.
#  Without -WithVoice the run is SILENT (stage answers as text; the TTS
#  errors in the log are expected then).
#
#  Usage:
#    powershell -ExecutionPolicy Bypass -File .\start-client.ps1 -Name shop-a
#    ... -Name shop-a -WithVoice -Mode Reader
#
#  ASCII only on purpose (PS 5.1 console codepage mangles CJK literals).
# ============================================================================
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [string]$Root = "C:\dh",
    [ValidateSet("Relay", "Reader")][string]$Mode = "Relay",
    [switch]$WithVoice,
    [string]$DouyinLiveDir = "",
    [int]$DouyinLivePort = 1088,
    [string]$LiveTalkingDir = "",
    [int]$LiveTalkingPort = 8010,
    [int]$TimeoutSec = 120
)

$ErrorActionPreference = "Stop"
function Step($n, $msg) { Write-Host ""; Write-Host "==> [$n] $msg" -ForegroundColor Cyan }
function Note($msg)     { Write-Host "    $msg" }
function Fail($msg)     { Write-Host "[FAIL] $msg" -ForegroundColor Red; exit 1 }

function Test-Port([int]$p) {
    return [bool](Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue)
}
function Wait-Http200($url, [int]$sec) {
    $deadline = (Get-Date).AddSeconds($sec)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 4
            if ($r.StatusCode -eq 200) { return $true }
        } catch { }
        Start-Sleep -Seconds 2
    }
    return $false
}
function Start-ServiceWindow([string]$title, [string]$workDir, [string]$command) {
    $inner = "`$host.ui.RawUI.WindowTitle = '$title'; Set-Location '$workDir'; $command"
    Start-Process powershell -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $inner) | Out-Null
}

$clientDir = Join-Path (Join-Path $Root "clients") $Name
$manifestPath = Join-Path $clientDir "client.json"
if (-not (Test-Path $manifestPath)) { Fail "client not found: $manifestPath - create it with new-client.ps1 first" }
$m = Get-Content $manifestPath -Raw | ConvertFrom-Json
$port = [int]$m.port; $room = [string]$m.room_id; $platform = [string]$m.platform
$bridgeDir = Join-Path $clientDir "bridge"
$venvPy = Join-Path $bridgeDir ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { Fail "bridge venv missing: $venvPy" }
Note "client '$Name'  platform=$platform  room=$room  bridge port=$port"
$rendererMode = "vidu"
$bridgeCfgPath = Join-Path $bridgeDir "config.json"
if (Test-Path $bridgeCfgPath) {
    try {
        $bcfg = Get-Content $bridgeCfgPath -Raw | ConvertFrom-Json
        if ($bcfg.renderer -and $bcfg.renderer.mode) { $rendererMode = [string]$bcfg.renderer.mode }
    } catch { }
}
Note "renderer mode: $rendererMode"

# ---------------------------------------------------------------- 1. douyinLive
if ($platform -eq "douyin") {
    Step 1 "douyinLive collector service (port $DouyinLivePort)"
    if (Test-Port $DouyinLivePort) {
        Note "already listening - reuse"
    } else {
        if (-not $DouyinLiveDir) { $DouyinLiveDir = Join-Path $Root "shared\douyinLive" }
        $exe = Join-Path $DouyinLiveDir "douyinLive.exe"
        if (-not (Test-Path $exe)) { Fail "douyinLive.exe not found: $exe" }
        Start-Process -FilePath $exe -WorkingDirectory $DouyinLiveDir | Out-Null
        $ok = $false
        for ($i = 0; $i -lt 15; $i++) { if (Test-Port $DouyinLivePort) { $ok = $true; break }; Start-Sleep 1 }
        if (-not $ok) { Fail "douyinLive did not start listening on $DouyinLivePort" }
        Note "started from $DouyinLiveDir"
    }
} else {
    Step 1 "platform is $platform - no douyinLive needed"
}

# ---------------------------------------------------------------- 2. livetalking
if ($rendererMode -eq "livetalking") {
    Step 2 "LiveTalking renderer (shared, port $LiveTalkingPort)"
    if (Test-Port $LiveTalkingPort) {
        Note "already listening - reuse (one service, one session per client)"
    } else {
        if (-not $LiveTalkingDir) { $LiveTalkingDir = Join-Path $Root "shared\livetalking" }
        $ltStart = Join-Path $LiveTalkingDir "start-lt.ps1"
        if (-not (Test-Path $ltStart)) { Fail "LiveTalking not running and no start-lt.ps1 in $LiveTalkingDir - start LiveTalking by hand, then rerun" }
        Start-ServiceWindow "livetalking" $LiveTalkingDir "powershell -ExecutionPolicy Bypass -File .\start-lt.ps1"
        $ok = $false
        for ($i = 0; $i -lt 30; $i++) { if (Test-Port $LiveTalkingPort) { $ok = $true; break }; Start-Sleep 2 }
        if (-not $ok) { Fail "LiveTalking did not start listening on $LiveTalkingPort - check its window" }
        Note "started from $LiveTalkingDir"
    }
} else {
    Step 2 "renderer is vidu - no local renderer to start"
}

# ---------------------------------------------------------------- 3. voice
if ($WithVoice) {
    Step 3 "OmniVoice TTS in WSL"
    $distro = ""
    $lxss = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
    if (Test-Path $lxss) {
        foreach ($k in (Get-ChildItem $lxss -ErrorAction SilentlyContinue)) {
            $p = Get-ItemProperty $k.PSPath -ErrorAction SilentlyContinue
            if ($p.DistributionName -match '^Ubuntu') { $distro = [string]$p.DistributionName; break }
        }
    }
    if (-not $distro) { Fail "no Ubuntu distro in WSL - run wsl-setup.sh first, or start without -WithVoice" }
    & wsl.exe -d $distro -- bash -lc "export HF_ENDPOINT=https://hf-mirror.com; bash ~/omnivoice-wsl/start_server.sh"
    if ($LASTEXITCODE -ne 0) { Fail "OmniVoice start_server.sh failed" }
    if (-not (Wait-Http200 "http://127.0.0.1:9877" $TimeoutSec)) { Fail "OmniVoice not answering on 9877 - check ~/omnivoice-wsl/server.log in WSL" }
    Note "TTS up on 9877"
} else {
    Step 3 "voice skipped (silent mode - TTS errors in the stage log are expected)"
}

# ---------------------------------------------------------------- 4. bridge
Step 4 "client bridge on port $port"
if (Test-Port $port) {
    Note "port $port already listening - assume this client's bridge is up"
} else {
    $ff = Join-Path $bridgeDir "ffmpeg\bin"
    $cmd = "`$env:Path = '$ff;' + `$env:Path; .\.venv\Scripts\python.exe -m src.main --port $port --no-browser"
    Start-ServiceWindow "bridge-$Name" $bridgeDir $cmd
}
if (-not (Wait-Http200 "http://127.0.0.1:$port/stage" 60)) { Fail "bridge stage not answering on $port" }
Note "stage OK: http://localhost:$port/stage"

# ---------------------------------------------------------------- 5. danmaku
Step 5 "danmaku forwarder (mode: $Mode)"
if ($platform -eq "douyin") {
    $useReader = ($Mode -eq "Reader")
    $readerPy = Join-Path $clientDir "collector\.venv\Scripts\python.exe"
    if ($useReader -and -not (Test-Path $readerPy)) {
        Note "collector .venv missing - falling back to Relay mode"
        $useReader = $false
    }
    if ($useReader) {
        Start-ServiceWindow "reader-$Name" (Join-Path $clientDir "collector") ".\.venv\Scripts\python.exe reader.py"
    } else {
        $relay = "tools\douyin_relay.py"
        $cmd = ".\.venv\Scripts\python.exe $relay --room $room --ws-base ws://127.0.0.1:$DouyinLivePort --bridge http://127.0.0.1:$port --verbose"
        Start-ServiceWindow "relay-$Name" $bridgeDir $cmd
    }
} elseif ($platform -eq "bilibili") {
    $readerPy = Join-Path $clientDir "collector\.venv\Scripts\python.exe"
    if (Test-Path $readerPy) {
        Start-ServiceWindow "reader-$Name" (Join-Path $clientDir "collector") ".\.venv\Scripts\python.exe reader.py"
    } else {
        Note "bilibili needs collector reader.py but collector .venv is missing - start it by hand later"
    }
}

# ---------------------------------------------------------------- 6. stage
Step 6 "open stage"
Start-Process "http://localhost:$port/stage"
if ($rendererMode -eq "livetalking") {
    Start-Process "http://localhost:$LiveTalkingPort/"
    Note "LiveTalking page opened too - click Connect there; the bridge finds the session by itself"
    Note "Live Companion must capture the LiveTalking page window (that window IS the video), not the stage"
}
Write-Host ""
Write-Host "ALL UP for client '$Name'." -ForegroundColor Green
Note "stage : http://localhost:$port/stage  (click Start Connect there)"
Note "stop  : disconnect in the stage, then close the service windows"
Note "douyinLive is shared by all clients - leave it running"
if ($rendererMode -eq "livetalking") { Note "LiveTalking is shared by all clients - leave it running" }
