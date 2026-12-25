<#
.SYNOPSIS
    Cong cu tao chung chi tu ky noi bo (Self-Signed Code Signing) va ky so tu dong file .exe
    cho ung dung Thuy Van Dai Ninh (Windows PowerShell 5.1).

.DESCRIPTION
    - Khoa bi mat duoc luu an toan trong Windows Certificate Store (Cert:\CurrentUser\My),
      KHONG luu mat khau dang van ban thuan va KHONG dua len GitHub.
    - Chi xuat tep chung chi cong khai (.cer) ra thu muc certs\ de cai 1 lan len may noi bo.

.EXAMPLE
    .\installer\sign_tool.ps1 -InitCert
    .\installer\sign_tool.ps1 -FilePath "dist\ThuyVanDaiNinh\ThuyVanDaiNinh.exe"
#>

param(
    [switch]$InitCert,
    [string[]]$FilePath = @(),
    [switch]$VerifyOnly,
    [string]$Subject = "CN=Thuy Dien Dai Ninh - Noi Bo, O=Nha May Thuy Dien Dai Ninh",
    [string]$FriendlyName = "ThuyDienDaiNinh Internal CodeSigning",
    [int]$ValidYears = 10
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$CertsDir = Join-Path $RootDir "certs"
$CerPath = Join-Path $CertsDir "ThuyDienDaiNinh_Trust.cer"
$MetaPath = Join-Path $CertsDir "cert_info.json"

function Get-InternalCodeSignCert {
    # 1. Uu tien tim theo thumbprint da luu trong certs/cert_info.json
    if (Test-Path $MetaPath) {
        try {
            $meta = Get-Content $MetaPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($meta.thumbprint) {
                $found = Get-ChildItem -Path "Cert:\CurrentUser\My\$($meta.thumbprint)" -ErrorAction SilentlyContinue
                if ($found -and $found.HasPrivateKey -and $found.NotAfter -gt (Get-Date)) {
                    return $found
                }
            }
        } catch {
            # Bo qua loi doc JSON, tim theo FriendlyName ben duoi
        }
    }

    # 2. Tim theo FriendlyName trong Cert:\CurrentUser\My
    $candidates = Get-ChildItem -Path "Cert:\CurrentUser\My" -CodeSigningCert -ErrorAction SilentlyContinue |
        Where-Object { $_.FriendlyName -eq $FriendlyName -and $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date) } |
        Sort-Object NotAfter -Descending

    if ($candidates) {
        return $candidates | Select-Object -First 1
    }
    return $null
}

function Ensure-InternalCodeSignCert {
    New-Item -ItemType Directory -Path $CertsDir -Force | Out-Null
    $cert = Get-InternalCodeSignCert
    if (-not $cert) {
        Write-Host "[SIGN] Dang tao chung chi tu ky noi bo moi ($ValidYears nam)..." -ForegroundColor Cyan
        $cert = New-SelfSignedCertificate `
            -Type CodeSigningCert `
            -Subject $Subject `
            -FriendlyName $FriendlyName `
            -KeyAlgorithm RSA `
            -KeyLength 3072 `
            -HashAlgorithm SHA256 `
            -CertStoreLocation "Cert:\CurrentUser\My" `
            -NotAfter (Get-Date).AddYears($ValidYears)
        Write-Host "[SIGN] Da tao chung chi thanh cong! Thumbprint: $($cert.Thumbprint)" -ForegroundColor Green
    } else {
        Write-Host "[SIGN] Dang su dung chung chi noi bo hien co. Thumbprint: $($cert.Thumbprint)" -ForegroundColor Green
    }

    # Xuat tep cong khai .cer (KHONG chua khoa bi mat)
    Export-Certificate -Cert $cert -FilePath $CerPath -Type CERT -Force | Out-Null

    $metaObj = [ordered]@{
        friendly_name = $cert.FriendlyName
        subject       = $cert.Subject
        thumbprint    = $cert.Thumbprint
        not_before    = $cert.NotBefore.ToString("yyyy-MM-dd HH:mm:ss")
        not_after     = $cert.NotAfter.ToString("yyyy-MM-dd HH:mm:ss")
        public_cer    = "ThuyDienDaiNinh_Trust.cer"
    }
    $metaJson = $metaObj | ConvertTo-Json -Depth 3
    [System.IO.File]::WriteAllText($MetaPath, $metaJson, (New-Object System.Text.UTF8Encoding($false)))

    Write-Host "[SIGN] Da xuat chung chi cong khai: $CerPath" -ForegroundColor Green
    return $cert
}

function Invoke-SignSingleFile {
    param(
        [Parameter(Mandatory = $true)][string]$TargetPath,
        [Parameter(Mandatory = $true)]$Cert
    )

    if (-not (Test-Path $TargetPath)) {
        throw "Khong tim thay tep can ky: $TargetPath"
    }

    $fullPath = (Resolve-Path $TargetPath).Path
    $tsServers = @(
        "http://timestamp.digicert.com",
        "http://timestamp.sectigo.com"
    )

    $signed = $false
    foreach ($ts in $tsServers) {
        try {
            $res = Set-AuthenticodeSignature -FilePath $fullPath -Certificate $Cert -HashAlgorithm SHA256 -TimestampServer $ts -ErrorAction Stop
            if ($res.SignerCertificate -and $res.SignerCertificate.Thumbprint -eq $Cert.Thumbprint) {
                $signed = $true
                Write-Host "[SIGN] Da ky + dong dau thoi gian ($ts): $(Split-Path -Leaf $fullPath)" -ForegroundColor Green
                break
            }
        } catch {
            Write-Host "[SIGN] Canh bao: Khong ket noi duoc may chu timestamp $ts ($($_.Exception.Message))" -ForegroundColor Yellow
        }
    }

    if (-not $signed) {
        # Fallback ky offline neu may khong co Internet
        $res = Set-AuthenticodeSignature -FilePath $fullPath -Certificate $Cert -HashAlgorithm SHA256 -ErrorAction Stop
        if (-not $res.SignerCertificate -or $res.SignerCertificate.Thumbprint -ne $Cert.Thumbprint) {
            throw "Ky so that bai cho tep: $fullPath (Status: $($res.Status))"
        }
        Write-Host "[SIGN] Da ky offline (khong timestamp): $(Split-Path -Leaf $fullPath)" -ForegroundColor Yellow
    }

    $check = Get-AuthenticodeSignature -FilePath $fullPath
    $hasTs = if ($check.TimeStamperCertificate) { "Co timestamp" } else { "Khong timestamp" }
    if ($check.Status -eq "Valid") {
        Write-Host "[VERIFY] $(Split-Path -Leaf $fullPath) -> Valid (Da tin cay tren may nay, $hasTs)" -ForegroundColor Green
    } elseif ($check.SignerCertificate -and $check.SignerCertificate.Thumbprint -eq $Cert.Thumbprint) {
        Write-Host "[VERIFY] $(Split-Path -Leaf $fullPath) -> Da ky hop le ($hasTs | Luu y: chay Cai_Chung_Chi_Noi_Bo.bat 1 lan de Windows hien Valid)" -ForegroundColor Cyan
    } else {
        throw "Xac minh chu ky that bai cho $fullPath (Status=$($check.Status))"
    }
}

# --- Entrypoint ---
if ($VerifyOnly) {
    foreach ($fp in $FilePath) {
        $sig = Get-AuthenticodeSignature -FilePath $fp
        $tp = if ($sig.SignerCertificate) { $sig.SignerCertificate.Thumbprint } else { "NONE" }
        $ts = if ($sig.TimeStamperCertificate) { $sig.TimeStamperCertificate.Subject } else { "NONE" }
        Write-Host "[CHECK] $(Split-Path -Leaf $fp) | Status=$($sig.Status) | Thumbprint=$tp | Timestamp=$ts"
    }
    exit 0
}

if ($InitCert) {
    Ensure-InternalCodeSignCert | Out-Null
    if ($FilePath.Count -eq 0) {
        exit 0
    }
}

if ($FilePath.Count -gt 0) {
    $cert = Get-InternalCodeSignCert
    if (-not $cert) {
        throw "Chua khoi tao chung chi tu ky noi bo! Hay chay '.\installer\sign_tool.ps1 -InitCert' truoc."
    }
    foreach ($fp in $FilePath) {
        Invoke-SignSingleFile -TargetPath $fp -Cert $cert
    }
}
