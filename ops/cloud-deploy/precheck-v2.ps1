# ============================================================
#  precheck-v2.ps1 — 环境预检（只读，不安装、不修改任何东西）
#  用法： powershell -ExecutionPolicy Bypass -File .\precheck-v2.ps1
#  依次输出：Windows 版本 / 管理员权限 / WSL 状态 / Python / ffmpeg /
#            显卡与显存 / 磁盘剩余，最后给出一句结论。
#
#  【v2 改了什么（2026-11-30）】
#  只改第 3 节「WSL 状态」的发行版判定，其余与 v1 完全一致。
#  v1 的毛病：直接把 `wsl.exe -l -v` 的控制台输出当字符串匹配 'Ubuntu'。
#  wsl.exe 输出的是 UTF-16，在中文控制台代码页下被错误解码成乱码，
#  2026-11-30 网咖实测中乱码串误命中 → 误报「已装 Ubuntu 发行版」，
#  实际一个发行版都没装，现场白折腾一轮。
#  v2 的改法（两路互证，都不依赖任何本地化输出文本）：
#    ① 主判据：读注册表 HKCU\...\Lxss 的子项——每个发行版一个子项，
#       DistributionName 是发行版名、Version 是 1/2（DWORD），与系统
#       语言/代码页无关；
#    ② 副证：把 `wsl.exe -l -q` 的输出重定向到临时文件，按原始字节
#       用 UTF-16LE 正确解码后再逐行比对发行版名。
#  两路任一命中即算数；WSL1/WSL2 的区分只认注册表 Version 值。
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

# ---------- 3. WSL 状态（v2：注册表主判 + UTF-16 正确解码副证） ----------
Line; Write-Host "3) WSL 状态"
$wslExe = Get-Command wsl.exe -ErrorAction SilentlyContinue

# 主判据：注册表 Lxss 子项（DistributionName / Version 均为结构化值，
# 不经过控制台代码页，不会被乱码污染）
function Get-LxssDistros {
    $lxss = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
    $out = @()
    if (Test-Path $lxss) {
        Get-ChildItem $lxss -ErrorAction SilentlyContinue | ForEach-Object {
            $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
            if ($p.DistributionName) {
                $out += [pscustomobject]@{
                    Name    = [string]$p.DistributionName
                    Version = $p.Version
                }
            }
        }
    }
    return $out
}

# 副证：wsl.exe -l -q 输出重定向到文件，按原始字节 UTF-16LE 解码后逐行取名字
function Get-WslListNames {
    $tmp = [IO.Path]::GetTempFileName()
    try {
        & cmd.exe /c "wsl.exe -l -q > `"$tmp`" 2>nul"
        $bytes = [IO.File]::ReadAllBytes($tmp)
        if ($bytes.Length -ge 2) {
            $text = [Text.Encoding]::Unicode.GetString($bytes) -replace "`0", ""
            return @($text -split "`r?`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        }
    } catch { }
    finally { Remove-Item $tmp -ErrorAction SilentlyContinue }
    return @()
}

$ubuntuDistro = $null   # 命中的 Ubuntu 发行版对象（Name/Version）
if (-not $wslExe) {
    Bad "wsl.exe 不存在：WSL 功能未启用"
    $issues += "WSL 未启用"
} else {
    $distros = @(Get-LxssDistros)
    foreach ($d in $distros) {
        $verText = if ($d.Version) { "WSL$($d.Version)" } else { "版本未知" }
        Write-Host "    发行版（注册表）：$($d.Name)  $verText"
    }
    $ubuntuDistro = $distros | Where-Object { $_.Name -match '^Ubuntu' } | Select-Object -First 1

    if (-not $ubuntuDistro) {
        # 注册表没命中再看副证（极少数情况下注册表项滞后于实际注册）
        $names = @(Get-WslListNames)
        foreach ($n in $names) { Write-Host "    发行版（wsl -l -q 解码）：$n" }
        $hit = $names | Where-Object { $_ -match '^Ubuntu' } | Select-Object -First 1
        if ($hit) { $ubuntuDistro = [pscustomobject]@{ Name = $hit; Version = $null } }
    }

    if ($ubuntuDistro) {
        Ok "已装 Ubuntu 发行版：$($ubuntuDistro.Name)"
        if ($ubuntuDistro.Version -eq 2) { Ok "该发行版运行在 WSL2" }
        elseif ($ubuntuDistro.Version -eq 1) { Warn "该发行版是 WSL1，OmniVoice 需要 WSL2：先执行 wsl --set-version $($ubuntuDistro.Name) 2 转换" }
        else { Warn "注册表里没有该发行版的 Version 值，无法确认是 WSL1 还是 WSL2（部署当天在 WSL 里跑 nvidia-smi 复核）" }
    } else {
        Warn "WSL 已启用但没装任何发行版（需要 wsl --install -d Ubuntu-22.04，且必须重启）"
    }
}
$wslReady = [bool]$ubuntuDistro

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
