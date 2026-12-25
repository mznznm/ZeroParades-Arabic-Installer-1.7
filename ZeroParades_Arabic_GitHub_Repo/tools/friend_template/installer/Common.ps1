# Common helpers for Install.ps1 / Uninstall.ps1 (in-place design v2)  (UTF-8 with BOM: do not re-save it in another encoding)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$TT = @{
    'title' = 'تعريب ZERO PARADES'
    'welcome' = 'سيتم تثبيت التعريب العربي على اللعبة الموجودة في:~{0}~~• كل ملف أصلي يُستبدل يُحفَظ أولًا في المجلد ArabicPatch_Backup، فيمكنك الرجوع بتشغيل UNINSTALL.bat.~• يستغرق التثبيت بضع دقائق، وقد تبدو النافذة ساكنة لحظات: لا تغلقها.~• أغلق اللعبة وبرنامج Steam قبل المتابعة.~~هل تريد المتابعة؟'
    'found' = 'وجدت لعبة في هذا المجلد:~{0}~~هل هذه هي اللعبة التي تريد تعريبها؟'
    'notfound' = 'لم أجد مجلد اللعبة تلقائيًا.~اختر المجلد الذي يحتوي على الملف ZeroParades.exe.'
    'pick' = 'اختر مجلد اللعبة (الذي فيه ZeroParades.exe)'
    'badfolder' = 'المجلد المختار لا يحتوي على ZeroParades.exe.~هل تريد اختيار مجلد آخر؟'
    'nodata' = 'لم أجد مجلد بيانات اللعبة (ZeroParades_Data) داخل المسار المختار:~{0}'
    'running' = 'اللعبة تعمل الآن. أغلقها (وأغلق Steam أيضًا) ثم أعد المحاولة.'
    'scanning' = 'جارٍ فحص ملفات اللعبة...'
    'checkfile' = 'جارٍ فحص: {0}'
    'already' = 'التعريب مثبّت بالفعل على هذه النسخة، ولا حاجة لفعل شيء.'
    'blocked' = 'لا يمكن التثبيت لأن ملفات اللعبة لا تطابق النسخة المتوقعة. لم يتغير شيء في لعبتك.~~{0}~~الحل: استعد ملفات اللعبة الأصلية (Steam: خصائص ← الملفات المثبتة ← التحقق من سلامة الملفات) ثم شغّل INSTALL.bat من جديد. وإن استمرت المشكلة فأرسل الملف ArabicPatch_Backup\installer_log.txt لمن أرسل لك التعريب.'
    'space' = 'لا توجد مساحة كافية على القرص.~المتاح: {0} ميجابايت، والمطلوب نحو: {1} ميجابايت.'
    'backup' = 'جارٍ تجهيز مجلد النسخ الاحتياطي...'
    'build' = 'جارٍ تجهيز الملف: {0}'
    'verify' = 'جارٍ التحقق من الملف: {0}'
    'swap' = 'جارٍ تبديل الملفات داخل اللعبة...'
    'done' = 'تم التثبيت بنجاح!~~افتح اللعبة، واختر اللغة الألمانية (German) من الإعدادات، وستظهر اللعبة بالعربية.~~لإلغاء التثبيت: شغّل UNINSTALL.bat (يعيد الملفات الأصلية)، أو من Steam: خصائص ← الملفات المثبتة ← التحقق من سلامة الملفات.~ملاحظة: تحديث اللعبة من Steam قد يمسح التعريب، فشغّل INSTALL.bat من جديد.'
    'fail' = 'حدث خطأ أثناء التثبيت.~~السبب: {0}~~أُعيدت ملفات اللعبة إلى حالتها السابقة ما أمكن. إن لم تعمل اللعبة فشغّل UNINSTALL.bat، وإلا فاستعد الملفات من Steam (التحقق من سلامة الملفات).~أغلق اللعبة وSteam (وجرّب بعد إيقاف أي برنامج يفحص المجلد مؤقتًا) ثم حاول مرة أخرى.'
    'cancelled' = 'تم الإلغاء. لم يتغير شيء.'
    'check_ok' = 'نتيجة الفحص: نسخة اللعبة متوافقة تمامًا، ويمكنك التثبيت.'
    'check_done' = 'نتيجة الفحص: التعريب مثبّت بالفعل.'
    'check_bad' = 'نتيجة الفحص: نسخة اللعبة غير متوافقة، ولن يُثبَّت شيء.~~{0}'
    'un_confirm' = 'سيتم إلغاء تثبيت التعريب واستعادة ملفات اللعبة الأصلية.~~المسار: {0}~~هل تريد المتابعة؟'
    'un_done' = 'تمت استعادة ملفات اللعبة الأصلية.~إن بقي أي خلل فاستخدم Steam: خصائص ← الملفات المثبتة ← التحقق من سلامة الملفات.'
    'un_nothing' = 'لا توجد نسخة أصلية محفوظة لاستعادتها.~استخدم Steam: خصائص ← الملفات المثبتة ← التحقق من سلامة الملفات.'
    'un_run' = 'جارٍ استعادة: {0}'
    'p_src' = '• الملف الأصلي مختلف عن المتوقع أو مفقود: {0}'
    'p_cat' = '• الملف catalog.bin مختلف عن المتوقع'
}

$script:LogLines = New-Object System.Collections.ArrayList
$script:PF = $null
$script:PL = $null
$script:PB = $null
$script:Owner = New-Object System.Windows.Forms.Form
$script:Owner.TopMost = $true

function T {
    param([string]$key, [object[]]$a)
    $s = [string]$TT[$key]
    $s = $s.Replace('~', "`r`n")
    if ($a) { $s = [string]::Format($s, $a) }
    return $s
}

function Log([string]$m) {
    Write-Host $m
    [void]$script:LogLines.Add($m)
}

function Show-Box([string]$text, [string]$buttons, [string]$icon) {
    $opt = [System.Windows.Forms.MessageBoxOptions](0x80000 -bor 0x100000)    # right-aligned + right-to-left reading
    $r = [System.Windows.Forms.MessageBox]::Show($script:Owner, $text, $TT['title'], [System.Windows.Forms.MessageBoxButtons]$buttons, [System.Windows.Forms.MessageBoxIcon]$icon, [System.Windows.Forms.MessageBoxDefaultButton]::Button1, $opt)
    return $r.ToString()
}

function New-ProgressForm {
    $f = New-Object System.Windows.Forms.Form
    $f.Text = $TT['title']
    $f.Width = 560
    $f.Height = 190
    $f.StartPosition = 'CenterScreen'
    $f.FormBorderStyle = 'FixedDialog'
    $f.MaximizeBox = $false
    $f.MinimizeBox = $false
    $f.ControlBox = $false
    $f.TopMost = $true
    $f.RightToLeft = 'Yes'
    $f.RightToLeftLayout = $true
    $l = New-Object System.Windows.Forms.Label
    $l.Left = 20
    $l.Top = 25
    $l.Width = 505
    $l.Height = 60
    $l.TextAlign = 'MiddleCenter'
    $l.Font = New-Object System.Drawing.Font('Segoe UI', 11)
    $b = New-Object System.Windows.Forms.ProgressBar
    $b.Left = 20
    $b.Top = 100
    $b.Width = 505
    $b.Height = 26
    $b.Minimum = 0
    $b.Maximum = 100
    $f.Controls.Add($l)
    $f.Controls.Add($b)
    $script:PF = $f
    $script:PL = $l
    $script:PB = $b
    $f.Show()
    [System.Windows.Forms.Application]::DoEvents()
}

function Set-Progress([string]$text, [int]$pct) {
    if ($script:PF -ne $null) {
        if ($pct -lt 0) { $pct = 0 }
        if ($pct -gt 100) { $pct = 100 }
        $script:PL.Text = $text
        $script:PB.Value = $pct
        [System.Windows.Forms.Application]::DoEvents()
    }
}

function Close-Progress {
    if ($script:PF -ne $null) {
        $script:PF.Close()
        $script:PF.Dispose()
        $script:PF = $null
    }
}

function Get-Sha256([string]$path) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $fs = [System.IO.File]::OpenRead($path)
    try {
        $buf = New-Object byte[] 4194304
        while (($n = $fs.Read($buf, 0, $buf.Length)) -gt 0) {
            [void]$sha.TransformBlock($buf, 0, $n, $null, 0)
            [System.Windows.Forms.Application]::DoEvents()
        }
        [void]$sha.TransformFinalBlock($buf, 0, 0)
        return ([System.BitConverter]::ToString($sha.Hash)).Replace('-', '').ToLower()
    }
    finally {
        $fs.Close()
        $sha.Dispose()
    }
}

function Copy-FileP([string]$src, [string]$dst) {
    $fi = [System.IO.File]::OpenRead($src)
    $fo = [System.IO.File]::Create($dst)
    try {
        $buf = New-Object byte[] 4194304
        while (($n = $fi.Read($buf, 0, $buf.Length)) -gt 0) {
            $fo.Write($buf, 0, $n)
            [System.Windows.Forms.Application]::DoEvents()
        }
    }
    finally {
        $fi.Close()
        $fo.Close()
    }
}

function Apply-Delta([string]$stock, [string]$deltaPath, $ops, [string]$out) {
    $fs = [System.IO.File]::OpenRead($stock)
    $fd = [System.IO.File]::OpenRead($deltaPath)
    $fo = [System.IO.File]::Create($out)
    try {
        $buf = New-Object byte[] 4194304
        foreach ($s in @($ops)) {
            $p = ([string]$s).Split(':')
            $kind = [int]$p[0]
            $off = [long]$p[1]
            $len = [long]$p[2]
            if ($kind -eq 0) { $src = $fs } else { $src = $fd }
            [void]$src.Seek($off, [System.IO.SeekOrigin]::Begin)
            while ($len -gt 0) {
                $want = [int][Math]::Min([long]$buf.Length, $len)
                $n = $src.Read($buf, 0, $want)
                if ($n -le 0) { throw 'unexpected end of data while rebuilding a file' }
                $fo.Write($buf, 0, $n)
                $len = $len - $n
                [System.Windows.Forms.Application]::DoEvents()
            }
        }
    }
    finally {
        $fs.Close()
        $fd.Close()
        $fo.Close()
    }
}

function Get-FreeMB([string]$path) {
    try {
        $root = [System.IO.Path]::GetPathRoot($path)
        $d = New-Object System.IO.DriveInfo($root)
        return [long]($d.AvailableFreeSpace / 1048576)
    }
    catch {
        return -1
    }
}

function Test-Game([string]$p) {
    if (-not $p) { return $false }
    return (Test-Path -LiteralPath (Join-Path $p 'ZeroParades.exe'))
}

function Move-Safe([string]$src, [string]$dst) {
    $dir = Split-Path -Parent $dst
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
    [System.IO.File]::Move($src, $dst)
}

function Get-State([string]$path, $e) {
    # 'missing' | 'final' (already the patched file) | 'stock' (the original) | 'other' (anything else)
    if (-not (Test-Path -LiteralPath $path)) { return 'missing' }
    $len = (Get-Item -LiteralPath $path).Length
    $canFinal = ($len -eq [long]$e.final_size)
    $canStock = ($e.stock_sha256 -and ($len -eq [long]$e.stock_size))
    if ((-not $canFinal) -and (-not $canStock)) { return 'other' }
    $h = Get-Sha256 $path
    if ($canFinal -and ($h -eq [string]$e.final_sha256)) { return 'final' }
    if ($canStock -and ($h -eq [string]$e.stock_sha256)) { return 'stock' }
    return 'other'
}

function Swap-In([string]$inst, [string]$newFile, [string]$state, [string]$bkOrig, [string]$bkUnv, $done) {
    # the file that is being replaced is MOVED to the backup folder (never deleted, never overwritten without a copy)
    $name = [System.IO.Path]::GetFileName($inst)
    $bak = $null
    if (Test-Path -LiteralPath $inst) {
        if ($state -eq 'stock') { $bak = Join-Path $bkOrig $name } else { $bak = Join-Path $bkUnv $name }
        Move-Safe $inst $bak
    }
    [void]$done.Add(@{ inst = $inst; bak = $bak })
    Move-Safe $newFile $inst
}

function Undo-Swaps($done) {
    for ($k = $done.Count - 1; $k -ge 0; $k--) {
        $m = $done[$k]
        if (Test-Path -LiteralPath $m.inst) { Remove-Item -LiteralPath $m.inst -Force }
        if ($m.bak -and (Test-Path -LiteralPath $m.bak)) { [System.IO.File]::Move($m.bak, $m.inst) }
    }
}

function Find-Bases([string]$hint, [string]$pkg) {
    foreach ($p in @($hint, $pkg, (Split-Path -Parent $pkg), (Get-Location).Path)) {
        if ($p -and (Test-Game $p)) { return $p }
    }
    return $null
}

function Find-Candidates {
    $libs = New-Object System.Collections.ArrayList
    try {
        $sp = (Get-ItemProperty -Path 'HKCU:\Software\Valve\Steam' -ErrorAction Stop).SteamPath
        if ($sp) {
            $sp = $sp.Replace('/', '\')
            [void]$libs.Add($sp)
            $vdf = Join-Path $sp 'steamapps\libraryfolders.vdf'
            if (Test-Path -LiteralPath $vdf) {
                $txt = [System.IO.File]::ReadAllText($vdf)
                foreach ($m in [regex]::Matches($txt, '"path"\s+"([^"]+)"')) {
                    [void]$libs.Add($m.Groups[1].Value.Replace('\\', '\'))
                }
            }
        }
    }
    catch { }
    foreach ($d in [System.IO.DriveInfo]::GetDrives()) {
        if ($d.DriveType -eq 'Fixed' -and $d.IsReady) {
            $r = $d.RootDirectory.FullName
            [void]$libs.Add($r)
            foreach ($n in @('SteamLibrary', 'Steam', 'Games', 'games')) { [void]$libs.Add((Join-Path $r $n)) }
        }
    }
    $found = New-Object System.Collections.ArrayList
    foreach ($l in $libs) {
        foreach ($c in @((Join-Path $l 'steamapps\common'), $l)) {
            if (Test-Path -LiteralPath $c) {
                if (Test-Game $c) { if (-not $found.Contains($c)) { [void]$found.Add($c) } }
                foreach ($sub in (Get-ChildItem -LiteralPath $c -Directory -ErrorAction SilentlyContinue)) {
                    if (Test-Game $sub.FullName) { if (-not $found.Contains($sub.FullName)) { [void]$found.Add($sub.FullName) } }
                }
            }
        }
    }
    return $found
}

function Select-Game([string]$hint, [string]$pkg) {
    $g = Find-Bases $hint $pkg
    if ($g) { return $g }
    foreach ($c in @(Find-Candidates)) {
        if ((Show-Box (T 'found' @($c)) 'YesNo' 'Question') -eq 'Yes') { return $c }
    }
    [void](Show-Box (T 'notfound') 'OK' 'Information')
    while ($true) {
        $fb = New-Object System.Windows.Forms.FolderBrowserDialog
        $fb.Description = $TT['pick']
        $fb.ShowNewFolderButton = $false
        if ($fb.ShowDialog($script:Owner) -ne 'OK') { return $null }
        if (Test-Game $fb.SelectedPath) { return $fb.SelectedPath }
        if ((Show-Box (T 'badfolder') 'YesNo' 'Warning') -ne 'Yes') { return $null }
    }
}

function Test-Stock([string]$path, $size, $sha) {
    if (-not (Test-Path -LiteralPath $path)) { return $false }
    if ((Get-Item -LiteralPath $path).Length -ne [long]$size) { return $false }
    return ((Get-Sha256 $path) -eq [string]$sha)
}

function Save-Log([string]$dir) {
    try {
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        [System.IO.File]::WriteAllLines((Join-Path $dir 'installer_log.txt'), [string[]]$script:LogLines.ToArray(), (New-Object System.Text.UTF8Encoding($true)))
    }
    catch { }
}
