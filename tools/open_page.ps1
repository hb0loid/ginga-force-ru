param(
    [Parameter(Mandatory = $true)][string]$Page,
    [int]$Port = 8765
)

# Открывает страницу проекта на нашем сервере. Один сервер на все страницы,
# поэтому сначала ищем уже запущенный. «Порт занят» ещё не значит «это мы»:
# на 8765 может сидеть посторонняя программа, и тогда берём следующий порт.
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent

function Test-Ours {
    param([int]$P)
    try {
        $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "http://127.0.0.1:$P/api/tables"
        return ($r.Content -like '*"voices"*')
    }
    catch { return $false }
}

function Test-Free {
    param([int]$P)
    # Свободен только порт, на котором никто не слушает ни на одном адресе:
    # чужая программа на 0.0.0.0 или ::1 не мешает нам занять 127.0.0.1, но
    # браузер по имени localhost попадёт к ней, а не к нам.
    $l = @(Get-NetTCPConnection -LocalPort $P -State Listen -ErrorAction SilentlyContinue)
    return ($l.Count -eq 0)
}

$chosen = 0
for ($p = $Port; $p -lt $Port + 20; $p++) {
    if (Test-Ours $p) {
        Start-Process "http://127.0.0.1:$p/$Page"
        exit 0
    }
    if (Test-Free $p) { $chosen = $p; break }
    Write-Host "порт $p занят другой программой, пробую следующий"
}
if (-not $chosen) { throw 'не нашёл свободного порта' }

# Через cmd, чтобы stderr не превратился в NativeCommandError (PowerShell 5.1).
$py = 'python'
& cmd.exe /c 'py -3.11 -c "import Crypto, PIL" >nul 2>&1'
if ($LASTEXITCODE -eq 0) { $py = 'py' }
$pyArgs = @()
if ($py -eq 'py') { $pyArgs += '-3.11' }
$pyArgs += @((Join-Path $Root 'tools\review_server.py'), '--port', "$chosen")

Start-Process "http://127.0.0.1:$chosen/$Page"
Set-Location $Root
& $py @pyArgs
