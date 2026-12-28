<#
.SYNOPSIS
  拾光 Windows 安装器构建脚本（Inno Setup 6）。

.DESCRIPTION
  1) 可选：调用 PyInstaller 生成 one-dir 载荷（dist\拾光）；
  2) 从 main_qt.py 解析 APP_VERSION，作为安装器版本号唯一来源；
  3) 校验载荷（主程序、_internal、可选模型）；
  4) 调用 ISCC 编译主安装器，可选编译独立 AI 模型包；
  5) 输出产物路径、大小、SHA256 供发版记录。

  必须在 Windows 上运行：PyInstaller 不支持交叉编译，ISCC 仅提供 Windows 版本。

.PARAMETER IncludeModels
  把 AI 模型编译进主安装器（作为可选组件，默认勾选，用户可取消）。
  不指定时主安装器不含模型（模型许可待确认的安全默认）。

.PARAMETER BuildModelPack
  额外编译独立模型包（installer\shiguang-models.iss）。

.PARAMETER Build
  先执行 PyInstaller 重建载荷（要求当前 venv 已装 requirements.txt）。

.EXAMPLE
  .\installer\build-installer.ps1
  .\installer\build-installer.ps1 -IncludeModels
  .\installer\build-installer.ps1 -IncludeModels -DiskSpanning
  .\installer\build-installer.ps1 -BuildModelPack
  .\installer\build-installer.ps1 -Build -IncludeModels
#>
[CmdletBinding()]
param(
    [string]$PayloadDir = '',
    [string]$ExeName = '',
    [string]$ModelsDir = '',
    [string]$OutputDir = '',
    [string]$InnoCompiler = '',
    [switch]$IncludeModels,
    [switch]$BuildModelPack,
    [switch]$Build,
    [switch]$DiskSpanning
)

$ErrorActionPreference = 'Stop'
$script:RepoRoot = Split-Path -Parent $PSScriptRoot
$script:InstallerDir = $PSScriptRoot

function Write-Step([string]$Text) {
    Write-Host ''
    Write-Host "==> $Text" -ForegroundColor Cyan
}

function Resolve-Iscc {
    if ($InnoCompiler) {
        if (-not (Test-Path $InnoCompiler)) { throw "指定的 ISCC 不存在：$InnoCompiler" }
        return $InnoCompiler
    }
    $cands = @()
    if (${env:ProgramFiles(x86)}) { $cands += (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe') }
    if ($env:ProgramFiles)        { $cands += (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe') }
    if ($env:LOCALAPPDATA)        { $cands += (Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe') }
    foreach ($c in $cands) { if (Test-Path $c) { return $c } }
    $cmd = Get-Command 'ISCC.exe' -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    throw '未找到 ISCC.exe。请安装 Inno Setup 6，或用 -InnoCompiler 指定路径。'
}

# ---------------------------------------------------------------- 版本号
Write-Step '解析版本号（来源 main_qt.py 的 APP_VERSION）'
$mainPy = Join-Path $script:RepoRoot 'main_qt.py'
if (-not (Test-Path $mainPy)) { throw "找不到 $mainPy" }

$verLine = Select-String -Path $mainPy -Pattern '^APP_VERSION\s*=\s*"([^"]+)"' | Select-Object -First 1
if (-not $verLine) { throw '未能从 main_qt.py 解析 APP_VERSION，请检查文件格式' }
$AppVersion = $verLine.Matches[0].Groups[1].Value

$seg = $AppVersion.Split('.')
$quad = @()
for ($i = 0; $i -lt 4; $i++) {
    if ($i -lt $seg.Count -and $seg[$i] -match '^\d+$') { $quad += $seg[$i] } else { $quad += '0' }
}
$VerQuad = $quad -join '.'
Write-Host "    APP_VERSION = $AppVersion    VersionInfoVersion = $VerQuad"

# ---------------------------------------------------------------- 可选：重建载荷
if ($Build) {
    Write-Step 'PyInstaller 重建 one-dir 载荷'
    $pyArgs = @(
        '-m', 'PyInstaller', '--noconfirm', '--clean',
        '--windowed', '--onedir',
        '--name', '拾光',
        '--icon', (Join-Path $script:RepoRoot 'icon.ico'),
        '--exclude-module', 'tkinter'
    )
    $srcModels = Join-Path $script:RepoRoot 'models'
    if (Test-Path $srcModels) {
        # onedir 模式下 PyInstaller 6 会把数据放进 _internal\models，正好是 sys._MEIPASS\models
        $pyArgs += @('--add-data', "$srcModels;models")
        Write-Host "    随包打入模型：$srcModels"
    } else {
        Write-Warning "未找到源码目录 models\，本次载荷不含 AI 模型"
    }
    $pyArgs += $mainPy
    Push-Location $script:RepoRoot
    try { & python @pyArgs } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 失败，退出码 $LASTEXITCODE" }
}

# ---------------------------------------------------------------- 载荷校验
Write-Step '校验 one-dir 载荷'
if (-not $PayloadDir) { $PayloadDir = Join-Path $script:RepoRoot 'dist\拾光' }
if (-not (Test-Path $PayloadDir)) { throw "载荷目录不存在：$PayloadDir（先执行 -Build 或手动 PyInstaller）" }
$PayloadDir = (Resolve-Path $PayloadDir).Path

if (-not $ExeName) {
    $cand = Get-ChildItem -Path $PayloadDir -Filter '拾光*.exe' -File |
            Sort-Object LastWriteTime -Descending
    if (-not $cand) { throw "载荷目录内未找到 拾光*.exe：$PayloadDir" }
    $ExeName = @($cand)[0].Name
    Write-Host "    自动识别主程序：$ExeName"
}
if (-not (Test-Path (Join-Path $PayloadDir $ExeName))) { throw "主程序不存在：$ExeName" }
$internalDir = Join-Path $PayloadDir '_internal'
if (-not (Test-Path $internalDir)) { throw '载荷缺少 _internal 目录，不是有效的 one-dir 产物' }

$payloadModels = Join-Path $internalDir 'models'
$hasBirefnet = Test-Path (Join-Path $payloadModels 'birefnet\model.onnx')
$hasRmbg = Test-Path (Join-Path $payloadModels 'rmbg\model.onnx')
$hasU2net = Test-Path (Join-Path $payloadModels 'u2net\u2net.onnx')
Write-Host ("    模型：birefnet={0} rmbg={1} u2net={2}" -f $hasBirefnet, $hasRmbg, $hasU2net)

if ($IncludeModels -and -not ($hasBirefnet -or $hasRmbg)) {
    throw '要求 -IncludeModels，但载荷 _internal\models 内没有 birefnet 或 rmbg 模型'
}

$payloadSizeMB = [math]::Round((Get-ChildItem $PayloadDir -Recurse -File | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "    载荷体积：$payloadSizeMB MB"

# ---------------------------------------------------------------- 编译主安装器
Write-Step '编译主安装器（shiguang.iss）'
$iscc = Resolve-Iscc
$outDir = if ($OutputDir) { $OutputDir } else { Join-Path $script:InstallerDir 'Output' }

$defines = @(
    "/DAppVersion=$AppVersion",
    "/DVerQuad=$VerQuad",
    "/DAppExe=$ExeName",
    "/DPayloadDir=`"$PayloadDir`"",
    "/DOutputDir=`"$outDir`""
)
if ($IncludeModels) { $defines += '/DIncludeModels=1' } else { $defines += '/DIncludeModels=0' }
if ($DiskSpanning)  { $defines += '/DDiskSpanning' }

$mainIss = Join-Path $script:InstallerDir 'shiguang.iss'
Write-Host "    ISCC：$iscc"
Write-Host ("    Define：{0}" -f ($defines -join ' '))
& $iscc '/Qp' @defines $mainIss
if ($LASTEXITCODE -ne 0) { throw "主安装器编译失败，退出码 $LASTEXITCODE" }

# ---------------------------------------------------------------- 可选：独立模型包
if ($BuildModelPack) {
    Write-Step '编译独立 AI 模型包（shiguang-models.iss）'
    if (-not $ModelsDir) {
        $ModelsDir = if ($hasBirefnet -or $hasRmbg) { $payloadModels } else { Join-Path $script:RepoRoot 'models' }
    }
    if (-not (Test-Path $ModelsDir)) { throw "模型目录不存在：$ModelsDir" }
    $ModelsDir = (Resolve-Path $ModelsDir).Path
    Write-Host "    模型来源：$ModelsDir"

    $defs = @(
        "/DAppVersion=$AppVersion",
        "/DVerQuad=$VerQuad",
        "/DModelsDir=`"$ModelsDir`"",
        "/DOutputDir=`"$outDir`""
    )
    if ($DiskSpanning) { $defs += '/DDiskSpanning' }

    $modelsIss = Join-Path $script:InstallerDir 'shiguang-models.iss'
    & $iscc '/Qp' @defs $modelsIss
    if ($LASTEXITCODE -ne 0) { throw "模型包编译失败，退出码 $LASTEXITCODE" }
}

# ---------------------------------------------------------------- 产物清单
Write-Step '产物清单'
$outputs = Get-ChildItem -Path $outDir -File |
           Where-Object { $_.Name -like "*$AppVersion*" } |
           Sort-Object LastWriteTime -Descending
foreach ($f in $outputs) {
    $hash = (Get-FileHash $f.FullName -Algorithm SHA256).Hash
    Write-Host ("    {0}  {1:N1} MB  SHA256={2}" -f $f.Name, ($f.Length / 1MB), $hash)
}
$total = ($outputs | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("    合计 {0:N1} MB" -f $total)
if ($total -gt 2048 -and -not $DiskSpanning) {
    Write-Warning '产物超过 2 GB，单文件 setup 可能无法正常生成/传输；请加 -DiskSpanning 分卷'
}

Write-Step '完成'
Write-Host '  以下步骤只能在 Windows 实机完成（Linux/macOS 无法交叉编译）：'
Write-Host '   1) 干净 Win10/11 非管理员账户安装 → 开始菜单/桌面快捷方式、程序可启动'
Write-Host '   2) 校验 {app}\_internal\models、字体 Microsoft YaHei UI、Qt 插件加载'
Write-Host '   3) 首次启动应弹出版本更新说明，且 {app}\.shiguang_ver 写入正常'
Write-Host '   4) 覆盖安装升级（5.2 → 5.3）与卸载残留检查'
