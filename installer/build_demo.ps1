# Source-only build recipe. Run only on an approved clean Windows build machine.
# Requires a validated Python 3.12 environment with PySide6 and PyInstaller installed.
# No downloading or use of the owner runtime; no release secrets or models bundled.
param([Parameter(Mandatory=$true)][string]$Python)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$client = Join-Path $root 'client'
$work = Join-Path $root 'installer-build'
if (Test-Path -LiteralPath $work) { throw 'Build directory exists; choose a fresh source copy.' }
New-Item -ItemType Directory -Path $work | Out-Null
$payload = Join-Path $work 'dist\KitAIDemo'
& $Python -m PyInstaller --noconfirm --clean --onedir --windowed --name KitAIDemo --paths $client --icon "$client\kit.ico" --distpath "$work\dist" --workpath "$work\work" --specpath $work --add-data "$client\frames;frames" --add-data "$client\kit.png;." --add-data "$client\kit.ico;." --add-data "$client\chevron_dark.svg;." --add-data "$client\chevron_light.svg;." "$PSScriptRoot\demo_entry.py"
if ($LASTEXITCODE -ne 0) { throw 'Demo build failed.' }
& $Python "$PSScriptRoot\make_manifest.py" $payload "$work\manifest.json"
if ($LASTEXITCODE -ne 0) { throw 'Manifest failed.' }
& $Python -m PyInstaller --noconfirm --clean --onefile --windowed --name KitAI-Demo-Setup --icon "$client\kit.ico" --distpath "$work\setup" --workpath "$work\setup-work" --specpath $work --add-data "$payload;payload" --add-data "$work\manifest.json;." --add-data "$client\kit.ico;." "$PSScriptRoot\setup_ui.py"
if ($LASTEXITCODE -ne 0) { throw 'Installer build failed.' }
Write-Output 'Built private demo candidate. Native verification, licenses and signing still required.'
