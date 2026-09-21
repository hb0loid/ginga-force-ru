$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Game = 'C:\Program Files (x86)\Steam\steamapps\common\GingaForce'
$Payload = Join-Path $Root 'installer\payload'
$Xdelta = Join-Path $Root 'build\installer_tools\xdelta3-3.2.0-windows-x86_64\xdelta3.exe'

& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'apply_all_to_game.ps1') -BuildOnly
if ($LASTEXITCODE) { throw 'Localization build failed.' }

$items = @(
    @('data.sfa.bak-repacker-20260825-191349', 'build\text_installer\data.sfa', 'data.sfa'),
    @('common.sfa.bak-20260607-171740', 'build\font_installer\common.sfa', 'common.sfa'),
    @('J4Credits.sfa.bak-font-remap-20260920-025616', 'build\text_installer\J4Credits.sfa', 'J4Credits.sfa'),
    @('J4EndingMonologue.sfa.bak-20260605-180130', 'build\text_installer\J4EndingMonologue.sfa', 'J4EndingMonologue.sfa'),
    @('J4Opening.sfa.bak-before-fixed-intro-20260920-054400', 'build\text_installer\J4Opening.sfa', 'J4Opening.sfa'),
    @('stage_b.sfa.bak-textures-20260917-042415', 'build\textures_archives\stage_b.sfa', 'stage_b.sfa')
)

New-Item -ItemType Directory -Force $Payload | Out-Null
Copy-Item -LiteralPath $Xdelta -Destination (Join-Path $Payload 'xdelta3.exe') -Force
foreach ($item in $items) {
    $source = Join-Path $Game $item[0]
    $target = Join-Path $Root $item[1]
    $patch = Join-Path $Payload ($item[2] + '.xdelta')
    & $Xdelta -f -e -s $source $target $patch
    if ($LASTEXITCODE) { throw "xdelta failed: $($item[2])" }
}

$creditsHash = (Get-FileHash (Join-Path $Root 'build\text_installer\J4Credits.sfa') -Algorithm SHA256).Hash
$program = Join-Path $Root 'installer\Program.cs'
$text = [IO.File]::ReadAllText($program)
$text = [regex]::Replace($text,
    '(new\("J4Credits\.sfa",\s*"[0-9A-F]{64}",\s*")(?:[0-9A-F]{64}|REPLACE_CREDITS_HASH)("\))',
    ('${1}' + $creditsHash + '${2}'))
[IO.File]::WriteAllText($program, $text, [Text.UTF8Encoding]::new($false))

python (Join-Path $Root 'tools\audit_release.py')
if ($LASTEXITCODE) { throw 'Release audit failed.' }

$out = Join-Path $Root 'release\publish'
dotnet publish (Join-Path $Root 'installer\GingaForceRusInstaller.csproj') -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -o $out
if ($LASTEXITCODE) { throw 'EXE build failed.' }
$release = Join-Path $Root 'release\GingaForce-Russian-Setup-v0.1.0.exe'
Copy-Item -LiteralPath (Join-Path $out 'GingaForce-Russian-Setup.exe') -Destination $release -Force
Write-Host "Done: $release"
