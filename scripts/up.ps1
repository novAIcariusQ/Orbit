# Orbit: bring the project up with a single command (Windows).
#   .\scripts\up.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\up.ps1
#
# Steps: check Docker, create .env, generate SECRET_KEY, build the image, start the
# containers, wait for the API to become healthy, apply migrations, print a summary.
#
# NOTE: keep this file ASCII-only. Windows PowerShell 5.1 reads .ps1 files without a
# BOM using the system ANSI code page, and non-ASCII text would break parsing on some
# machines.
[CmdletBinding()]
param(
    [switch]$SkipBuild,
    [int]$TimeoutSeconds = 180
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function New-Base64Secret {
    param([int]$Bytes = 48)

    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $buffer = New-Object byte[] $Bytes
    $rng.GetBytes($buffer)
    return [Convert]::ToBase64String($buffer)
}

# Docker writes progress to stderr. In Windows PowerShell 5.1 a redirected stderr
# turns into a terminating error while ErrorActionPreference is Stop, so every
# native call whose output is captured runs with the preference relaxed.
function Invoke-NativeCapture {
    param([scriptblock]$Body)

    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        return & $Body
    }
    finally {
        $ErrorActionPreference = $previous
    }
}

function Get-ComposeServiceHealth {
    param([string]$Service)

    return Invoke-NativeCapture {
        $container = (docker compose ps -q $Service) 2>$null
        if (-not $container) { return 'missing' }
        $health = (docker inspect --format '{{.State.Health.Status}}' $container) 2>$null
        if ($health) { return $health }
        return (docker inspect --format '{{.State.Status}}' $container) 2>$null
    }
}

# --- 1. Docker must answer before anything else makes sense ---
$serverVersion = Invoke-NativeCapture { docker version --format '{{.Server.Version}}' 2>$null }
if ($LASTEXITCODE -ne 0) {
    Write-Host '[!] Docker is not responding. Start Docker Desktop and run the script again.' -ForegroundColor Red
    exit 1
}
Write-Host "[=] Docker $serverVersion is up"

# --- 2. Configuration ---
if (-not (Test-Path '.env')) {
    Copy-Item '.env.example' '.env'
    $secret = New-Base64Secret
    $lines = Get-Content '.env' -Encoding UTF8 | ForEach-Object {
        if ($_ -match '^SECRET_KEY=') { "SECRET_KEY=$secret" } else { $_ }
    }
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllLines((Join-Path $root '.env'), $lines, $utf8NoBom)
    Write-Host '[+] .env created, SECRET_KEY generated'
    Write-Host '[!] Fill in GITHUB_* , SMTP_* and TOKEN_ENCRYPTION_KEY in .env'
}
else {
    Write-Host '[=] .env already exists, leaving it untouched'
}

# --- 3. Build and start ---
if ($SkipBuild) {
    Write-Host '[*] docker compose up -d'
    docker compose up -d
}
else {
    Write-Host '[*] docker compose up -d --build'
    docker compose up -d --build
}
if ($LASTEXITCODE -ne 0) {
    Write-Host '[!] docker compose up failed. See the output above.' -ForegroundColor Red
    exit 1
}

# --- 4. Wait for the API ---
Write-Host "[*] waiting up to $TimeoutSeconds s for the api container to become healthy..."
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
$state = Get-ComposeServiceHealth -Service 'api'
while ($state -ne 'healthy' -and (Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 3
    $state = Get-ComposeServiceHealth -Service 'api'
}

if ($state -ne 'healthy') {
    Write-Host "[!] api did not become healthy. Last known state: $state" -ForegroundColor Red
    Write-Host '    Last API log lines:' -ForegroundColor Red
    docker compose logs --tail 25 api
    exit 1
}

# --- 5. Migrations ---
Write-Host '[*] applying migrations'
docker compose exec -T api alembic upgrade head
if ($LASTEXITCODE -ne 0) {
    Write-Host '[!] alembic upgrade head failed. See the output above.' -ForegroundColor Red
    exit 1
}

# --- 6. Summary ---
$domainMatch = Select-String -Path '.env' -Pattern '^DOMAIN=([^\s#]+)'
$domain = if ($domainMatch) { $domainMatch.Matches[0].Groups[1].Value } else { 'localhost' }

Write-Host ''
Write-Host 'Services:'
docker compose ps --format '{{.Service}}: {{.Status}}'
Write-Host ''
Write-Host "[+] Ready. Open https://$domain" -ForegroundColor Green
Write-Host "    Readiness:   curl.exe -k https://$domain/readyz"
Write-Host '    Doctor:      docker compose exec api python -m app.cli doctor'
Write-Host '    First admin: docker compose exec api python -m app.cli create-admin (stage 3)'
