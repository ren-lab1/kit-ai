"""Per-user shortcuts for a private demo, never overwrite a foreign shortcut."""
import base64
import os
from pathlib import Path
import subprocess

_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
$target = $env:KIT_DEMO_TARGET
$action = $env:KIT_DEMO_ACTION
$shell = New-Object -ComObject WScript.Shell
$folders = @([Environment]::GetFolderPath('Programs'))
if ($env:KIT_DEMO_DESKTOP -eq '1' -or $action -eq 'remove') {
    $folders += [Environment]::GetFolderPath('DesktopDirectory')
}
$failed = $false
$foreign = $false
foreach ($folder in $folders) {
    if (-not $folder -or -not (Test-Path -LiteralPath $folder -PathType Container)) { $failed = $true; continue }
    $path = Join-Path $folder 'Kit AI Demo.lnk'
    if (Test-Path -LiteralPath $path) {
        $link = $shell.CreateShortcut($path)
        if (-not [String]::Equals($link.TargetPath, $target, [StringComparison]::OrdinalIgnoreCase)) {
            # A different target is intentionally preserved, not a failed removal.
            $foreign = $true
            continue
        }
        if ($action -eq 'remove') { Remove-Item -LiteralPath $path }
    } elseif ($action -eq 'create') {
        $link = $shell.CreateShortcut($path)
        $link.TargetPath = $target
        $link.WorkingDirectory = Split-Path -Parent $target
        $link.IconLocation = $target + ',0'
        $link.Save()
    }
}
if ($failed) { exit 2 }
if ($foreign) { exit 3 }
exit 0
'''


def manage(target, *, remove=False, desktop=False):
    """Return True if a foreign shortcut was preserved; raise on actual failure.

    Exit 3 is an intentional warning from the embedded script, never a
    pending removal. Actual failures (including mixed failure/conflict) take priority.
    """
    if os.name != 'nt':
        raise OSError('Ярлыки доступны только на Windows.')
    exe = Path(os.environ['SystemRoot'])/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    env = dict(os.environ, KIT_DEMO_TARGET=str(target), KIT_DEMO_ACTION='remove' if remove else 'create',
               KIT_DEMO_DESKTOP='1' if desktop else '0')
    encoded = base64.b64encode(_SCRIPT.encode('utf-16le')).decode('ascii')
    result = subprocess.run([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
                            env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15,
                            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode == 3:
        return True
    if result.returncode:
        raise OSError('Не все ярлыки обновлены. Существующие чужие ярлыки не перезаписаны.')
    return False
