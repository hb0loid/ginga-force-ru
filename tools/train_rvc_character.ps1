param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('MA', 'AL')]
    [string]$Character,
    [string]$ApplioRoot = 'F:\Applio',
    [int]$Epochs = 200,
    [int]$BatchSize = 8
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Dataset = Join-Path $ProjectRoot "build\rvc\datasets\$Character"
$ModelName = switch ($Character) {
    'MA' { 'Ginga_Margaret_v1' }
    'AL' { 'Ginga_Alex_v1' }
}
$Python = Join-Path $ApplioRoot 'env\python.exe'
$Core = Join-Path $ApplioRoot 'core.py'

if (-not (Test-Path -LiteralPath $Python)) { throw "Applio Python not found: $Python" }
if (-not (Test-Path -LiteralPath $Dataset)) { throw "Dataset not found: $Dataset" }

Push-Location $ApplioRoot
try {
    & $Python $Core preprocess `
        --model_name $ModelName `
        --dataset_path $Dataset `
        --sample_rate 48000 `
        --cpu_cores 8 `
        --cut_preprocess Automatic `
        --normalization_mode none

    $Slices = Join-Path $ApplioRoot "logs\$ModelName\sliced_audios"
    if (-not (Test-Path -LiteralPath $Slices)) { throw 'RVC preprocessing produced no sliced audio.' }

    & $Python $Core extract `
        --model_name $ModelName `
        --f0_method rmvpe `
        --cpu_cores 8 `
        --gpu 0 `
        --sample_rate 48000 `
        --embedder_model contentvec `
        --include_mutes 2

    $Features = Join-Path $ApplioRoot "logs\$ModelName\extracted"
    if (-not (Test-Path -LiteralPath $Features)) {
        $Features = Join-Path $ApplioRoot "logs\$ModelName\v2_extracted"
    }
    if (-not (Test-Path -LiteralPath $Features)) { throw 'RVC extraction produced no feature directory.' }

    & $Python $Core train `
        --model_name $ModelName `
        --vocoder HiFi-GAN `
        --save_every_epoch 50 `
        --save_only_latest True `
        --save_every_weights True `
        --total_epoch $Epochs `
        --sample_rate 48000 `
        --batch_size $BatchSize `
        --gpu 0 `
        --pretrained True `
        --cache_data_in_gpu False `
        --index_algorithm Auto
}
finally {
    Pop-Location
}
