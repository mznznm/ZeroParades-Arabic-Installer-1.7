# ZERO PARADES Arabic patch - uninstaller, in-place design v2 (UTF-8 with BOM). No Python needed.
param([string]$GamePath = '')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Common.ps1')
$pkg = Split-Path -Parent $PSScriptRoot
$payload = Join-Path $pkg 'payload'
$manifest = Get-Content -LiteralPath (Join-Path $pkg 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$cat = $manifest.catalog
$bk = $null

try {
    $game = Select-Game $GamePath $pkg
    if (-not $game) {
        [void](Show-Box (T 'cancelled') 'OK' 'Information')
        exit 0
    }
    $aa = Join-Path $game 'ZeroParades_Data\StreamingAssets\aa'
    $bd = Join-Path $aa 'StandaloneWindows64'
    $bk = Join-Path $game 'ArabicPatch_Backup'
    $bkOrig = Join-Path $bk 'friend_orig'
    $catInst = Join-Path $aa 'catalog.bin'
    if (-not (Test-Path -LiteralPath $bd)) {
        [void](Show-Box (T 'nodata' @($game)) 'OK' 'Error')
        exit 1
    }
    if (Get-Process -Name 'ZeroParades' -ErrorAction SilentlyContinue) {
        [void](Show-Box (T 'running') 'OK' 'Warning')
        exit 1
    }
    $files = @()
    if (Test-Path -LiteralPath $bkOrig) { $files = @(Get-ChildItem -LiteralPath $bkOrig -File) }
    $stockCatFile = Join-Path $payload ([string]$cat.stock_payload)
    $catState = Get-State $catInst $cat
    $canFixCat = (($catState -ne 'stock') -and (Test-Path -LiteralPath $stockCatFile) -and (-not (Test-Path -LiteralPath (Join-Path $bkOrig 'catalog.bin'))))
    if (($files.Count -eq 0) -and (-not $canFixCat)) {
        [void](Show-Box (T 'un_nothing') 'OK' 'Warning')
        exit 1
    }
    if ((Show-Box (T 'un_confirm' @($game)) 'YesNo' 'Question') -ne 'Yes') {
        [void](Show-Box (T 'cancelled') 'OK' 'Information')
        exit 0
    }
    New-ProgressForm
    $k = 0
    foreach ($f in $files) {
        $k++
        Set-Progress (T 'un_run' @($f.Name)) ([int](80 * $k / ($files.Count + 1)))
        if ($f.Name -eq 'catalog.bin') { $target = $catInst } else { $target = Join-Path $bd $f.Name }
        Move-Safe $f.FullName $target
        Log ('restored ' + $f.Name)
    }
    # the catalog: when no original copy was saved (it was not the stock one before), restore the verified stock catalog from the package
    if ($canFixCat) {
        Set-Progress (T 'un_run' @('catalog.bin')) 90
        $tmp = $catInst + '.restore'
        Copy-FileP $stockCatFile $tmp
        if ((Get-Sha256 $tmp) -ne [string]$cat.stock_sha256) {
            Remove-Item -LiteralPath $tmp -Force
            throw 'the stock catalog inside the package failed its check'
        }
        Move-Safe $tmp $catInst
        Log 'catalog.bin restored from the package (stock)'
    }
    $iv = Join-Path $bk 'installed_version.txt'
    if (Test-Path -LiteralPath $iv) { Remove-Item -LiteralPath $iv -Force }
    $nd = Join-Path $aa 'ArabicPatch_new'
    if (Test-Path -LiteralPath $nd) { Remove-Item -LiteralPath $nd -Recurse -Force }
    Save-Log $bk
    Close-Progress
    [void](Show-Box (T 'un_done') 'OK' 'Information')
    exit 0
}
catch {
    Close-Progress
    Log ('ERROR: ' + $_.Exception.Message)
    if ($bk) { Save-Log $bk }
    [void](Show-Box (T 'fail' @($_.Exception.Message)) 'OK' 'Error')
    exit 1
}
