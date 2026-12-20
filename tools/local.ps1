param([ValidateSet('start','check','stop','copy-key')][string]$Action='start')
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$url='http://127.0.0.1:8766'
$homeDir=Join-Path $env:LOCALAPPDATA 'RouteMind'
$file=Join-Path $homeDir 'standalone.key'
if (!(Test-Path -LiteralPath $file)) {
    if ($Action -eq 'copy-key') { throw 'Start RouteMind once before copying the key.' }
    [void][IO.Directory]::CreateDirectory($homeDir)
    $bytes=New-Object byte[] 32
    $rng=[Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $key=[BitConverter]::ToString($bytes).Replace('-','').ToLowerInvariant()
    $stream=[IO.File]::Open($file,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
    try { $stream.Write([Text.Encoding]::ASCII.GetBytes($key),0,64) } finally { $stream.Dispose() }
}
$env:ROUTEMIND_KEY=[IO.File]::ReadAllText($file).Trim()
if ($env:ROUTEMIND_KEY -cnotmatch '^[0-9a-f]{64}$') { throw 'Invalid standalone key file.' }
if ($Action -eq 'copy-key') {
    Set-Clipboard -Value $env:ROUTEMIND_KEY
    Write-Host 'Private key copied. Paste into the planner, then clear your clipboard.'
    exit 0
}
if (!(Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Install Docker Desktop first.' }
docker info --format '{{.OSType}}' | Out-Null
if ($LASTEXITCODE) { throw 'Start Docker Desktop in Linux container mode and retry.' }
if ($Action -eq 'stop') {
    docker compose -p routemind-standalone down
    exit $LASTEXITCODE
}
docker compose -p routemind-standalone up --build -d --wait --wait-timeout 150
if ($LASTEXITCODE) { throw 'Startup failed. Check Docker Desktop and local port 8766.' }
$health=Invoke-RestMethod -Uri "$url/health" -TimeoutSec 10
if ($health.status -ne 'ready' -or $health.model -ne 'adaptive_9802') { throw 'Unexpected planner status.' }
if ($Action -eq 'check') {
    $demo=Invoke-RestMethod -Method Post -Uri "$url/v1/demo" -TimeoutSec 30
    if (!$demo.valid -or $demo.customers -ne 70 -or $demo.final_distance -gt $demo.initial_distance) {
        throw 'Synthetic planning check failed.'
    }
    $headers=@{Authorization="Bearer $env:ROUTEMIND_KEY"}
    $sample=Invoke-RestMethod -Uri "$url/example.json" -TimeoutSec 10
    $payload=ConvertTo-Json -InputObject $sample.input -Depth 10 -Compress
    $plan=Invoke-RestMethod -Uri "$url/v1/optimize" -Method Post -ContentType 'application/json' -Body $payload -TimeoutSec 30
    if (!$plan.valid -or $plan.customers -ne 70) { throw 'Custom planning check failed.' }
    $stats=Invoke-RestMethod -Uri "$url/v1/metrics" -Headers $headers -TimeoutSec 10
    if ($stats.requests -lt 2 -or $stats.plans -lt 2) { throw 'Monitoring check failed.' }
    Write-Host 'Public demo, public upload and admin monitoring checks passed.'
} else {
    Start-Process -FilePath $url
}
Write-Host "RouteMind is running at $url"
