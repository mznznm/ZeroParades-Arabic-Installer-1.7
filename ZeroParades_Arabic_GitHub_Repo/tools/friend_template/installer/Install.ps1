# ZERO PARADES Arabic patch - installer, in-place design v2 (UTF-8 with BOM). No Python needed, no network, no downloads.
param([string]$GamePath = '', [switch]$Check)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Common.ps1')
$pkg = Split-Path -Parent $PSScriptRoot
$payload = Join-Path $pkg 'payload'
$manifest = Get-Content -LiteralPath (Join-Path $pkg 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$bundles = @($manifest.bundles)
$cat = $manifest.catalog
$bk = $null
$newDir = $null
$done = New-Object System.Collections.ArrayList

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
    $bkUnv = Join-Path $bk 'friend_unverified'
    $newDir = Join-Path $aa 'ArabicPatch_new'
    Log ('Game folder: ' + $game)
    if (-not (Test-Path -LiteralPath $bd)) {
        [void](Show-Box (T 'nodata' @($game)) 'OK' 'Error')
        exit 1
    }
    if (Get-Process -Name 'ZeroParades' -ErrorAction SilentlyContinue) {
        [void](Show-Box (T 'running') 'OK' 'Warning')
        exit 1
    }
    if (Test-Path -LiteralPath $newDir) { Remove-Item -LiteralPath $newDir -Recurse -Force }

    # ---------------------------------------------------------------- analysis (reads only)
    New-ProgressForm
    Set-Progress (T 'scanning') 0
    $problems = New-Object System.Collections.ArrayList
    $items = New-Object System.Collections.ArrayList
    foreach ($e in $bundles) {
        [void]$items.Add(@{ e = $e; name = [string]$e.name; inst = (Join-Path $bd ([string]$e.name)); state = ''; src = $null })
    }
    $i = 0
    foreach ($it in $items) {
        $i++
        Set-Progress (T 'checkfile' @($it.name)) ([int](100 * $i / ($items.Count + 1)))
        $it.state = Get-State $it.inst $it.e
        if (($it.e.mode -eq 'delta') -and ($it.state -ne 'final')) {
            if ($it.state -eq 'stock') {
                $it.src = $it.inst
            }
            else {
                $b = Join-Path $bkOrig $it.name
                if (Test-Stock $b $it.e.stock_size $it.e.stock_sha256) { $it.src = $b }
                else { [void]$problems.Add((T 'p_src' @($it.name))) }
            }
        }
        Log ($it.name + ' : ' + $it.state + ' (' + $it.e.mode + ')')
    }
    $catInst = Join-Path $aa 'catalog.bin'
    $catState = Get-State $catInst $cat
    Log ('catalog.bin : ' + $catState)
    $hashFile = Join-Path $aa 'catalog.hash'
    if ($manifest.catalog_hash -and (Test-Path -LiteralPath $hashFile)) {
        $cur = ([System.IO.File]::ReadAllText($hashFile)).Trim()
        if ($cur -ne [string]$manifest.catalog_hash) { Log 'note: catalog.hash differs from the one of the build this patch was made on' }
    }
    Close-Progress
    $buildItems = @($items | Where-Object { $_.state -ne 'final' })
    $needCat = ($catState -ne 'final')
    $already = (($buildItems.Count -eq 0) -and (-not $needCat))
    $details = ($problems -join "`r`n")

    if ($Check) {
        if ($problems.Count -gt 0) { Save-Log $bk; [void](Show-Box (T 'check_bad' @($details)) 'OK' 'Warning') }
        elseif ($already) { [void](Show-Box (T 'check_done') 'OK' 'Information') }
        else { [void](Show-Box (T 'check_ok') 'OK' 'Information') }
        exit 0
    }
    if ($problems.Count -gt 0) {
        Save-Log $bk
        [void](Show-Box (T 'blocked' @($details)) 'OK' 'Warning')
        exit 1
    }
    if ($already) {
        [void](Show-Box (T 'already') 'OK' 'Information')
        exit 0
    }

    # ---------------------------------------------------------------- consent
    if ((Show-Box (T 'welcome' @($game)) 'YesNo' 'Question') -ne 'Yes') {
        [void](Show-Box (T 'cancelled') 'OK' 'Information')
        exit 0
    }

    # ---------------------------------------------------------------- disk space (the replaced originals are moved, not copied)
    $need = 300
    foreach ($it in $buildItems) { $need += [long]($it.e.final_size / 1048576) }
    $free = Get-FreeMB $aa
    if (($free -ge 0) -and ($free -lt $need)) {
        [void](Show-Box (T 'space' @($free, $need)) 'OK' 'Error')
        exit 1
    }

    # ---------------------------------------------------------------- 1) build every new file next to the game files and check it
    New-ProgressForm
    Set-Progress (T 'backup') 2
    New-Item -ItemType Directory -Force -Path $bk | Out-Null
    New-Item -ItemType Directory -Force -Path $newDir | Out-Null
    $n = $buildItems.Count
    $k = 0
    foreach ($it in $buildItems) {
        $k++
        $e = $it.e
        $out = Join-Path $newDir $it.name
        Set-Progress (T 'build' @($it.name)) ([int](5 + 80 * ($k - 1) / [Math]::Max($n, 1)))
        if ($e.mode -eq 'copy') {
            Copy-FileP (Join-Path $payload $e.payload) $out
        }
        else {
            Apply-Delta $it.src (Join-Path $payload $e.payload) $e.ops $out
        }
        Set-Progress (T 'verify' @($it.name)) ([int](5 + 80 * ($k - 0.5) / [Math]::Max($n, 1)))
        if (((Get-Item -LiteralPath $out).Length -ne [long]$e.final_size) -or ((Get-Sha256 $out) -ne [string]$e.final_sha256)) {
            throw ('file check failed: ' + $it.name)
        }
    }
    $newCat = Join-Path $newDir 'catalog.bin'
    if ($needCat) {
        Copy-FileP (Join-Path $payload $cat.payload) $newCat
        if ((Get-Sha256 $newCat) -ne [string]$cat.final_sha256) { throw 'file check failed: catalog.bin' }
    }

    # ---------------------------------------------------------------- 2) swap: originals are MOVED to ArabicPatch_Backup, new files moved in; the catalog goes last
    Set-Progress (T 'swap') 92
    foreach ($it in $buildItems) {
        Swap-In $it.inst (Join-Path $newDir $it.name) $it.state $bkOrig $bkUnv $done
    }
    if ($needCat) {
        Swap-In $catInst $newCat $catState $bkOrig $bkUnv $done
    }
    Remove-Item -LiteralPath $newDir -Recurse -Force
    [System.IO.File]::WriteAllText((Join-Path $bk 'installed_version.txt'), [string]$manifest.version)
    Log 'DONE'
    Save-Log $bk
    Close-Progress
    [void](Show-Box (T 'done') 'OK' 'Information')
    exit 0
}
catch {
    Close-Progress
    $msg = $_.Exception.Message
    Log ('ERROR: ' + $msg)
    try { Undo-Swaps $done } catch { Log ('rollback problem: ' + $_.Exception.Message) }
    try {
        if ($newDir -and (Test-Path -LiteralPath $newDir)) { Remove-Item -LiteralPath $newDir -Recurse -Force }
    }
    catch { }
    if ($bk) { Save-Log $bk }
    [void](Show-Box (T 'fail' @($msg)) 'OK' 'Error')
    exit 1
}
