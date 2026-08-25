# Capture ONLY the game window, never the whole desktop.
#
# The plain full-screen grab is unsafe here: if the game loses focus the shot
# picks up whatever else is on screen. This brings the game forward and clips
# strictly to its own window rectangle.
param(
    [string]$ProcessName = 'GingaForce_x64_Release',
    [Parameter(Mandatory = $true)][string]$Out,
    [int]$SettleMs = 1200
)

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

if (-not ("Win32Api" -as [type])) {
Add-Type @"
using System;
using System.Runtime.InteropServices;
public struct RECT { public int Left, Top, Right, Bottom; }
public class Win32Api {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT r);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
}
"@
}

$p = Get-Process -Name $ProcessName -ErrorAction SilentlyContinue |
     Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $p) { Write-Output "ERROR: no window for process $ProcessName"; exit 1 }

$h = $p.MainWindowHandle
[Win32Api]::ShowWindow($h, 9) | Out-Null      # SW_RESTORE
[Win32Api]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Milliseconds $SettleMs

if ([Win32Api]::GetForegroundWindow() -ne $h) {
    Write-Output "ERROR: game window did not come to the foreground; refusing to capture"
    exit 2
}

$r = New-Object RECT
[Win32Api]::GetWindowRect($h, [ref]$r) | Out-Null
$w = $r.Right - $r.Left
$ht = $r.Bottom - $r.Top
if ($w -le 0 -or $ht -le 0) { Write-Output "ERROR: bad window rect"; exit 3 }

$bmp = New-Object System.Drawing.Bitmap $w, $ht
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.Left, $r.Top, 0, 0, $bmp.Size)
$g.Dispose()

$dir = Split-Path -Parent $Out
if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force $dir | Out-Null }
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
Write-Output "saved $Out (${w}x${ht}) from window $h"
