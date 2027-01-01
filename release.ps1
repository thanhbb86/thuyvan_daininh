<#
.SYNOPSIS
    Script dong goi & phat hanh GitHub Release tu dong cho Thuy Van Dai Ninh (Windows PowerShell 5.1).
.EXAMPLE
    .\release.ps1 -Version "2.2.0" -Notes "Ho tro GitHub Token cho Private Repo"
    .\release.ps1 -Version "2.2.0" -Notes "Cap nhat noi bo" -LocalOnly
#>

param(
    [Parameter(Mandatory = $true)]
    [string]$Version,

    [string]$Notes = "Cập nhật phiên bản mới.",

    [switch]$LocalOnly,

    [switch]$SkipGitPush
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RootDir

$AppName = "Thủy Văn Đại Ninh"
$AppDirName = "ThuyVanDaiNinh"
$RepoSlug = "thanhbb86/thuyvan_daininh"
$UpdateZipName = "ThuyVanDaiNinh_update.zip"
$TagName = if ($Version.StartsWith("v")) { $Version } else { "v$Version" }
$CleanVer = $Version.TrimStart("v", "V")

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  PHAT HANH PHIEN BAN $TagName — $AppName" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# 1. Cap nhat APP_VERSION trong version.py
foreach ($f in @("version.py")) {
    if (Test-Path $f) {
        $txt = Get-Content $f -Raw -Encoding UTF8
        $txt = [regex]::Replace($txt, 'APP_VERSION\s*=\s*"[^"]+"', "APP_VERSION = `"$CleanVer`"")
        [System.IO.File]::WriteAllText((Join-Path $RootDir $f), $txt, (New-Object System.Text.UTF8Encoding($false)))
    }
}
Write-Host "[1/4] Da cap nhat APP_VERSION -> $CleanVer" -ForegroundColor Green

# 2. Dong goi tron bo (ThuyVanDaiNinh.exe + Uninstall.exe + update.zip + .sha256 + version.json + Setup_ThuyVanDaiNinh.exe)
Write-Host "[2/4] Dang chay installer/build_installer.py..." -ForegroundColor Yellow
python installer/build_installer.py --notes $Notes
if ($LASTEXITCODE -ne 0) { throw "build_installer.py that bai!" }

$OutDir = Join-Path $RootDir "dist_installer"
$ZipPath = Join-Path $OutDir $UpdateZipName
$ShaPath = Join-Path $OutDir "$UpdateZipName.sha256"
$SetupExePath = Join-Path $OutDir "ThuyVanDaiNinh_Setup_v$CleanVer.exe"
$HashVal = (Get-FileHash -Path $ZipPath -Algorithm SHA256).Hash.ToLower()

if ($LocalOnly) {
    Write-Host "`n[HOAN TAT - LOCAL ONLY] Goi cap nhat da san sang tai: $OutDir" -ForegroundColor Green
    exit 0
}

# 3. Commit & push ma nguon len nhanh main
if (-not $SkipGitPush) {
    Write-Host "[3/4] Dang commit & push ma nguon len nhanh main..." -ForegroundColor Yellow
    git add -A
    $st = git status --porcelain
    if ($st) {
        git commit -m "Release ${TagName}: $Notes"
        if ($LASTEXITCODE -ne 0) { throw "git commit that bai!" }
    }
    git push origin main
    if ($LASTEXITCODE -ne 0) { throw "git push that bai!" }
}

# 4. Tao GitHub Release qua gh CLI
Write-Host "[4/4] Dang tao GitHub Release $TagName tren $RepoSlug..." -ForegroundColor Yellow
gh auth status | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Chua dang nhap GitHub CLI! Hay chay 'gh auth login' truoc."
}

$ReleaseBody = @"
$Notes

---
- **Phiên bản:** ``$TagName``
- **SHA-256 (``$UpdateZipName``):** ``$HashVal``
"@

$Assets = @($ZipPath, $ShaPath)
if (Test-Path $SetupExePath) {
    $Assets += $SetupExePath
}
foreach ($extraName in @("ThuyDienDaiNinh_Trust.cer", "Cai_Chung_Chi_Noi_Bo.bat")) {
    $extraPath = Join-Path $OutDir $extraName
    if (Test-Path $extraPath) {
        $Assets += $extraPath
    }
}

gh release create $TagName @Assets --repo $RepoSlug --title "$AppName $TagName" --notes $ReleaseBody --latest
if ($LASTEXITCODE -ne 0) {
    throw "Tao GitHub Release that bai!"
}

Write-Host "`n============================================================" -ForegroundColor Green
Write-Host "  [THANH CONG] Da phat hanh $TagName!" -ForegroundColor Green
Write-Host "  URL: https://github.com/$RepoSlug/releases/tag/$TagName" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
