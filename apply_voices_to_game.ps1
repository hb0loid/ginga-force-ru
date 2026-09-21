param(
    [string]$GameDir = 'C:\Program Files (x86)\Steam\steamapps\common\GingaForce',
    [switch]$BuildOnly
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

# На машине может стоять несколько Python, и первый в PATH бывает пустым.
function Test-PythonHasDeps {
    param([string]$Exe)
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $Exe -c "import Crypto, PIL" 2>&1 | Out-Null
        return ($LASTEXITCODE -eq 0)
    }
    catch { return $false }
    finally { $ErrorActionPreference = $old }
}

function Resolve-Python {
    $cands = [System.Collections.Generic.List[string]]::new()
    foreach ($c in @($env:GINGA_PYTHON,
                     (Get-Command python -ErrorAction SilentlyContinue).Source)) {
        if ($c) { $cands.Add($c) }
    }
    Get-ChildItem "$env:LOCALAPPDATA\Programs\Python" -Directory -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending |
        ForEach-Object { $cands.Add((Join-Path $_.FullName 'python.exe')) }

    $tried = [System.Collections.Generic.List[string]]::new()
    foreach ($c in $cands) {
        if (-not (Test-Path -LiteralPath $c) -or $tried.Contains($c)) { continue }
        $tried.Add($c)
        if (Test-PythonHasDeps $c) { return $c }
    }
    throw ("Не нашёл Python с нужными библиотеками (pycryptodome, Pillow).`n" +
           "Проверены: " + ($tried -join ', ') + "`n" +
           "Поставьте их: python -m pip install pycryptodome pillow numpy`n" +
           "или укажите интерпретатор: `$env:GINGA_PYTHON = 'путь\python.exe'")
}

function Get-Sha256 {
    param([string]$Path)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $stream = [System.IO.File]::OpenRead($Path)
    try { return ([System.BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-', '') }
    finally { $stream.Dispose(); $sha.Dispose() }
}

$Python = Resolve-Python
$WavDir = Join-Path $GameDir 'wav\Win'
$Ready = Join-Path $Root 'build\voices_ready'
$Voices = Join-Path $Root 'voices_ru'

if (-not (Test-Path -LiteralPath $WavDir)) { throw "Нет папки со звуком: $WavDir" }
if (-not (Test-Path -LiteralPath $Voices)) { throw "Нет папки с озвучкой: $Voices" }
if (-not $BuildOnly -and (Get-Process -Name 'GingaForce_x64_Release' -ErrorAction SilentlyContinue)) {
    throw 'Закройте Ginga Force перед установкой озвучки.'
}

$env:PYTHONIOENCODING = 'utf-8'
Write-Host ''
Write-Host '=========================================' -ForegroundColor Cyan
Write-Host '  ОЗВУЧКА: voices_ru -> WaveBank_*.xwb' -ForegroundColor Cyan
Write-Host '=========================================' -ForegroundColor Cyan
Write-Host "Python: $Python"

$count = @(Get-ChildItem $Voices -Filter *.wav -ErrorAction SilentlyContinue).Count
if ($count -eq 0) {
    # Записей нет -- в игре должен стоять заводской звук. Если какой-то банк
    # ещё хранит старую русскую озвучку, возвращаем нетронутую копию.
    Write-Host 'В voices_ru нет записей: возвращаю заводскую озвучку.'
    $factory = @(Get-ChildItem (Join-Path $Root 'build\factory_banks') -Filter *.xwb -ErrorAction SilentlyContinue)
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $restored = 0
    foreach ($b in $factory) {
        $live = Join-Path $WavDir $b.Name
        if (-not (Test-Path -LiteralPath $live)) { continue }
        if ((Get-Sha256 $b.FullName) -eq (Get-Sha256 $live)) {
            Write-Host "    $($b.Name) — уже заводской"
            continue
        }
        if ($BuildOnly) { Write-Host "    $($b.Name) — вернётся к заводскому при установке" -ForegroundColor Yellow; $restored++; continue }
        Copy-Item -LiteralPath $live -Destination (Join-Path $WavDir "$($b.BaseName).xwb.bak-voices-$stamp")
        Copy-Item -LiteralPath $b.FullName -Destination $live -Force
        Write-Host "    $($b.Name) — заводской банк возвращён" -ForegroundColor Yellow
        $restored++
    }
    if ($restored -and $BuildOnly) { Write-Host 'В игру не ставилось.' }
    elseif ($restored) { Write-Host 'Заводская озвучка возвращена.' -ForegroundColor Green }
    else { Write-Host 'Озвучка в игре заводская, менять нечего.' -ForegroundColor Green }
    exit 0
}
Write-Host "1/3 Собираю банки из $count записей..."
& $Python (Join-Path $Root 'tools\build_voice_banks.py') --dir $Voices --out $Ready
if ($LASTEXITCODE -ne 0) { throw "build_voice_banks.py failed: $LASTEXITCODE" }

$banks = @(Get-ChildItem $Ready -Filter *.xwb -ErrorAction SilentlyContinue)
if ($banks.Count -eq 0) { throw "В $Ready нет собранных банков." }

Write-Host '2/3 Сравниваю с тем, что стоит в игре:'
foreach ($b in $banks) {
    $live = Join-Path $WavDir $b.Name
    if (-not (Test-Path -LiteralPath $live)) {
        Write-Host "    $($b.Name) — в игре такого банка нет"
        continue
    }
    if ((Get-Sha256 $b.FullName) -eq (Get-Sha256 $live)) {
        Write-Host "    $($b.Name) — без изменений"
    }
    else {
        Write-Host "    $($b.Name) — изменится" -ForegroundColor Yellow
    }
}

if ($BuildOnly) {
    Write-Host "Собрано: $Ready"
    exit 0
}

Write-Host '3/3 Резервные копии и установка...'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
foreach ($b in $banks) {
    $live = Join-Path $WavDir $b.Name
    if (-not (Test-Path -LiteralPath $live)) { continue }
    if ((Get-Sha256 $b.FullName) -eq (Get-Sha256 $live)) { continue }
    $backup = Join-Path $WavDir ("$($b.BaseName).xwb.bak-voices-$stamp")
    Copy-Item -LiteralPath $live -Destination $backup
    Copy-Item -LiteralPath $b.FullName -Destination $live -Force
    if ((Get-Sha256 $b.FullName) -ne (Get-Sha256 $live)) {
        throw "Хеш установленного банка $($b.Name) не совпал."
    }
    Write-Host "    $($b.Name) установлен, копия: $(Split-Path $backup -Leaf)"
}

Write-Host ''
Write-Host 'Озвучка установлена.' -ForegroundColor Green
