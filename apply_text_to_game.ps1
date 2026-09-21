param(
    [string]$GameDir = 'C:\Program Files (x86)\Steam\steamapps\common\GingaForce',
    [switch]$BuildOnly
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

# На машине два Python: 3.12 стоит первым в PATH и пуст, а библиотеки проекта
# (pycryptodome, Pillow, numpy) живут в 3.11. Брать просто `python` нельзя --
# распаковщик архива падал на `No module named 'Crypto'`. Ищем тот, который
# действительно умеет то, что нужно.
function Test-PythonHasDeps {
    param([string]$Exe)
    # Останов по ошибке снимаем на время пробы: в Windows PowerShell вывод
    # native-программы в stderr сам по себе поднимает NativeCommandError,
    # и проверка падала бы вместо того, чтобы вернуть "не подходит".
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

$Python = Resolve-Python
Write-Host ''
Write-Host '=========================================' -ForegroundColor Cyan
Write-Host '  ТЕКСТ: review/all.tsv -> data.sfa' -ForegroundColor Cyan
if (-not $env:GINGA_COMBINED) {
    Write-Host '  (шрифты ставятся другим ярлыком)' -ForegroundColor DarkGray
}
Write-Host '=========================================' -ForegroundColor Cyan
Write-Host "Python: $Python"
$LiveArchive = Join-Path $GameDir 'data.sfa'
$LiveCreditsArchive = Join-Path $GameDir 'J4Credits.sfa'
$LiveMonologueArchive = Join-Path $GameDir 'J4EndingMonologue.sfa'
$LiveOpeningArchive = Join-Path $GameDir 'J4Opening.sfa'
$OutputDir = Join-Path $Root 'build\text_installer'
$OutputArchive = Join-Path $OutputDir 'data.sfa'
$OutputCreditsArchive = Join-Path $OutputDir 'J4Credits.sfa'
$OutputMonologueArchive = Join-Path $OutputDir 'J4EndingMonologue.sfa'
$OutputOpeningArchive = Join-Path $OutputDir 'J4Opening.sfa'
$FinalDir = Join-Path $Root 'build\ru_final'
$CreditsDir = Join-Path $Root 'build\cinema_scripts\J4Credits'
$OpeningDir = Join-Path $Root 'build\cinema_scripts\J4Opening'
$MonologueDir = Join-Path $Root 'build\cinema_scripts\J4EndingMonologue\Scripts\J4\Cinema'

function Get-Sha256 {
    param([string]$Path)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $stream = [System.IO.File]::OpenRead($Path)
    try {
        return ([System.BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-', '')
    }
    finally {
        $stream.Dispose()
        $sha.Dispose()
    }
}

if (-not (Test-Path -LiteralPath $LiveArchive)) {
    throw "Game archive not found: $LiveArchive"
}
if (-not (Test-Path -LiteralPath $LiveCreditsArchive)) {
    throw "Game archive not found: $LiveCreditsArchive"
}
if (-not (Test-Path -LiteralPath $LiveMonologueArchive)) {
    throw "Game archive not found: $LiveMonologueArchive"
}
if (-not (Test-Path -LiteralPath $LiveOpeningArchive)) {
    throw "Game archive not found: $LiveOpeningArchive"
}
if (-not $BuildOnly -and (Get-Process -Name 'GingaForce_x64_Release' -ErrorAction SilentlyContinue)) {
    throw 'Close Ginga Force before installing text.'
}

$env:PYTHONIOENCODING = 'utf-8'
Write-Host '1/4 Applying the review table...'
& $Python (Join-Path $Root 'tools\apply_review.py')
if ($LASTEXITCODE -ne 0) { throw "apply_review.py failed: $LASTEXITCODE" }

Write-Host '2/4 Checking unsupported characters...'
$AllowedExtra = [System.Collections.Generic.HashSet[int]]::new()
foreach ($code in @(0x401, 0x451, 0xAB, 0xBB, 0x2014, 0x2026, 0x201C, 0x201D, 0x2019, 0x2013, 0xFF0D, 0x3013, 0x25CB, 0xD7)) {
    [void]$AllowedExtra.Add($code)
}
$Bad = [System.Collections.Generic.SortedSet[string]]::new()
foreach ($name in @('words_en-US.txt', 'en-US.lua', 'scenario_en-US.lua')) {
    $path = Join-Path $FinalDir $name
    foreach ($ch in [System.IO.File]::ReadAllText($path).ToCharArray()) {
        $code = [int]$ch
        if ($code -lt 0x80 -or ($code -ge 0x410 -and $code -le 0x44F) -or $AllowedExtra.Contains($code)) { continue }
        [void]$Bad.Add(('U+{0:X4} {1}' -f $code, $ch))
    }
}
if ($Bad.Count) {
    throw "Unsupported characters found:`n$($Bad -join "`n")"
}

# что именно поменяется -- считаем до записи, пока в игре ещё старое
Write-Host 'Сравниваю с тем, что стоит в игре:'
& $Python (Join-Path $Root 'tools\whats_new.py') text $FinalDir $LiveArchive

Write-Host '3/4 Repacking and verifying data.sfa...'
New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
& $Python (Join-Path $Root 'tools\sfa2_repack.py') $LiveArchive $OutputArchive `
    --replace "txt\en-US.lua=$(Join-Path $FinalDir 'en-US.lua')" `
    --replace "txt\scenario_en-US.lua=$(Join-Path $FinalDir 'scenario_en-US.lua')" `
    --replace "txt\words_en-US.txt=$(Join-Path $FinalDir 'words_en-US.txt')" `
    --verify-all
if ($LASTEXITCODE -ne 0) { throw "sfa2_repack.py failed: $LASTEXITCODE" }

& $Python (Join-Path $Root 'tools\build_cinema_scripts.py')
if ($LASTEXITCODE -ne 0) { throw "build_cinema_scripts.py failed: $LASTEXITCODE" }

# Титры используют вручную подготовленный J4EndingCreditsBody.
$CreditsFiles = @(Get-ChildItem $CreditsDir -Recurse -File -ErrorAction SilentlyContinue)
if ($CreditsFiles.Count) {
    Write-Host "    J4Credits.sfa: $($CreditsFiles.Count) replacement(s)..."
    $CreditsArgs = @($LiveCreditsArchive, $OutputCreditsArchive)
    foreach ($file in $CreditsFiles) {
        $entry = $file.FullName.Substring($CreditsDir.Length + 1).Replace('/', '\')
        $CreditsArgs += @('--replace', "$entry=$($file.FullName)")
    }
    $CreditsArgs += '--verify-all'
    & $Python (Join-Path $Root 'tools\sfa2_repack.py') @CreditsArgs
    if ($LASTEXITCODE -ne 0) { throw "sfa2_repack.py failed on J4Credits.sfa: $LASTEXITCODE" }
}

$OpeningFiles = @(Get-ChildItem $OpeningDir -Recurse -File -ErrorAction SilentlyContinue)
if ($OpeningFiles.Count) {
    Write-Host "    J4Opening.sfa: $($OpeningFiles.Count) replacement(s)..."
    $OpeningArgs = @($LiveOpeningArchive, $OutputOpeningArchive)
    foreach ($file in $OpeningFiles) {
        $entry = $file.FullName.Substring($OpeningDir.Length + 1).Replace('/', '\')
        $OpeningArgs += @('--replace', "$entry=$($file.FullName)")
    }
    $OpeningArgs += '--verify-all'
    & $Python (Join-Path $Root 'tools\sfa2_repack.py') @OpeningArgs
    if ($LASTEXITCODE -ne 0) { throw "sfa2_repack.py failed on J4Opening.sfa: $LASTEXITCODE" }
}

$MonologueFiles = @(Get-ChildItem $MonologueDir `
    -Filter 'J4EndingMonologue_*_en-US.lua' -File -ErrorAction SilentlyContinue)
if ($MonologueFiles.Count) {
    Write-Host "    J4EndingMonologue.sfa: $($MonologueFiles.Count) replacement(s)..."
    $MonologueArgs = @($LiveMonologueArchive, $OutputMonologueArchive)
    foreach ($file in $MonologueFiles) {
        $entry = "Scripts\J4\Cinema\$($file.Name)"
        $MonologueArgs += @('--replace', "$entry=$($file.FullName)")
    }
    $MonologueArgs += '--verify-all'
    & $Python (Join-Path $Root 'tools\sfa2_repack.py') @MonologueArgs
    if ($LASTEXITCODE -ne 0) { throw "sfa2_repack.py failed on J4EndingMonologue.sfa: $LASTEXITCODE" }
}

if ($BuildOnly) {
    Write-Host "Build complete: $OutputArchive"
    if ($CreditsFiles.Count) { Write-Host "Build complete: $OutputCreditsArchive" }
    if ($MonologueFiles.Count) { Write-Host "Build complete: $OutputMonologueArchive" }
    if ($OpeningFiles.Count) { Write-Host "Build complete: $OutputOpeningArchive" }
    exit 0
}

Write-Host '4/4 Backing up and installing...'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$Backup = Join-Path $GameDir "data.sfa.bak-text-$stamp"
Copy-Item -LiteralPath $LiveArchive -Destination $Backup
Copy-Item -LiteralPath $OutputArchive -Destination $LiveArchive -Force

if ($CreditsFiles.Count) {
    $CreditsBackup = Join-Path $GameDir "J4Credits.sfa.bak-text-$stamp"
    Copy-Item -LiteralPath $LiveCreditsArchive -Destination $CreditsBackup
    Copy-Item -LiteralPath $OutputCreditsArchive -Destination $LiveCreditsArchive -Force
}

if ($MonologueFiles.Count) {
    $MonologueBackup = Join-Path $GameDir "J4EndingMonologue.sfa.bak-text-$stamp"
    Copy-Item -LiteralPath $LiveMonologueArchive -Destination $MonologueBackup
    Copy-Item -LiteralPath $OutputMonologueArchive -Destination $LiveMonologueArchive -Force
}
if ($OpeningFiles.Count) {
    $OpeningBackup = Join-Path $GameDir "J4Opening.sfa.bak-text-$stamp"
    Copy-Item -LiteralPath $LiveOpeningArchive -Destination $OpeningBackup
    Copy-Item -LiteralPath $OutputOpeningArchive -Destination $LiveOpeningArchive -Force
}

$builtHash = Get-Sha256 $OutputArchive
$liveHash = Get-Sha256 $LiveArchive
if ($builtHash -ne $liveHash) { throw 'Installed archive hash mismatch.' }
if ($CreditsFiles.Count -and
    (Get-Sha256 $OutputCreditsArchive) -ne (Get-Sha256 $LiveCreditsArchive)) {
    throw 'Installed J4Credits.sfa hash mismatch.'
}
if ($MonologueFiles.Count -and
    (Get-Sha256 $OutputMonologueArchive) -ne (Get-Sha256 $LiveMonologueArchive)) {
    throw 'Installed J4EndingMonologue.sfa hash mismatch.'
}
if ($OpeningFiles.Count -and
    (Get-Sha256 $OutputOpeningArchive) -ne (Get-Sha256 $LiveOpeningArchive)) {
    throw 'Installed J4Opening.sfa hash mismatch.'
}

Write-Host ''
Write-Host 'Text installed successfully.' -ForegroundColor Green
Write-Host "Backup: $Backup"
if ($CreditsFiles.Count) { Write-Host "Credits backup: $CreditsBackup" }
if ($MonologueFiles.Count) { Write-Host "Monologue backup: $MonologueBackup" }
if ($OpeningFiles.Count) { Write-Host "Opening backup: $OpeningBackup" }
Write-Host "SHA256: $liveHash"
