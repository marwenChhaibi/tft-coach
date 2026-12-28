# Remove tft-coach from this PC: the refresh task, the app containers and the images.
#   powershell -ExecutionPolicy Bypass -File scripts\uninstall.ps1
# Your downloaded data stays in the data folder; delete the tft-coach folder to remove it too.
# The MetaTFT and TFTAcademy apps and their recordings are never touched.
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
Unregister-ScheduledTask -TaskName "tft-coach refresh" -Confirm:$false -ErrorAction SilentlyContinue
Remove-Item (Join-Path $repo "data\game-look") -ErrorAction SilentlyContinue   # ends game-look.vbs
docker compose --profile share down
docker image rm tft-coach tft-lab tft-coach-api tft-coach-web 2>$null
Write-Host "tft-coach removed (the data folder is kept)."
