# ============================================================
#  precheck.ps1 — 网咖试跑环境预检（只读，不安装、不修改任何东西）
#  用法： powershell -ExecutionPolicy Bypass -File .\precheck.ps1
#  依次输出：Windows 版本 / 管理员权限 / WSL 状态 / Python / ffmpeg /
#            显卡与显存 / 磁盘剩余，最后给出一句结论。
# ============================================================

$ErrorActionPreference = 'Continue'
$issues  = @()   # 硬伤（会导致无法完整试跑）
$warns   = @()   # 提醒（可继续，但要处理）

function Line { Write-Host ('-' * 60) }
function Ok($msg)   { Write-Host "[ OK ] $msg" -ForegroundColor Green }
function Bad($msg)  { Write-Host "[ X  ] $msg" -ForegroundColor Red }
function Warn($msg) { Write-Host "[ !  ] $msg" -ForegroundColor Yellow }

Write-Host ""
Write-Host "==== 小雅卖货版 · 网咖试跑环境预检 ===="
Write-Host ""

# ---------- 1. Windows 版本 ----------
Line; Write-Host "1) Windows 版本"
try {
    $os = Get-CimInstance Win32_OperatingSystem
    $disp = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction SilentlyContinue).DisplayVersion
    Write-Host "    $($os.Caption)  Build $($os.BuildNumber)  版本 $disp"
    if ([int]$os.BuildNumber -ge 19041) { Ok "系统版本满足 WSL2 要求（Build >= 19041）" }
    else { Bad "系统版本过旧，WSL2 可能不可用"; $issues += "Windows 版本过旧" }
} catch { Warn "读不到系统版本信息：$($_.Exception.Message)" }

# ---------- 2. 管理员权限 ----------
Line; Write-Host "2) 管理员权限"
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
$isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) { Ok "当前窗口是管理员权限" } else { Warn "当前窗口不是管理员（装 WSL2 / 系统级组件会被拦）" }

# ---------- 3. WSL 状态 ----------
Line; Write-Host "3) WSL 状态"
$wslExe = Get-Command wsl.exe -ErrorAction SilentlyContinue
$hasUbuntu22 = $false
if (-not $wslExe) {
    Bad "wsl.exe 不存在：WSL 功能未启用"
    $issues += "WSL 未启用"
} else {
    $listRaw = & wsl.exe -l -v 2>$null | Out-String
    # wsl 输出是 UTF-16，Out-String 后可能带空字符，清掉再匹配
    $list = $listRaw -replace "`0", ""
    if ($list -match 'Ubuntu') {
        Ok "已装 Ubuntu 发行版："
        ($list -split "`n") | ForEach-Object { if ($_.Trim()) { Write-Host "    $($_.Trim())" } }
        if ($list -match 'Ubuntu-22\.04') { $hasUbuntu22 = $true }
        if ($list -match 'VERSION\s+2' -or $list -match '\s2\s*$') { Ok "发行版运行在 WSL2" }
        else { Warn "发行版可能是 WSL1，需要转换（wsl --set-version <发行版> 2）" }
    } else {
        Warn "WSL 已启用但没装任何发行版（需要 wsl --install -d Ubuntu-22.04，且必须重启）"
    }
}
$wslReady = $wslExe -and ($hasUbuntu22 -or ($list -match 'Ubuntu'))

# ---------- 4. Python ----------
Line; Write-Host "4) Python"
$pyOk = $false
$pyCmd = Get-Command python.exe -ErrorAction SilentlyContinue
if ($pyCmd) {
    $v = (& python.exe --version 2>&1 | Out-String).Trim()
    Write-Host "    python -> $v  ($($pyCmd.Source))"
    if ($v -match '3\.12') { Ok "Python 3.12 已就位"; $pyOk = $true }
    elseif ($v -match '3\.') { Warn "有 Python 但不是 3.12，建议用外带包安装包另装 3.12" }
} else {
    $py312 = & py.exe -3.12 --version 2>$null
    if ($py312) { Ok "py 启动器里有 3.12：$py312"; $pyOk = $true }
    else { Warn "没找到 Python（用外带包 python-3.12.x-amd64.exe 安装）" }
}

# ---------- 5. ffmpeg ----------
Line; Write-Host "5) ffmpeg"
$ff = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
if ($ff) {
    $fv = (& ffmpeg.exe -version 2>$null | Select-Object -First 1)
    Ok "ffmpeg 已在 PATH：$fv"
} else {
    Warn "PATH 里没有 ffmpeg（用外带包静态版解压后把 bin 临时加入 PATH）"
}

# ---------- 6. 显卡与显存 ----------
Line; Write-Host "6) 显卡与显存"
$smi = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
$vramGB = 0
if ($smi) {
    $gpu = & nvidia-smi.exe --query-gpu=name,memory.total,memory.used --format=csv,noheader 2>$null
    Write-Host "    $gpu"
    if ($gpu -match '(\d+)\s*MiB') { $vramGB = [math]::Round([int]$Matches[1] / 1024, 1) }
    if ($vramGB -ge 12) { Ok "显存 ${vramGB}GB，OmniVoice（约 11GB）够用，但要先关掉占显存的游戏/程序" }
    elseif ($vramGB -ge 8) { Warn "显存 ${vramGB}GB，达到 README 下限，OmniVoice 可能吃紧" }
    else { Bad "显存 ${vramGB}GB < 8GB，OmniVoice 起不来"; $issues += "显存不足" }
    Write-Host "    当前占用显存的进程："
    & nvidia-smi.exe --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>$null | ForEach-Object { Write-Host "    $_" }
} else {
    Bad "nvidia-smi 不可用：驱动异常或不是 N 卡机器"
    $issues += "无可用 NVIDIA 显卡/驱动"
}

# ---------- 7. 磁盘剩余 ----------
Line; Write-Host "7) 磁盘剩余空间"
foreach ($d in @('C', 'D', 'E')) {
    try {
        $drive = Get-PSDrive $d -ErrorAction Stop
        $freeGB = [math]::Round($drive.Free / 1GB, 1)
        Write-Host "    ${d}: 剩余 ${freeGB} GB"
        if ($d -eq 'C') {
            if ($freeGB -ge 25) { Ok "C 盘空间够（WSL + 环境 + 模型缓存按 25GB 预留）" }
            else { Warn "C 盘剩余不足 25GB：模型/仓库放其他盘，WSL 用 --import 指定路径" }
        }
    } catch { }
}

# ---------- 结论 ----------
Line
Write-Host ""
if ($issues.Count -gt 0) {
    Bad "结论：不可完整试跑。硬伤：$($issues -join '；')"
    Write-Host "    应对：按 RUNBOOK 1.1 节降级（无声彩排）或终止，不要现场硬耗。"
} elseif (-not $wslReady -and -not $isAdmin) {
    Bad "结论：不能装 TTS（无管理员且 WSL 未就绪）。"
    Write-Host "    应对：走 RUNBOOK 1.1 节 L1 无声彩排，或换机器/改云主机。"
} elseif (-not $wslReady -and $isAdmin) {
    Warn "结论：可试跑，但要先装 WSL2 并重启一次。"
    Write-Host "    注意：重启前先确认本机不是「重启还原」，否则 WSL 装完会被抹掉，直接终止。"
} else {
    Ok "结论：可试跑。WSL 就绪，其余缺项（Python/ffmpeg）用外带包补齐即可。"
    if (-not $pyOk) { Write-Host "    提醒：Python 3.12 还没装，在外带包里。" }
}
Write-Host ""
