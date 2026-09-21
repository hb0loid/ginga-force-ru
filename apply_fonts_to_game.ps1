param(
    [string]$GameDir = 'C:\Program Files (x86)\Steam\steamapps\common\GingaForce',
    [switch]$BuildOnly
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

# На машине может стоять несколько Python, и первый в PATH бывает пустым.
# Берём тот, который действительно умеет импортировать нужное.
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
$LiveArchive = Join-Path $GameDir 'common.sfa'
# Пересобираем от заводского архива, а не от установленного: от него
# отличаются ровно 26 записей, и все они шрифты, так что ничего чужого не
# потеряется, зато ни одна прошлая проба не переезжает в новую сборку.
$Factory = Join-Path $GameDir 'common.sfa.bak-20260607-171740'
$Ready = Join-Path $Root 'build\fonts_ready'
$OutputDir = Join-Path $Root 'build\font_installer'
$OutputArchive = Join-Path $OutputDir 'common.sfa'

if (-not (Test-Path -LiteralPath $LiveArchive)) { throw "Нет архива игры: $LiveArchive" }
if (-not (Test-Path -LiteralPath $Factory)) { throw "Нет заводского архива: $Factory" }
if (-not $BuildOnly -and (Get-Process -Name 'GingaForce_x64_Release' -ErrorAction SilentlyContinue)) {
    throw 'Закройте Ginga Force перед установкой шрифтов.'
}

$env:PYTHONIOENCODING = 'utf-8'
Write-Host ''
Write-Host '=========================================' -ForegroundColor Cyan
Write-Host '  ШРИФТЫ: fonts/projects -> common.sfa' -ForegroundColor Cyan
if (-not $env:GINGA_COMBINED) {
    Write-Host '  (текст ставится другим ярлыком)' -ForegroundColor DarkGray
}
Write-Host '=========================================' -ForegroundColor Cyan
Write-Host "Python: $Python"
Write-Host '1/3 Собираю шрифты из fonts/projects...'
& $Python (Join-Path $Root 'tools\build_fonts.py') --out $Ready
if ($LASTEXITCODE -ne 0) { throw "build_fonts.py failed: $LASTEXITCODE" }

$files = @(Get-ChildItem $Ready -File |
           Where-Object { @('.sff', '.dds') -contains $_.Extension })
if ($files.Count -eq 0) { throw "В $Ready нет собранных шрифтов." }

# что именно поменяется -- считаем до записи, пока в игре ещё старое
Write-Host 'Сравниваю с тем, что стоит в игре:'
& $Python (Join-Path $Root 'tools\whats_new.py') fonts $Ready $LiveArchive

Write-Host "2/3 Пересобираю common.sfa ($($files.Count) файлов шрифтов)..."
New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
# не $args: это автоматическая переменная, присваивание в неё ломает разбор
$repackArgs = @($Factory, $OutputArchive)
$fontEntries = @{}
foreach ($f in $files) {
    $entry = "fonts\$($f.Name)"
    $fontEntries[$entry.ToLowerInvariant()] = $true
    $repackArgs += @('--replace', "$entry=$($f.FullName)")
}
# common.sfa собирается от заводского, поэтому текстуры из него подкладываем
# здесь же, иначе установка шрифтов их затрёт (собирает их build_textures.py).
$texList = Join-Path $Root 'build\textures\common.replace'
if (Test-Path -LiteralPath $texList) {
    $tex = @(Get-Content $texList -Encoding UTF8 | Where-Object {
        $line = $_.Trim()
        if (-not $line) { return $false }
        $entry = ($line -split '=', 2)[0].ToLowerInvariant()
        return -not $fontEntries.ContainsKey($entry)
    })
    foreach ($e in $tex) { $repackArgs += @('--replace', $e) }
    if ($tex.Count) { Write-Host "    + текстур из common: $($tex.Count)" }
}
$repackArgs += '--verify-all'
& $Python (Join-Path $Root 'tools\sfa2_repack.py') @repackArgs
if ($LASTEXITCODE -ne 0) { throw "sfa2_repack.py failed: $LASTEXITCODE" }

if ($BuildOnly) {
    Write-Host "Собрано: $OutputArchive"
    exit 0
}

Write-Host '3/3 Резервная копия и установка...'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$Backup = Join-Path $GameDir "common.sfa.bak-fonts-$stamp"
Copy-Item -LiteralPath $LiveArchive -Destination $Backup
Copy-Item -LiteralPath $OutputArchive -Destination $LiveArchive -Force

if ((Get-Sha256 $OutputArchive) -ne (Get-Sha256 $LiveArchive)) {
    throw 'Хеш установленного архива не совпал.'
}

Write-Host ''
Write-Host 'Шрифты установлены.' -ForegroundColor Green
Write-Host "Резервная копия: $Backup"
