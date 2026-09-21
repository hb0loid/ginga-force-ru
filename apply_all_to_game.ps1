param(
    [string]$GameDir = 'C:\Program Files (x86)\Steam\steamapps\common\GingaForce',
    [switch]$BuildOnly
)

# Ставит и текст, и шрифты за один заход. Каждая часть делает свою резервную
# копию сама, поэтому откатить можно по отдельности.
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

if (-not $BuildOnly -and (Get-Process -Name 'GingaForce_x64_Release' -ErrorAction SilentlyContinue)) {
    throw 'Закройте Ginga Force перед установкой.'
}

$steps = @(
    @{ name = 'ТЕКСТ';   script = 'apply_text_to_game.ps1' },
    @{ name = 'ШРИФТЫ';  script = 'apply_fonts_to_game.ps1' },
    @{ name = 'ОЗВУЧКА'; script = 'apply_voices_to_game.ps1' },
    @{ name = 'ТЕКСТУРЫ'; script = 'apply_textures_to_game.ps1' }   # последними: собирают от живых архивов
)

$env:GINGA_COMBINED = '1'
$failed = @()
foreach ($s in $steps) {
    $path = Join-Path $Root $s.script
    # Каждый шаг в своём процессе: падение одного не должно мешать другому,
    # а установщики завершают себя через exit при -BuildOnly.
    $psArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $path,
                '-GameDir', $GameDir)
    if ($BuildOnly) { $psArgs += '-BuildOnly' }
    & powershell.exe @psArgs
    if ($LASTEXITCODE -ne 0) { $failed += $s.name }
}

Write-Host ''
Write-Host '=========================================' -ForegroundColor Cyan
if ($failed.Count -eq 0) {
    if ($BuildOnly) {
        Write-Host '  Собрано: текст, шрифты, озвучка и текстуры. В игру не ставилось.' -ForegroundColor Green
    }
    else {
        Write-Host '  Готово: текст, шрифты, озвучка и текстуры в игре.' -ForegroundColor Green
    }
}
else {
    Write-Host ("  Не установилось: " + ($failed -join ', ')) -ForegroundColor Red
    Write-Host '  Смотрите сообщение об ошибке выше.'
}
Write-Host '=========================================' -ForegroundColor Cyan
$env:GINGA_COMBINED = $null
if ($failed.Count) { exit 1 }
