# tft-coach setup for a new Windows PC. Run once from the tft-coach folder, in PowerShell:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# Safe to run again (after an update, for example): it rebuilds the images and replaces the task.
# What it does, in order:
#   1. checks Docker Desktop is running and the MetaTFT app has recorded at least one game;
#   2. builds the four Docker images (tft-coach, tft-lab, tft-coach-api, tft-coach-web);
#   3. starts the app (http://127.0.0.1:8780) with docker compose;
#   4. adds the hidden "tft-coach refresh" task (every 5 minutes and at log-on) and runs it once.
# Remove everything: powershell -ExecutionPolicy Bypass -File scripts\uninstall.ps1
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

function Say($text) { Write-Host "  $text" }
function Stop-Setup($text) { Write-Host ""; Write-Host "SETUP STOPPED: $text" -ForegroundColor Red; exit 1 }

Write-Host "tft-coach setup in $repo"

# 1. Checks ---------------------------------------------------------------------------------------
docker info --format "{{.ServerVersion}}" *> $null
if ($LASTEXITCODE -ne 0) { Stop-Setup "Docker is not running. Install Docker Desktop (https://www.docker.com/products/docker-desktop/), start it, wait until it says 'Engine running', then run this again." }
Say "Docker is running."

$meta = Join-Path $env:LOCALAPPDATA "Overwolf\CefBrowserCache\Default\IndexedDB\overwolf-extension_aheglebeeekjdnkljmpngplhpedgejncjhojnndh_0.indexeddb.blob"
if (-not (Test-Path $meta)) { Stop-Setup "No MetaTFT recordings found. Install the MetaTFT app (https://www.metatft.com/app, it runs in Overwolf), keep it open while you play one ranked TFT game, then run this again." }
Say "MetaTFT recordings found."

# TFTAcademy is a second, optional recorder. Docker needs the folder to exist, so make an empty one.
$academy = Join-Path $env:APPDATA "TFTAcademy"
if (-not (Test-Path $academy)) { New-Item -ItemType Directory -Path $academy | Out-Null; Say "No TFTAcademy app: made an empty folder for it (that is fine)." }

if (-not (Test-Path (Join-Path $repo "data"))) { New-Item -ItemType Directory -Path (Join-Path $repo "data") | Out-Null }
if (Test-Path (Join-Path $repo ".env")) { Say ".env found: your rank and the Riot reports will be used." }
else { Say "No .env: the app works without it; your rank stays empty (see GETTING-STARTED.md, step 5)." }

# 2. Images ---------------------------------------------------------------------------------------
Say "Building the images (the first time takes 3 to 5 minutes)..."
docker build -q -t tft-coach . | Out-Null
if ($LASTEXITCODE -ne 0) { Stop-Setup "building the tft-coach image failed (see the error above)." }
docker build -q -f lab/Dockerfile -t tft-lab . | Out-Null
if ($LASTEXITCODE -ne 0) { Stop-Setup "building the tft-lab image failed (see the error above)." }
docker compose build -q
if ($LASTEXITCODE -ne 0) { Stop-Setup "building the app images failed (see the error above)." }

# 3. App ------------------------------------------------------------------------------------------
docker compose up -d api web
if ($LASTEXITCODE -ne 0) { Stop-Setup "starting the app failed (see the error above)." }
Say "App started: http://127.0.0.1:8780"

# 4. Hidden refresh task --------------------------------------------------------------------------
$vbs = Join-Path $repo "scripts\refresh.vbs"
$wscript = Join-Path $env:WINDIR "System32\wscript.exe"
if (-not (Test-Path $wscript)) { Stop-Setup "wscript.exe is missing (VBScript is turned off on this PC). Turn on the optional feature 'VBScript' in Windows Settings > System > Optional features, then run this again." }
$action = New-ScheduledTaskAction -Execute $wscript -Argument "//B //Nologo `"$vbs`""
$triggers = @(
    (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)),
    (New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME")
)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "tft-coach refresh" -Action $action -Trigger $triggers -Settings $settings `
    -Principal $principal -Force | Out-Null
Start-ScheduledTask -TaskName "tft-coach refresh"
Say "Refresh task added: it runs hidden every 5 minutes, never while a game is open."

Write-Host ""
Write-Host "DONE. Open http://127.0.0.1:8780" -ForegroundColor Green
Write-Host "  Your games appear within a few minutes. The first download of top players' games"
Write-Host "  (Meta and Challengers pages) runs in the background and can take a few hours."
