# UTF-8
# 拾光 5.2 Windows 打包脚本（PyInstaller one-dir）
# 用法：powershell -ExecutionPolicy Bypass -File build.ps1
# 前置：pip install -r requirements.txt

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$name = "拾光5.2"
Write-Host "==> 清理旧产物"
if (Test-Path "build") { Remove-Item "build" -Recurse -Force }
if (Test-Path "dist\$name") { Remove-Item "dist\$name" -Recurse -Force }

Write-Host "==> PyInstaller 构建"
pyinstaller --clean --noconfirm "$name.spec"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败" }

Write-Host "==> 复制模型（存在才复制）"
$modelsSrc = Join-Path $root "models"
$modelsDst = Join-Path $root "dist\$name\_internal\models"
if (Test-Path $modelsSrc) {
    New-Item -ItemType Directory -Force -Path $modelsDst | Out-Null
    Copy-Item "$modelsSrc\*" $modelsDst -Recurse -Force
    Write-Host "    模型已复制到 _internal\models"
} else {
    Write-Warning "未找到 models/，发布包将不含 AI 抠图模型"
}

Write-Host "==> 生成校验和"
$exe = Join-Path $root "dist\$name\$name.exe"
Get-FileHash $exe -Algorithm SHA256 |
    ForEach-Object { "$($_.Hash)  $name.exe" } |
    Set-Content -Encoding ASCII (Join-Path $root "dist\$name\SHA256SUMS.txt")

Write-Host "==> 完成：dist\$name\$name.exe"
