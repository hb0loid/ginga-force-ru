param(
    [string]$GameDir = 'C:\Program Files (x86)\Steam\steamapps\common\GingaForce',
    [switch]$BuildOnly
)

# Текстуры из textures/ru -> архивы игры. Каждый затронутый архив
# пересобирается от ЖИВОГО файла: так текст (data.sfa) и шрифты (common.sfa),
# уже стоящие в игре, остаются на месте, а меняются только записи картинок.
# Установщик шрифтов, который собирает common.sfa заново от заводского,
# сам подкладывает текстуры из build/textures/common -- см. там.
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

function Test-PythonHasDeps {
    param([string]$Exe)
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $Exe -c "import Crypto, PIL, numpy" 2>&1 | Out-Null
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
    throw ("Не нашёл Python с нужными библиотеками (pycryptodome, Pillow, numpy).`n" +
           "Проверены: " + ($tried -join ', '))
}

function Get-Sha256 {
    param([string]$Path)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $stream = [System.IO.File]::OpenRead($Path)
    try { return ([System.BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-', '') }
    finally { $stream.Dispose(); $sha.Dispose() }
}

$Python = Resolve-Python
$Built = Join-Path $Root 'build\textures'
$OutDir = Join-Path $Root 'build\textures_archives'

if (-not $BuildOnly -and (Get-Process -Name 'GingaForce_x64_Release' -ErrorAction SilentlyContinue)) {
    throw 'Закройте Ginga Force перед установкой текстур.'
}

$env:PYTHONIOENCODING = 'utf-8'
Write-Host ''
Write-Host '=========================================' -ForegroundColor Cyan
Write-Host '  ТЕКСТУРЫ: textures/ru -> *.sfa' -ForegroundColor Cyan
Write-Host '=========================================' -ForegroundColor Cyan
Write-Host "Python: $Python"

Write-Host '1/3 Собираю текстуры в формат игры...'
& $Python (Join-Path $Root 'tools\build_textures.py')
if ($LASTEXITCODE -ne 0) { throw "build_textures.py failed: $LASTEXITCODE" }

$lists = @(Get-ChildItem $Built -Filter *.replace -ErrorAction SilentlyContinue |
           Where-Object { (Get-Content $_.FullName -Encoding UTF8 | Where-Object { $_.Trim() }).Count -gt 0 })
if ($lists.Count -eq 0) {
    Write-Host 'Правок текстур нет, архивы не трогаю.' -ForegroundColor Green
    exit 0
}

New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$changed = @()
foreach ($l in $lists) {
    $arch = $l.BaseName
    $live = Join-Path $GameDir "$arch.sfa"
    $out = Join-Path $OutDir "$arch.sfa"
    if (-not (Test-Path -LiteralPath $live)) { throw "В игре нет архива $arch.sfa" }
    $entries = @(Get-Content $l.FullName -Encoding UTF8 | Where-Object { $_.Trim() })
    Write-Host "2/3 Пересобираю $arch.sfa ($($entries.Count) текстур)..."
    $repackArgs = @($live, $out)
    foreach ($e in $entries) { $repackArgs += @('--replace', $e) }
    $repackArgs += '--verify-all'
    & $Python (Join-Path $Root 'tools\sfa2_repack.py') @repackArgs
    if ($LASTEXITCODE -ne 0) { throw "sfa2_repack.py failed on $arch : $LASTEXITCODE" }
    if ((Get-Sha256 $out) -eq (Get-Sha256 $live)) {
        Write-Host "    $arch.sfa — без изменений"
        continue
    }
    $changed += @{ arch = $arch; live = $live; out = $out }
}

if ($BuildOnly) {
    Write-Host "Собрано в $OutDir (изменится архивов: $($changed.Count)). В игру не ставилось."
    exit 0
}

Write-Host '3/3 Резервные копии и установка...'
foreach ($c in $changed) {
    $backup = Join-Path $GameDir "$($c.arch).sfa.bak-textures-$stamp"
    Copy-Item -LiteralPath $c.live -Destination $backup
    Copy-Item -LiteralPath $c.out -Destination $c.live -Force
    if ((Get-Sha256 $c.out) -ne (Get-Sha256 $c.live)) { throw "Хеш $($c.arch).sfa не совпал." }
    Write-Host "    $($c.arch).sfa установлен, копия: $(Split-Path $backup -Leaf)"
}
Write-Host ''
if ($changed.Count) { Write-Host 'Текстуры установлены.' -ForegroundColor Green }
else { Write-Host 'Текстуры в игре уже такие, менять нечего.' -ForegroundColor Green }
