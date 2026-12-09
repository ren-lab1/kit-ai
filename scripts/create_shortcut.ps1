# Creates an explicit per-user desktop shortcut; does not change autorun or owner files.
param([switch]$Demo)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$envDir = if ($Demo) { '.demo-venv' } else { '.venv' }
$target = Join-Path $root "$envDir\Scripts\pythonw.exe"
if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { throw 'Prepare the selected environment first.' }
$name = if ($Demo) { 'Kit AI Demo.lnk' } else { 'Kit AI Participant.lnk' }
$path = Join-Path ([Environment]::GetFolderPath('Desktop')) $name
if (Test-Path -LiteralPath $path) { throw 'Shortcut already exists; remove it explicitly before replacing.' }
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($path)
$link.TargetPath = $target
$link.Arguments = '"' + (Join-Path $root 'launch.pyw') + '"' + $(if ($Demo) { ' --demo' } else { '' })
$link.WorkingDirectory = $root
$link.IconLocation = (Join-Path $root 'client\kit.ico') + ',0'
$link.Save()
Write-Output 'SHORTCUT OK'
