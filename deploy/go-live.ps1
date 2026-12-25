# Run the Aarogyam backend on this laptop, expose it with a Cloudflare quick tunnel,
# and deploy the static frontend to Vercel with /api and /health proxied to the tunnel.
#
# Opens two cmd windows with live logs:
#   "Aarogyam backend - live logs"  -> every API request (uvicorn)
#   "Aarogyam tunnel - live logs"   -> Cloudflare tunnel status
# Close both windows to take the site offline.
#
# The quick-tunnel URL changes every time the tunnel restarts, so run this script
# again after a restart: it redeploys the frontend pointing at the new URL.

param(
    [int]$Port = 8001,
    [string]$ProjectName = "aarogyam",
    [switch]$BackendOnly
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$DeployDir = Join-Path $PSScriptRoot $ProjectName
$TunnelLog = Join-Path $PSScriptRoot "tunnel.log"
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$LogConfig = Join-Path $PSScriptRoot "uvicorn-log.json"

function Find-Tool([string]$Name, [string[]]$Fallbacks) {
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($f in $Fallbacks) { if ($f -and (Test-Path $f)) { return $f } }
    return $null
}

function Wait-Http([string]$Url, [int]$Seconds) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
            if ($r.StatusCode -eq 200) { return $true }
        } catch { }
        Start-Sleep -Seconds 2
    }
    return $false
}

# --- 1. Backend -------------------------------------------------------------
if (-not (Test-Path $Python)) { throw "Python venv not found at $Python. Create it and install requirements.txt first." }

$listening = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listening) {
    Write-Host "Port $Port is already in use (PID $($listening[0].OwningProcess)); using the backend that is already running." -ForegroundColor Yellow
} else {
    Write-Host "Starting backend on http://127.0.0.1:$Port (live logs open in a new window)..." -ForegroundColor Cyan
    # 127.0.0.1 only: the internet reaches it solely through the tunnel.
    # --proxy-headers: rate limiting counts each visitor, not the tunnel, as the client.
    $backendCmd = "title Aarogyam backend - live logs & cd /d `"$Root`" & `"$Python`" -m uvicorn app.main:app --host 127.0.0.1 --port $Port --proxy-headers --forwarded-allow-ips=* --log-config `"$LogConfig`""
    Start-Process cmd.exe -ArgumentList "/k `"$backendCmd`""
}

if (-not (Wait-Http "http://127.0.0.1:$Port/health" 180)) { throw "Backend did not answer /health within 3 minutes. Check the backend window for errors." }
Write-Host "Backend is up: http://127.0.0.1:$Port" -ForegroundColor Green
if ($BackendOnly) { return }

# --- 2. Tunnel --------------------------------------------------------------
$Cloudflared = Find-Tool "cloudflared" @(
    "$env:LOCALAPPDATA\cloudflared\cloudflared.exe",
    "$env:ProgramFiles\cloudflared\cloudflared.exe",
    "${env:ProgramFiles(x86)}\cloudflared\cloudflared.exe"
)
if (-not $Cloudflared) { throw "cloudflared not found. Install it (winget install Cloudflare.cloudflared) and run this again." }

Remove-Item $TunnelLog -ErrorAction SilentlyContinue
Write-Host "Opening Cloudflare tunnel (live logs open in a new window)..." -ForegroundColor Cyan
$tunnelCmd = "title Aarogyam tunnel - live logs & `"$Cloudflared`" tunnel --no-autoupdate --url http://127.0.0.1:$Port --logfile `"$TunnelLog`""
Start-Process cmd.exe -ArgumentList "/k `"$tunnelCmd`""

$TunnelUrl = $null
for ($i = 0; $i -lt 60 -and -not $TunnelUrl; $i++) {
    Start-Sleep -Seconds 2
    if (Test-Path $TunnelLog) {
        $m = Select-String -Path $TunnelLog -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1
        if ($m) { $TunnelUrl = $m.Matches[0].Value }
    }
}
if (-not $TunnelUrl) { throw "Tunnel URL did not appear within 2 minutes. Check the tunnel window." }
Write-Host "Tunnel URL: $TunnelUrl" -ForegroundColor Green
if (-not (Wait-Http "$TunnelUrl/health" 90)) { Write-Host "Warning: tunnel not answering /health yet; continuing." -ForegroundColor Yellow }

# --- 3. Frontend bundle -----------------------------------------------------
New-Item -ItemType Directory -Force $DeployDir | Out-Null
Remove-Item (Join-Path $DeployDir "static") -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item (Join-Path $Root "static\index.html") (Join-Path $DeployDir "index.html") -Force
Copy-Item (Join-Path $Root "static") (Join-Path $DeployDir "static") -Recurse -Force

$csp = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; connect-src 'self'; object-src 'none'; base-uri 'self';"
$config = [ordered]@{
    rewrites = @(
        [ordered]@{ source = "/api/:path*"; destination = "$TunnelUrl/api/:path*" },
        [ordered]@{ source = "/health"; destination = "$TunnelUrl/health" },
        [ordered]@{ source = "/finder"; destination = "/static/finder.html" }
    )
    headers = @(
        [ordered]@{
            source = "/(.*)"
            headers = @(
                [ordered]@{ key = "X-Content-Type-Options"; value = "nosniff" },
                [ordered]@{ key = "X-Frame-Options"; value = "DENY" },
                [ordered]@{ key = "Referrer-Policy"; value = "strict-origin-when-cross-origin" },
                [ordered]@{ key = "Content-Security-Policy"; value = $csp }
            )
        }
    )
}
$json = $config | ConvertTo-Json -Depth 8
[IO.File]::WriteAllText((Join-Path $DeployDir "vercel.json"), $json, (New-Object Text.UTF8Encoding $false))

# --- 4. Deploy to Vercel ----------------------------------------------------
$npmPrefix = $null
if (Get-Command npm -ErrorAction SilentlyContinue) { $npmPrefix = (& npm prefix -g) }
$Vercel = Find-Tool "vercel" @($(if ($npmPrefix) { Join-Path $npmPrefix "vercel.cmd" }))
if (-not $Vercel) { throw "Vercel CLI not found. Install it with: npm install -g vercel" }

$ErrorActionPreference = "Continue"
& $Vercel whoami *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Log in to Vercel (one time; a browser page opens)..." -ForegroundColor Cyan
    & $Vercel login
    if ($LASTEXITCODE -ne 0) { Write-Host "Vercel login failed." -ForegroundColor Red; exit 1 }
}

Write-Host "Deploying frontend to Vercel..." -ForegroundColor Cyan
Push-Location $DeployDir
try {
    $deployOut = & $Vercel deploy --prod --yes
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
if ($code -ne 0) { Write-Host "Vercel deploy failed (exit $code)." -ForegroundColor Red; exit $code }

$deployUrl = ($deployOut | Select-String -Pattern 'https://[A-Za-z0-9.-]+\.vercel\.app' | Select-Object -Last 1).Matches[0].Value
Write-Host ""
Write-Host "LIVE" -ForegroundColor Green
Write-Host "  Frontend (Vercel): $deployUrl  (the 'Aliased' line above is the short production URL)"
Write-Host "  Backend tunnel:    $TunnelUrl"
Write-Host "  Live logs:         the two cmd windows titled 'Aarogyam ... - live logs'"
Write-Host "  To stop:           close both windows."
