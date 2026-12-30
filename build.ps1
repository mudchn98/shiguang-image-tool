# UTF-8
# 拾光 Windows 绿色版（one-dir）打包脚本
# 用法：powershell -ExecutionPolicy Bypass -File build.ps1 [-NoModels]
# 前置：pip install -r requirements.txt
#
# 与 installer/build-installer.ps1、拾光.spec 共用同一套参数：
#   * 版本号唯一来源：main_qt.py 的 APP_VERSION
#   * 产物：dist\拾光5.4\拾光5.4.exe + _internal
#   * 模型只包含 birefnet + u2net，RMBG-1.4 不随包分发（spec 内过滤）

param(
    [switch]$NoModels
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$name = "拾光5.4"

# ── 版本号：与 spec / 安装器脚本同源 ──
$verLine = Select-String -Path (Join-Path $root "main_qt.py") -Pattern '^APP_VERSION\s*=\s*"([^"]+)"' |
           Select-Object -First 1
if (-not $verLine) { throw "未能从 main_qt.py 解析 APP_VERSION" }
$appVersion = $verLine.Matches[0].Groups[1].Value
Write-Host "==> APP_VERSION = $appVersion"

if ($NoModels -and (Test-Path (Join-Path $root "models"))) {
    Write-Host "==> 跳过模型：临时改名 models 目录"
    Rename-Item (Join-Path $root "models") "models.__skip"
}

try {
    Write-Host "==> 清理旧产物"
    if (Test-Path "build") { Remove-Item "build" -Recurse -Force }
    if (Test-Path "dist\$name") { Remove-Item "dist\$name" -Recurse -Force }

    Write-Host "==> PyInstaller 构建（拾光5.4.spec）"
    pyinstaller --clean --noconfirm "拾光5.4.spec"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败" }
}
finally {
    if (Test-Path "models.__skip") {
        Rename-Item "models.__skip" "models"
        Write-Host "==> 已恢复 models 目录"
    }
}

# ── 载荷校验：只允许 birefnet / u2net ──
$payload = Join-Path $root "dist\$name"
$exe = Join-Path $payload "$name.exe"
if (-not (Test-Path $exe)) { throw "未生成主程序：$exe" }
$modelsDir = Join-Path $payload "_internal\models"
if (Test-Path $modelsDir) {
    $present = Get-ChildItem $modelsDir -Directory | Select-Object -ExpandProperty Name
    Write-Host ("==> 随包模型：{0}" -f ($present -join "、"))
    if ($present -contains "rmbg") {
        throw "载荷内出现 rmbg：RMBG-1.4 依许可不随包分发，请检查 拾光5.4.spec"
    }
    foreach ($m in $present) {
        if ($m -notin @("birefnet", "u2net")) { throw "载荷内出现未授权模型目录：$m" }
    }
} else {
    Write-Host "==> 未包含 AI 模型（models/ 不存在或为空）"
}

# ── 校验和 ──
Get-FileHash $exe -Algorithm SHA256 |
    ForEach-Object { "$($_.Hash)  $name.exe" } |
    Set-Content -Encoding ASCII (Join-Path $payload "SHA256SUMS.txt")

$sizeMB = [math]::Round((Get-ChildItem $payload -Recurse -File | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "==> 完成：dist\$name\$name.exe（$sizeMB MB）"
Write-Host "   安装器：.\installer\build-installer.ps1 -IncludeModels"
