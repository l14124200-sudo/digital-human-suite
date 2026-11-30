# ============================================================================
#  win-setup.ps1 - One-shot Windows-side setup for the Xiaoya bridge.
#
#  What it does (idempotent - safe to re-run; finished steps are skipped):
#    1. Check Python 3.12 (stops with instructions if missing; installs nothing)
#    2. Create .venv in the repo dir (skip if present)
#    3. Install requirements.txt via the Tsinghua PyPI mirror
#    4. Locate a static ffmpeg build and handle PATH for this session
#    5. Copy the preset design voice into <repo>\voices (skip if present)
#    6. Create config.json from config.example.json - NEVER overwrites an
#       existing config.json - and fill ONLY the missing tts fields:
#       voices_dir / omnivoice_base / voice. Written as UTF-8 WITHOUT BOM
#       (the bridge reads config.json as plain utf-8; a BOM breaks it).
#    7. Create key.txt placeholder and open it in Notepad so the user can
#       paste the real DeepSeek API key. This script never writes a real key.
#
#  Usage:
#    powershell -ExecutionPolicy Bypass -File .\win-setup.ps1 [-RepoDir C:\xiaoya]
# ============================================================================
[CmdletBinding()]
param(
    [string]$RepoDir = "C:\xiaoya"
)

$ErrorActionPreference = "Stop"
$Mirror  = "https://pypi.tuna.tsinghua.edu.cn/simple"
$PackDir = $PSScriptRoot
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Step($n, $msg) { Write-Host ""; Write-Host "==> [$n] $msg" -ForegroundColor Cyan }
function Note($msg)     { Write-Host "    $msg" }
function Warn($msg)     { Write-Host "    [WARN] $msg" -ForegroundColor Yellow }
function Fail($msg)     { Write-Host "[FAIL] $msg" -ForegroundColor Red; exit 1 }

function Set-IfEmpty($obj, $name, $value) {
    $prop = $obj.PSObject.Properties[$name]
    if (-not $prop) {
        $obj | Add-Member -NotePropertyName $name -NotePropertyValue $value
    } elseif ([string]::IsNullOrWhiteSpace([string]$prop.Value)) {
        $obj.$name = $value
    }
}

if (-not (Test-Path $RepoDir)) {
    Fail "repo dir not found: $RepoDir (copy the xiaoya source there first, or pass -RepoDir)"
}
Set-Location $RepoDir

# ---------------------------------------------------------------- Python
Step 1 "check Python 3.12"
$pyExe = $null
$py = Get-Command python.exe -ErrorAction SilentlyContinue
if ($py) {
    $v = (& python.exe --version 2>&1 | Out-String).Trim()
    if ($v -match "Python 3\.12") { $pyExe = $py.Source; Note "found: $v ($pyExe)" }
}
if (-not $pyExe) {
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) {
        $p = (& py.exe -3.12 -c "import sys; print(sys.executable)" 2>$null | Out-String).Trim()
        if ($p -and (Test-Path $p)) { $pyExe = $p; Note "found via py launcher: $pyExe" }
    }
}
if (-not $pyExe) {
    Fail "Python 3.12 not found. Install python-3.12.x-amd64.exe from python.org, tick 'Add python.exe to PATH' on the first screen, then re-run this script."
}

# ---------------------------------------------------------------- venv
Step 2 "python venv (.venv)"
$venvPy = Join-Path $RepoDir ".venv\Scripts\python.exe"
if (Test-Path $venvPy) {
    Note ".venv exists, skip"
} else {
    & $pyExe -m venv .venv
    if (-not (Test-Path $venvPy)) { Fail "venv creation failed" }
    Note "created .venv"
}

# ---------------------------------------------------------------- pip deps
Step 3 "install bridge requirements (Tsinghua mirror)"
& $venvPy -m pip install -i $Mirror -r (Join-Path $RepoDir "requirements.txt")
if ($LASTEXITCODE -ne 0) { Fail "pip install failed - check network / mirror reachability, then re-run" }
Note "requirements installed"

# ---------------------------------------------------------------- ffmpeg
Step 4 "ffmpeg (static build)"
$ffBin = $null
$ff = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
if ($ff) {
    $ffBin = Split-Path $ff.Source
    Note "already on PATH: $($ff.Source)"
} else {
    foreach ($cand in @("$RepoDir\ffmpeg\bin", "$PackDir\ffmpeg\bin", "C:\ffmpeg\bin")) {
        if (Test-Path (Join-Path $cand "ffmpeg.exe")) { $ffBin = $cand; break }
    }
    if ($ffBin) {
        $env:Path = "$ffBin;$env:Path"
        Note "found static build at $ffBin (added to PATH for this session; start-all.ps1 does the same at launch)"
    } else {
        Warn "ffmpeg not found. Download the static build:"
        Warn "  https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
        Warn "  extract it so ffmpeg.exe lands in $RepoDir\ffmpeg\bin\ , then re-run this script."
    }
}

# ---------------------------------------------------------------- preset voice
Step 5 "preset design voice"
$voicesDst = Join-Path $RepoDir "voices"
$presetSrc = Join-Path $PackDir "voices\preset-design\design.json"
$presetDst = Join-Path $voicesDst "preset-design"
if (Test-Path (Join-Path $presetDst "design.json")) {
    Note "preset voice already in place, skip"
} elseif (Test-Path $presetSrc) {
    New-Item -ItemType Directory -Force $presetDst | Out-Null
    Copy-Item $presetSrc $presetDst
    Note "copied preset-design -> $presetDst"
} else {
    Warn "preset voice not found in deploy pack: $presetSrc"
}

# ---------------------------------------------------------------- config.json
Step 6 "config.json"
$cfgPath = Join-Path $RepoDir "config.json"
if (Test-Path $cfgPath) {
    Note "config.json already exists - left completely untouched"
    Note "(if you ever need a fresh one: rename it away yourself, then re-run)"
} else {
    $raw = [IO.File]::ReadAllText((Join-Path $RepoDir "config.example.json"), [Text.Encoding]::UTF8)
    $cfg = $raw | ConvertFrom-Json
    if (-not $cfg.tts) { $cfg | Add-Member -NotePropertyName tts -NotePropertyValue ([pscustomobject]@{}) }
    Set-IfEmpty $cfg.tts "voices_dir"     $voicesDst
    Set-IfEmpty $cfg.tts "omnivoice_base" "http://127.0.0.1:9877"
    Set-IfEmpty $cfg.tts "voice"          "preset-design"
    $json = $cfg | ConvertTo-Json -Depth 20
    [IO.File]::WriteAllText($cfgPath, $json, $Utf8NoBom)
    Note "created config.json from config.example.json; filled only missing tts fields"
    Note "STILL TO DO BY HAND: put the real Vidu API key into vidu.api_key in config.json"
    Note "(the avatar itself is picked later on the stage page - the vidu.avatar_id"
    Note " field in this file is NOT read by the code, filling only it does nothing)"
}

# ---------------------------------------------------------------- key.txt
Step 7 "key.txt (DeepSeek API key - filled in by the user)"
$keyPath = Join-Path $RepoDir "key.txt"
if (Test-Path $keyPath) {
    Note "key.txt already exists - left untouched"
} else {
    [IO.File]::WriteAllText($keyPath, "REPLACE_THIS_LINE_WITH_YOUR_DEEPSEEK_API_KEY", $Utf8NoBom)
    Note "created placeholder key.txt - Notepad will open now."
    Note "In Notepad: select all (Ctrl+A), paste ONLY the DeepSeek key"
    Note "(a single line starting with sk-), then save (Ctrl+S) and close Notepad."
    Note "Never send the filled key in chat and never screenshot it."
    Start-Process notepad.exe $keyPath -Wait
}

Write-Host ""
Write-Host "==============================================================" -ForegroundColor Green
Write-Host " win-setup DONE."
Write-Host " Remaining manual bits:"
Write-Host "   1. vidu.api_key in config.json (see step 6 note)"
Write-Host "   2. key.txt filled with the DeepSeek key (step 7)"
Write-Host " Then start everything with:  .\start-all.ps1"
Write-Host "==============================================================" -ForegroundColor Green
