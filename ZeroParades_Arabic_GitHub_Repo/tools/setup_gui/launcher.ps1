param(
    [string]$Mode = "",
    [string]$Arg1 = ""
)

$ErrorActionPreference = "Stop"

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

try { [System.Windows.Forms.Application]::EnableVisualStyles() } catch {}
try { [System.Windows.Forms.Application]::SetCompatibleTextRenderingDefault($false) } catch {}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir   = Split-Path -Parent $ScriptDir
$ToolsDir  = Join-Path $RootDir "tools"
if (-not (Test-Path (Join-Path $ToolsDir "VERSION"))) {
    # When running from tools\setup_gui during development
    $ToolsDir = Split-Path -Parent $ScriptDir
    $RootDir  = Split-Path -Parent $ToolsDir
}

$PyExe = Join-Path $RootDir "runtime\python.exe"
$BgPath = Join-Path $ToolsDir "installer_bg.jpg"
$VerPath = Join-Path $ToolsDir "VERSION"
$Version = if (Test-Path $VerPath) { (Get-Content -Path $VerPath -Raw -Encoding UTF8).Trim() } else { "7.3" }

function Get-SteamLibraryFolders {
    $libs = New-Object System.Collections.Generic.List[string]
    $cands = New-Object System.Collections.Generic.List[string]
    try {
        $reg = Get-ItemProperty -Path "HKCU:\Software\Valve\Steam" -Name "SteamPath" -ErrorAction SilentlyContinue
        if ($reg -and $reg.SteamPath) { $cands.Add(($reg.SteamPath -replace '/', '\')) }
    } catch {}
    try {
        $reg2 = Get-ItemProperty -Path "HKLM:\SOFTWARE\WOW6432Node\Valve\Steam" -Name "InstallPath" -ErrorAction SilentlyContinue
        if ($reg2 -and $reg2.InstallPath) { $cands.Add($reg2.InstallPath) }
    } catch {}
    $pf86 = [Environment]::GetFolderPath("ProgramFilesX86")
    if ($pf86) { $cands.Add((Join-Path $pf86 "Steam")) }
    foreach ($sp in ($cands | Select-Object -Unique)) {
        if (-not $sp -or -not (Test-Path $sp)) { continue }
        $libs.Add($sp)
        $vdf = Join-Path $sp "steamapps\libraryfolders.vdf"
        if (Test-Path $vdf) {
            $txt = Get-Content -Path $vdf -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
            if ($txt) {
                $matches = [regex]::Matches($txt, '"path"\s+"([^"]+)"')
                foreach ($m in $matches) {
                    $p = $m.Groups[1].Value -replace '\\\\', '\'
                    if (Test-Path $p) { $libs.Add($p) }
                }
            }
        }
    }
    return ($libs | Select-Object -Unique)
}

function Find-GameDir {
    $names = @("ZERO PARADES - For Dead Spies", "Zero Parades", "ZERO PARADES", "ZeroParades")
    $cands = New-Object System.Collections.Generic.List[string]

    # Next to launcher or parent
    $cands.Add($RootDir)
    $cands.Add((Split-Path -Parent $RootDir))

    # Saved game_path.txt
    $saved = Join-Path $RootDir "game_path.txt"
    if (Test-Path $saved) {
        $s = (Get-Content -Path $saved -Raw -Encoding UTF8 -ErrorAction SilentlyContinue)
        if ($s) { $cands.Add($s.Trim().Trim('"')) }
    }

    # GOG Registry
    foreach ($rk in @("HKLM:\SOFTWARE\WOW6432Node\GOG.com\Games\1726016440", "HKLM:\SOFTWARE\GOG.com\Games\1726016440")) {
        try {
            $gp = Get-ItemProperty -Path $rk -Name "path" -ErrorAction SilentlyContinue
            if ($gp -and $gp.path) { $cands.Add($gp.path) }
        } catch {}
    }

    # Steam Libraries
    foreach ($lib in (Get-SteamLibraryFolders)) {
        foreach ($n in $names) {
            $cands.Add((Join-Path $lib "steamapps\common\$n"))
        }
    }

    # Common drive roots
    foreach ($d in [System.IO.DriveInfo]::GetDrives()) {
        if ($d.DriveType -ne [System.IO.DriveType]::Fixed) { continue }
        $r = $d.RootDirectory.FullName
        foreach ($n in $names) {
            $cands.Add((Join-Path $r $n))
            $cands.Add((Join-Path $r "Games\$n"))
            $cands.Add((Join-Path $r "GOG Games\$n"))
            $cands.Add((Join-Path $r "GOG Galaxy\Games\$n"))
            $cands.Add((Join-Path $r "SteamLibrary\steamapps\common\$n"))
            $cands.Add((Join-Path $r "Steam\steamapps\common\$n"))
        }
    }

    foreach ($c in $cands) {
        if ($c -and (Test-Path (Join-Path $c "ZeroParades.exe"))) {
            return (Resolve-Path $c).Path
        }
    }
    return ""
}

function Inspect-GameDir([string]$dir) {
    $info = [PSCustomObject]@{
        Valid     = $false
        Dir       = if ($dir) { $dir.Trim().Trim('"') } else { "" }
        Store     = "Unknown"
        Patched   = $false
        HasBackup = $false
        Status    = "اختر مجلد اللعبة الذي يحتوي على ZeroParades.exe"
    }
    if (-not $info.Dir -or -not (Test-Path $info.Dir)) { return $info }
    if (-not (Test-Path (Join-Path $info.Dir "ZeroParades.exe"))) {
        $info.Status = "المجلد المحدد لا يحتوي على ZeroParades.exe"
        return $info
    }
    $sw = Join-Path $info.Dir "ZeroParades_Data\StreamingAssets\aa\StandaloneWindows64"
    $big = Join-Path $sw "g5ibkj7vdwf2g67g_assets_all_9eb206f8e0ca7a9202649e6666b53149.bundle"
    if (-not (Test-Path $big)) {
        $info.Status = "ملفات حزم اللعبة (StreamingAssets\aa) غير موجودة في هذا المسار"
        return $info
    }
    $info.Valid = $true

    if ((Test-Path (Join-Path $info.Dir "ZeroParades_Data\Plugins\x86_64\steam_api64.dll")) -or
        (Test-Path (Join-Path $info.Dir "steam_appid.txt"))) {
        $info.Store = "Steam"
    } elseif ((Get-ChildItem -Path $info.Dir -Filter "goggame-*.info" -ErrorAction SilentlyContinue | Measure-Object).Count -gt 0 -or
              (Test-Path (Join-Path $info.Dir "Galaxy64.dll"))) {
        $info.Store = "GOG"
    } else {
        $info.Store = "Steam/GOG"
    }

    $bkp = Join-Path $info.Dir "ArabicPatch_Backup"
    $origBig = Join-Path $bkp "g5ibkj7vdwf2g67g_assets_all_9eb206f8e0ca7a9202649e6666b53149.bundle"
    $info.HasBackup = (Test-Path $origBig) -or (Test-Path (Join-Path $bkp "before_font_port")) -or (Test-Path (Join-Path $bkp "before_in_place_patch"))
    if ($info.HasBackup -and (Test-Path $origBig)) {
        $info.Patched = ((Get-Item $big).Length -ne (Get-Item $origBig).Length)
    }

    if ($info.Patched) {
        $info.Status = "✓ تم اكتشاف اللعبة (نسخة $($info.Store)) — معرّبة حاليًا (يمكن التحديث إلى v$Version أو استعادة الأصل)"
    } else {
        $info.Status = "✓ تم اكتشاف اللعبة (نسخة $($info.Store)) — جاهزة لتثبيت التعريب (v$Version)"
    }
    return $info
}

function Invoke-PyStep([string]$pyArgs, [string]$stdinText = "") {
    if (-not (Test-Path $PyExe)) {
        throw "مجلد runtime\python.exe غير موجود بجانب الأداة."
    }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $PyExe
    $psi.Arguments = $pyArgs
    $psi.WorkingDirectory = $RootDir
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.RedirectStandardInput = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.EnvironmentVariables["PYTHONUTF8"] = "1"
    $psi.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1"

    $p = New-Object System.Diagnostics.Process
    $p.StartInfo = $psi
    [void]$p.Start()
    if ($stdinText) {
        $p.StandardInput.Write($stdinText)
    }
    $p.StandardInput.Close()
    $outTask = $p.StandardOutput.ReadToEndAsync()
    $errTask = $p.StandardError.ReadToEndAsync()
    while (-not $p.HasExited) {
        [System.Windows.Forms.Application]::DoEvents()
        [System.Threading.Thread]::Sleep(25)
    }
    $p.WaitForExit()
    [void]$outTask.Wait()
    [void]$errTask.Wait()
    return [PSCustomObject]@{
        ExitCode = $p.ExitCode
        StdOut   = $outTask.Result
        StdErr   = $errTask.Result
    }
}

function Get-InstallSteps([string]$gameDir) {
    $sixBundles = '997bd53a567ef5d457721758bc6bcd16.bundle ff109a53fc7ba40b5238fc7c63d0c4b7.bundle 42b0e343f2cf20a88ed268c45326b99e.bundle df35f51bd79be446abfacef19d6794a3.bundle b4eaac691daffe7383c27cded60a02bc.bundle 7c1b62aa1547cf298fd1304c258061af.bundle'
    return @(
        @{ Pct = 10;  Msg = "فحص ملفات المتجر والكتالوج (قبل التعديل)…"; Args = "`"tools\store_check.py`" `"$gameDir`" --pre"; AllowNonZero = $true; Kind = "pre" },
        @{ Pct = 20;  Msg = "التحقق من إصدار اللعبة والنسخ الاحتياطي…"; Args = "`"tools\version_guard.py`" `"$gameDir`""; AllowNonZero = $false; Kind = "guard" },
        @{ Pct = 38;  Msg = "حقن الخط العربي في حزمة الخطوط…"; Args = "`"tools\port_arabic_font.py`" --game `"$gameDir`""; AllowNonZero = $false; Kind = "font" },
        @{ Pct = 65;  Msg = "بناء وحقن حزمة الترجمة العربية (v$Version)…"; Args = "`"tools\rebuild_translation.py`" --game `"$gameDir`""; AllowNonZero = $false; Kind = "tr" },
        @{ Pct = 78;  Msg = "فحص وتصحيح التباعد في الحزمة الرئيسية…"; Args = "`"tools\fix_spacing_big.py`" --game `"$gameDir`""; AllowNonZero = $false; Kind = "big" },
        @{ Pct = 90;  Msg = "فحص وتصحيح التباعد في الحزم الست…"; Args = "`"tools\fix_spacing_big.py`" --game `"$gameDir`" --bundles $sixBundles"; AllowNonZero = $false; Kind = "sb" },
        @{ Pct = 95;  Msg = "التحقق النهائي من الكتالوج…"; Args = "`"tools\store_check.py`" `"$gameDir`" --post"; AllowNonZero = $true; Kind = "post" },
        @{ Pct = 100; Msg = "إنشاء تقرير التثبيت FIX_REPORT.txt…"; Args = ""; AllowNonZero = $true; Kind = "report" }
    )
}

function Run-InstallSequence([string]$gameDir, [scriptblock]$onProgress, [scriptblock]$onConfirmUpdate) {
    Set-Content -Path (Join-Path $RootDir "game_path.txt") -Value $gameDir -Encoding UTF8
    $codes = @{ font = "skip"; tr = "skip"; big = "skip"; sb = "skip" }
    $steps = Get-InstallSteps $gameDir
    foreach ($st in $steps) {
        if ($onProgress) { & $onProgress $st.Pct $st.Msg }
        if ($st.Kind -eq "report") {
            $repArgs = "`"tools\make_report.py`" `"$gameDir`" font=$($codes.font) translation=$($codes.tr) spacing_big=$($codes.big) spacing_bundles=$($codes.sb)"
            [void](Invoke-PyStep $repArgs)
            continue
        }
        $stdin = ""
        if ($st.Kind -eq "guard") {
            $stdin = "n`n"
            $res = Invoke-PyStep $st.Args $stdin
            if ($res.ExitCode -ne 0) {
                $ok = $true
                if ($onConfirmUpdate) { $ok = & $onConfirmUpdate }
                if (-not $ok) { throw "تم إلغاء التثبيت من قِبل المستخدم." }
                $res = Invoke-PyStep $st.Args "y`n"
                if ($res.ExitCode -ne 0) { throw "فشل التحقق من إصدار اللعبة:`n$($res.StdOut)`n$($res.StdErr)" }
            }
            continue
        }
        $res = Invoke-PyStep $st.Args ""
        if ($codes.ContainsKey($st.Kind)) { $codes[$st.Kind] = "$($res.ExitCode)" }
        if (-not $st.AllowNonZero -and $res.ExitCode -ne 0) {
            throw "فشل في خطوة ($($st.Kind)):`n$($res.StdOut)`n$($res.StdErr)"
        }
    }
}

# Handle CLI test/screenshot modes
$mLower = $Mode.ToLowerInvariant()
if ($mLower -eq "--test") {
    $target = if ($Arg1) { $Arg1 } else { Find-GameDir }
    $gi = Inspect-GameDir $target
    Write-Output ("Valid   : " + $gi.Valid)
    Write-Output ("Dir     : " + $gi.Dir)
    Write-Output ("Store   : " + $gi.Store)
    Write-Output ("Patched : " + $gi.Patched)
    Write-Output ("Backup  : " + $gi.HasBackup)
    Write-Output ("Status  : " + $gi.Status)
    if ($gi.Valid) { exit 0 } else { exit 1 }
}

# Build GUI Form
$form = New-Object System.Windows.Forms.Form
$form.Text = "تعريب ZERO PARADES — الإصدار $Version"
$form.ClientSize = New-Object System.Drawing.Size(860, 620)
$form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedDialog
$form.MaximizeBox = $false
$form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
$form.BackColor = [System.Drawing.Color]::FromArgb(14, 15, 20)
try {
    $prop = $form.GetType().GetProperty("DoubleBuffered", [System.Reflection.BindingFlags]"Instance,NonPublic")
    if ($prop) { $prop.SetValue($form, $true, $null) }
} catch {}

$bgImg = $null
if (Test-Path $BgPath) {
    $bgImg = [System.Drawing.Image]::FromFile($BgPath)
}

$form.Add_Paint({
    param($sender, $e)
    $g = $e.Graphics
    $g.Clear([System.Drawing.Color]::FromArgb(14, 15, 20))
    if ($bgImg -ne $null) {
        $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $heroH = [int][Math]::Round($form.ClientSize.Width * ($bgImg.Height / [double]$bgImg.Width))
        $g.DrawImage($bgImg, (New-Object System.Drawing.Rectangle(0, 0, $form.ClientSize.Width, $heroH)))
        $fadeStart = [Math]::Max(0, $heroH - 72)
        $br = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
            (New-Object System.Drawing.Point(0, $fadeStart)),
            (New-Object System.Drawing.Point(0, $heroH)),
            [System.Drawing.Color]::FromArgb(0, 14, 15, 20),
            [System.Drawing.Color]::FromArgb(255, 14, 15, 20)
        )
        $g.FillRectangle($br, 0, $fadeStart, $form.ClientSize.Width, $heroH - $fadeStart)
        $br.Dispose()
    }
})

$card = New-Object System.Windows.Forms.Panel
$card.Location = New-Object System.Drawing.Point(22, 382)
$card.Size = New-Object System.Drawing.Size(816, 228)
$card.BackColor = [System.Drawing.Color]::FromArgb(238, 16, 18, 24)
$card.Add_Paint({
    param($sender, $e)
    $pen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(150, 224, 168, 56), 1.5)
    $e.Graphics.DrawRectangle($pen, 0, 0, $card.Width - 1, $card.Height - 1)
    $pen.Dispose()
})

$lblTitle = New-Object System.Windows.Forms.Label
$lblTitle.RightToLeft = [System.Windows.Forms.RightToLeft]::Yes
$lblTitle.ForeColor = [System.Drawing.Color]::FromArgb(245, 199, 98)
$lblTitle.BackColor = [System.Drawing.Color]::Transparent
$lblTitle.Font = New-Object System.Drawing.Font("Segoe UI", 12.5, [System.Drawing.FontStyle]::Bold)
$lblTitle.Text = "تعريب " + [char]0x200E + "ZERO PARADES — For Dead Spies" + [char]0x200E + " — الإصدار $Version"
$lblTitle.Location = New-Object System.Drawing.Point(18, 10)
$lblTitle.Size = New-Object System.Drawing.Size(780, 28)

$lblSub = New-Object System.Windows.Forms.Label
$lblSub.RightToLeft = [System.Windows.Forms.RightToLeft]::Yes
$lblSub.ForeColor = [System.Drawing.Color]::FromArgb(205, 210, 220)
$lblSub.BackColor = [System.Drawing.Color]::Transparent
$lblSub.Font = New-Object System.Drawing.Font("Segoe UI", 9, [System.Drawing.FontStyle]::Regular)
$lblSub.Text = "مثبّت نظيف لـ Nexus Mods — متوافق مع نسختي Steam وGOG — داخل اللعبة اختر اللغة German / العربية"
$lblSub.Location = New-Object System.Drawing.Point(18, 38)
$lblSub.Size = New-Object System.Drawing.Size(780, 22)

$txtPath = New-Object System.Windows.Forms.TextBox
$txtPath.RightToLeft = [System.Windows.Forms.RightToLeft]::No
$txtPath.Font = New-Object System.Drawing.Font("Consolas", 9.75)
$txtPath.BackColor = [System.Drawing.Color]::FromArgb(30, 34, 44)
$txtPath.ForeColor = [System.Drawing.Color]::White
$txtPath.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
$txtPath.Location = New-Object System.Drawing.Point(136, 66)
$txtPath.Size = New-Object System.Drawing.Size(662, 27)

$btnBrowse = New-Object System.Windows.Forms.Button
$btnBrowse.RightToLeft = [System.Windows.Forms.RightToLeft]::Yes
$btnBrowse.Text = "استعراض…"
$btnBrowse.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$btnBrowse.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
$btnBrowse.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(90, 96, 112)
$btnBrowse.BackColor = [System.Drawing.Color]::FromArgb(52, 57, 70)
$btnBrowse.ForeColor = [System.Drawing.Color]::White
$btnBrowse.Cursor = [System.Windows.Forms.Cursors]::Hand
$btnBrowse.Location = New-Object System.Drawing.Point(18, 65)
$btnBrowse.Size = New-Object System.Drawing.Size(108, 29)

$lblStatus = New-Object System.Windows.Forms.Label
$lblStatus.RightToLeft = [System.Windows.Forms.RightToLeft]::Yes
$lblStatus.BackColor = [System.Drawing.Color]::Transparent
$lblStatus.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$lblStatus.Location = New-Object System.Drawing.Point(18, 99)
$lblStatus.Size = New-Object System.Drawing.Size(780, 24)

$bar = New-Object System.Windows.Forms.ProgressBar
$bar.Location = New-Object System.Drawing.Point(18, 127)
$bar.Size = New-Object System.Drawing.Size(780, 12)
$bar.Minimum = 0
$bar.Maximum = 100
$bar.Visible = $false

$lblStep = New-Object System.Windows.Forms.Label
$lblStep.RightToLeft = [System.Windows.Forms.RightToLeft]::Yes
$lblStep.ForeColor = [System.Drawing.Color]::FromArgb(220, 225, 235)
$lblStep.BackColor = [System.Drawing.Color]::Transparent
$lblStep.Font = New-Object System.Drawing.Font("Segoe UI", 9)
$lblStep.Location = New-Object System.Drawing.Point(18, 142)
$lblStep.Size = New-Object System.Drawing.Size(780, 22)
$lblStep.Visible = $false

$btnInstall = New-Object System.Windows.Forms.Button
$btnInstall.RightToLeft = [System.Windows.Forms.RightToLeft]::Yes
$btnInstall.Text = "تثبيت التعريب"
$btnInstall.Font = New-Object System.Drawing.Font("Segoe UI", 11, [System.Drawing.FontStyle]::Bold)
$btnInstall.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
$btnInstall.FlatAppearance.BorderSize = 0
$btnInstall.BackColor = [System.Drawing.Color]::FromArgb(224, 168, 56)
$btnInstall.ForeColor = [System.Drawing.Color]::FromArgb(20, 16, 8)
$btnInstall.Cursor = [System.Windows.Forms.Cursors]::Hand
$btnInstall.Location = New-Object System.Drawing.Point(538, 172)
$btnInstall.Size = New-Object System.Drawing.Size(260, 42)

$btnUninstall = New-Object System.Windows.Forms.Button
$btnUninstall.RightToLeft = [System.Windows.Forms.RightToLeft]::Yes
$btnUninstall.Text = "إلغاء التعريب (استعادة الأصل)"
$btnUninstall.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$btnUninstall.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
$btnUninstall.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(170, 75, 75)
$btnUninstall.BackColor = [System.Drawing.Color]::FromArgb(46, 26, 30)
$btnUninstall.ForeColor = [System.Drawing.Color]::FromArgb(255, 195, 190)
$btnUninstall.Cursor = [System.Windows.Forms.Cursors]::Hand
$btnUninstall.Location = New-Object System.Drawing.Point(276, 172)
$btnUninstall.Size = New-Object System.Drawing.Size(250, 42)

$btnReport = New-Object System.Windows.Forms.Button
$btnReport.RightToLeft = [System.Windows.Forms.RightToLeft]::Yes
$btnReport.Text = "فتح التقرير"
$btnReport.Font = New-Object System.Drawing.Font("Segoe UI", 9)
$btnReport.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
$btnReport.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(90, 96, 112)
$btnReport.BackColor = [System.Drawing.Color]::FromArgb(34, 38, 48)
$btnReport.ForeColor = [System.Drawing.Color]::FromArgb(215, 220, 230)
$btnReport.Cursor = [System.Windows.Forms.Cursors]::Hand
$btnReport.Location = New-Object System.Drawing.Point(18, 172)
$btnReport.Size = New-Object System.Drawing.Size(120, 42)

$card.Controls.AddRange(@($lblTitle, $lblSub, $txtPath, $btnBrowse, $lblStatus, $bar, $lblStep, $btnInstall, $btnUninstall, $btnReport))
$form.Controls.Add($card)

$script:busy = $false
$script:curInfo = Inspect-GameDir ""

$refreshUi = {
    $script:curInfo = Inspect-GameDir $txtPath.Text
    $lblStatus.Text = $script:curInfo.Status
    if ($script:curInfo.Valid) {
        $lblStatus.ForeColor = [System.Drawing.Color]::FromArgb(115, 225, 145)
        $btnInstall.Text = if ($script:curInfo.Patched) { "تحديث / إعادة تثبيت التعريب" } else { "تثبيت التعريب" }
        $btnInstall.Enabled = $true
        $btnUninstall.Enabled = $script:curInfo.HasBackup
        $btnReport.Enabled = Test-Path (Join-Path $script:curInfo.Dir "FIX_REPORT.txt")
    } else {
        $lblStatus.ForeColor = [System.Drawing.Color]::FromArgb(245, 165, 95)
        $btnInstall.Text = "تثبيت التعريب"
        $btnInstall.Enabled = $false
        $btnUninstall.Enabled = $false
        $btnReport.Enabled = $false
    }
}

$txtPath.Add_TextChanged({ if (-not $script:busy) { & $refreshUi } })

$btnBrowse.Add_Click({
    $fbd = New-Object System.Windows.Forms.FolderBrowserDialog
    $fbd.Description = "اختر مجلد لعبة Zero Parades (الذي يحتوي على ZeroParades.exe)"
    if ($txtPath.Text -and (Test-Path $txtPath.Text)) { $fbd.SelectedPath = $txtPath.Text }
    if ($fbd.ShowDialog($form) -eq [System.Windows.Forms.DialogResult]::OK) {
        $txtPath.Text = $fbd.SelectedPath
    }
})

$btnReport.Add_Click({
    if ($script:curInfo.Valid) {
        $rp = Join-Path $script:curInfo.Dir "FIX_REPORT.txt"
        if (Test-Path $rp) { Start-Process "notepad.exe" "`"$rp`"" }
    }
})

$setBusy = {
    param([bool]$b)
    $script:busy = $b
    $txtPath.Enabled = -not $b
    $btnBrowse.Enabled = -not $b
    $btnInstall.Enabled = -not $b
    $btnUninstall.Enabled = -not $b
    $btnReport.Enabled = -not $b
    $bar.Visible = $b
    $lblStep.Visible = $b
    if (-not $b) { & $refreshUi }
}

$btnInstall.Add_Click({
    if (-not $script:curInfo.Valid -or $script:busy) { return }
    $gameDir = $script:curInfo.Dir
    & $setBusy $true
    $bar.Value = 2
    $lblStep.Text = "جارٍ التحضير…"
    try {
        Run-InstallSequence $gameDir {
            param($pct, $msg)
            $bar.Value = [Math]::Min(100, [Math]::Max(0, $pct))
            $lblStep.Text = $msg
            [System.Windows.Forms.Application]::DoEvents()
        } {
            $ans = [System.Windows.Forms.MessageBox]::Show(
                $form,
                "تم اكتشاف تحديث جديد للعبة يختلف عن النسخة الاحتياطية السابقة.`nهل تريد أرشفة النسخة الاحتياطية القديمة والمتابعة؟",
                "تحديث اللعبة",
                [System.Windows.Forms.MessageBoxButtons]::YesNo,
                [System.Windows.Forms.MessageBoxIcon]::Question,
                [System.Windows.Forms.MessageBoxDefaultButton]::Button1,
                ([System.Windows.Forms.MessageBoxOptions]::RightAlign -bor [System.Windows.Forms.MessageBoxOptions]::RtlReading)
            )
            return ($ans -eq [System.Windows.Forms.DialogResult]::Yes)
        }
        & $setBusy $false
        [System.Windows.Forms.MessageBox]::Show(
            $form,
            "تم تثبيت تعريب ZERO PARADES (v$Version) بنجاح!`n`nداخل اللعبة اختر اللغة: German / العربية.",
            "تم التثبيت بنجاح",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Information,
            [System.Windows.Forms.MessageBoxDefaultButton]::Button1,
            ([System.Windows.Forms.MessageBoxOptions]::RightAlign -bor [System.Windows.Forms.MessageBoxOptions]::RtlReading)
        ) | Out-Null
    } catch {
        & $setBusy $false
        [System.Windows.Forms.MessageBox]::Show(
            $form,
            $_.Exception.Message,
            "خطأ أثناء التثبيت",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Error
        ) | Out-Null
    }
})

$btnUninstall.Add_Click({
    if (-not $script:curInfo.Valid -or $script:busy) { return }
    $ans = [System.Windows.Forms.MessageBox]::Show(
        $form,
        "هل تريد استعادة ملفات اللعبة الأصلية وإزالة التعريب بالكامل؟",
        "تأكيد إلغاء التعريب",
        [System.Windows.Forms.MessageBoxButtons]::YesNo,
        [System.Windows.Forms.MessageBoxIcon]::Warning,
        [System.Windows.Forms.MessageBoxDefaultButton]::Button2,
        ([System.Windows.Forms.MessageBoxOptions]::RightAlign -bor [System.Windows.Forms.MessageBoxOptions]::RtlReading)
    )
    if ($ans -ne [System.Windows.Forms.DialogResult]::Yes) { return }
    $gameDir = $script:curInfo.Dir
    & $setBusy $true
    $bar.Value = 35
    $lblStep.Text = "استعادة الملفات الأصلية من النسخة الاحتياطية…"
    try {
        $res = Invoke-PyStep "`"tools\restore_original.py`" `"$gameDir`""
        if ($res.ExitCode -ne 0) { throw "فشلت الاستعادة:`n$($res.StdOut)`n$($res.StdErr)" }
        $bar.Value = 100
        & $setBusy $false
        [System.Windows.Forms.MessageBox]::Show(
            $form,
            "تمت استعادة ملفات اللعبة الأصلية بنجاح.",
            "تم إلغاء التعريب",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Information,
            [System.Windows.Forms.MessageBoxDefaultButton]::Button1,
            ([System.Windows.Forms.MessageBoxOptions]::RightAlign -bor [System.Windows.Forms.MessageBoxOptions]::RtlReading)
        ) | Out-Null
    } catch {
        & $setBusy $false
        [System.Windows.Forms.MessageBox]::Show($form, $_.Exception.Message, "خطأ", [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Error) | Out-Null
    }
})

$detected = Find-GameDir
if ($detected) { $txtPath.Text = $detected }
& $refreshUi

$form.Add_Shown({
    $txtPath.SelectionLength = 0
    if ($btnInstall.Enabled) { $btnInstall.Focus() }
})

if ($mLower -eq "--screenshot") {
    $outPng = [System.IO.Path]::GetFullPath($Arg1)
    $parent = Split-Path -Parent $outPng
    if ($parent -and -not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    $form.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
    $form.Location = New-Object System.Drawing.Point(-32000, -32000)
    $form.ShowInTaskbar = $false
    $form.Show()
    [System.Windows.Forms.Application]::DoEvents()
    $bmp = New-Object System.Drawing.Bitmap($form.Width, $form.Height)
    $form.DrawToBitmap($bmp, (New-Object System.Drawing.Rectangle(0, 0, $form.Width, $form.Height)))
    $bmp.Save($outPng, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    $form.Close()
    Write-Output "Screenshot saved: $outPng"
    exit 0
}

[System.Windows.Forms.Application]::Run($form)
