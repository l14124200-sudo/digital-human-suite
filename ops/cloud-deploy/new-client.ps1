# ============================================================================
#  new-client.ps1 - Create a new client instance from the template.
#
#  Layout it builds (under -Root, default C:\dh):
#    template\bridge + template\collector   (pristine, set up ONCE by hand)
#    shared\douyinLive\                     (one shared collector service)
#    shared\livetalking\                    (one shared renderer service)
#    clients\registry.json                  (all instances + their ports)
#    clients\<Name>\bridge\                 (full copy incl. .venv + config)
#    clients\<Name>\collector\              (full copy, own config.json)
#    clients\<Name>\client.json             (instance manifest)
#    clients\<Name>\start.ps1               (shortcut -> start-client.ps1)
#
#  The template's bridge\config.json carries the owner's DeepSeek key on
#  purpose: model costs bill to the owner's account, clients are metered
#  in the billing system instead. Rendering is local (LiveTalking) by
#  default - see -Renderer. The avatar is CLEARED in the copy - every
#  client sets their own likeness in the stage settings.
#
#  Usage:
#    powershell -ExecutionPolicy Bypass -File .\new-client.ps1 `
#        -Name shop-a -RoomId 123456789 [-Platform douyin|bilibili] `
#        [-Root C:\dh] [-TemplateDir C:\dh\template]
#
#  ASCII only on purpose (PS 5.1 console codepage mangles CJK literals).
# ============================================================================
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [string]$RoomId = "",
    [ValidateSet("douyin", "bilibili")][string]$Platform = "douyin",
    [string]$Root = "C:\dh",
    [string]$TemplateDir = "",
    [int]$BasePort = 8795,
    [int]$DouyinLivePort = 1088,
    [ValidateSet("livetalking", "vidu")][string]$Renderer = "livetalking",
    [string]$LiveTalkingBase = "http://127.0.0.1:8010"
)

$ErrorActionPreference = "Stop"
function Step($n, $msg) { Write-Host ""; Write-Host "==> [$n] $msg" -ForegroundColor Cyan }
function Note($msg)     { Write-Host "    $msg" }
function Fail($msg)     { Write-Host "[FAIL] $msg" -ForegroundColor Red; exit 1 }

if ($Name -notmatch '^[A-Za-z0-9_-]+$') { Fail "Name must be ASCII letters/digits/-/_ only: $Name" }
if ($Platform -eq "douyin" -and -not $RoomId) { Fail "-RoomId is required for douyin" }
if (-not $TemplateDir) { $TemplateDir = Join-Path $Root "template" }

$tplBridge    = Join-Path $TemplateDir "bridge"
$tplCollector = Join-Path $TemplateDir "collector"
if (-not (Test-Path (Join-Path $tplBridge ".venv\Scripts\python.exe"))) {
    Fail "template bridge not set up (no .venv): $tplBridge - run win-setup.ps1 on the template first"
}
if (-not (Test-Path $tplCollector)) { Fail "template collector missing: $tplCollector" }

$clientsDir = Join-Path $Root "clients"
$clientDir  = Join-Path $clientsDir $Name
if (Test-Path $clientDir) { Fail "client already exists: $clientDir" }
New-Item -ItemType Directory -Force -Path $clientsDir | Out-Null

# ---------------------------------------------------------------- port pick
$registryPath = Join-Path $clientsDir "registry.json"
$registry = @()
if (Test-Path $registryPath) {
    $registry = @(Get-Content $registryPath -Raw | ConvertFrom-Json)
    if ($registry | Where-Object { $_.name -eq $Name }) { Fail "name already in registry: $Name" }
}
$used = @($registry | ForEach-Object { [int]$_.port })
$port = $BasePort
while ($used -contains $port) { $port++ }
Note "instance '$Name' gets bridge port $port"

# ---------------------------------------------------------------- copy code
Step 1 "copy template bridge + collector"
robocopy $tplBridge (Join-Path $clientDir "bridge") /E /XD __pycache__ logs /XF *.log config-broken*.json | Out-Null
if ($LASTEXITCODE -ge 8) { Fail "robocopy bridge failed: $LASTEXITCODE" }
robocopy $tplCollector (Join-Path $clientDir "collector") /E /XD __pycache__ logs /XF *.log | Out-Null
if ($LASTEXITCODE -ge 8) { Fail "robocopy collector failed: $LASTEXITCODE" }
$venvPy = Join-Path $clientDir "bridge\.venv\Scripts\python.exe"

# ---------------------------------------------------------------- patch cfg
Step 2 "write per-client configs (port / room / targets)"
$patch = Join-Path $clientDir "_patch_config.py"
@"
import json, os, sys
base = sys.argv[1]; port = int(sys.argv[2]); room = sys.argv[3]
platform = sys.argv[4]; dl_port = sys.argv[5]
renderer = sys.argv[6]; lt_base = sys.argv[7]

def load(path, example):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f: return json.load(f)
    with open(example, encoding="utf-8") as f: return json.load(f)

def save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

bdir = os.path.join(base, "bridge")
bcfg = load(os.path.join(bdir, "config.json"), os.path.join(bdir, "config.example.json"))
bcfg["bridge"] = {"port": port}
bcfg["renderer"] = {"mode": renderer}
if renderer == "livetalking":
    lt = bcfg.get("livetalking") or {}
    lt.setdefault("base", lt_base); lt.setdefault("sessionid", ""); lt.setdefault("voice", "")
    bcfg["livetalking"] = lt
bcfg.pop("avatar", None)  # every client sets their own likeness in the stage
save(os.path.join(bdir, "config.json"), bcfg)

cdir = os.path.join(base, "collector")
ccfg = load(os.path.join(cdir, "config.json"), os.path.join(cdir, "config.example.json"))
ccfg.setdefault("douyin", {}).update({
    "enabled": platform == "douyin", "room_id": room,
    "ws_base": "ws://127.0.0.1:" + dl_port})
ccfg.setdefault("bilibili", {}).update({
    "enabled": platform == "bilibili",
    "room_id": room if platform == "bilibili" else ccfg.get("bilibili", {}).get("room_id", "")})
ccfg.setdefault("wechat", {})["enabled"] = False
ccfg.setdefault("tts", {}).update({
    "output": "dh", "dh_url": "http://127.0.0.1:%d" % port})
save(os.path.join(cdir, "config.json"), ccfg)
print("patched ok")
"@ | Set-Content -Path $patch -Encoding ASCII
& $venvPy $patch $clientDir $port $RoomId $Platform $DouyinLivePort $Renderer $LiveTalkingBase
if ($LASTEXITCODE -ne 0) { Fail "config patch failed" }
Remove-Item $patch -Force

# ---------------------------------------------------------------- manifest
Step 3 "write manifest + registry"
$manifest = [ordered]@{
    name     = $Name
    platform = $Platform
    room_id  = $RoomId
    port     = $port
    renderer = $Renderer
    dir      = $clientDir
    created  = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
}
$manifest | ConvertTo-Json | Set-Content -Path (Join-Path $clientDir "client.json") -Encoding UTF8
$registry += [pscustomobject]$manifest
$registry | ConvertTo-Json | Set-Content -Path $registryPath -Encoding UTF8

$opsDir = Split-Path $MyInvocation.MyCommand.Path
@"
# Start client instance '$Name' (bridge port $port)
powershell -ExecutionPolicy Bypass -File "$opsDir\start-client.ps1" -Name "$Name" -Root "$Root"
"@ | Set-Content -Path (Join-Path $clientDir "start.ps1") -Encoding ASCII

Write-Host ""
Write-Host "DONE. Client instance created: $clientDir" -ForegroundColor Green
Note "bridge port : $port   stage: http://localhost:$port/stage"
Note "platform    : $Platform   room: $RoomId"
Note "renderer    : $Renderer"
Note "next steps  : 1) run start.ps1 in the client folder"
Note "              2) in stage Settings set avatar image + voice + persona"
Note "              3) fill the client's product data, test one live Q&A"
Note "              4) open the client's account in the billing system"
