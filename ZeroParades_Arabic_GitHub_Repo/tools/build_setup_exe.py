# -*- coding: utf-8 -*-
"""Build single-file graphical Windows installer ZeroParades_Arabic_Setup.exe (v7.3)
for both Steam and GOG versions using the custom background artwork and portable Python 3.12 runtime.
"""
import argparse
import os
import struct
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TK_DIR = os.path.dirname(HERE)
CSC = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"

INSTALL_BAT_TEMPLATE = """@echo off
chcp 65001 >nul
set PYTHONUTF8=1
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
title ZERO PARADES - INSTALL (v{ver})
set "PY=%~dp0runtime\\python.exe"
if not exist "%PY%" (
  echo خطأ: مجلد runtime غير موجود.
  pause
  exit /b 1
)
set "PYTHONDONTWRITEBYTECODE=1"
set "GAME="
set "SAVED="
if exist "%~dp0game_path.txt" set /p SAVED=<"%~dp0game_path.txt"
call :try "%~1"
if not defined GAME call :try "%SAVED%"
if not defined GAME call :try "%~dp0"
if not defined GAME call :try "%CD%"
if not defined GAME call :try "%~dp0.."
if not defined GAME call :steam
if not defined GAME goto :ask
goto :found

:try
if defined GAME exit /b
if "%~1"=="" exit /b
if exist "%~1\\ZeroParades.exe" set "GAME=%~f1"
exit /b

:steam
set "STEAM="
for /f "tokens=2,*" %%A in ('reg query "HKCU\\Software\\Valve\\Steam" /v SteamPath 2^>nul ^| find "SteamPath"') do set "STEAM=%%B"
if defined STEAM set "STEAM=!STEAM:/=\\!"
for %%N in ("ZERO PARADES - For Dead Spies" "Zero Parades" "ZERO PARADES") do (
  if defined STEAM call :try "!STEAM!\\steamapps\\common\\%%~N"
  call :try "%ProgramFiles(x86)%\\Steam\\steamapps\\common\\%%~N"
  call :try "%ProgramFiles%\\Steam\\steamapps\\common\\%%~N"
  for %%D in (C D E F G H) do (
    call :try "%%D:\\SteamLibrary\\steamapps\\common\\%%~N"
    call :try "%%D:\\Steam\\steamapps\\common\\%%~N"
    call :try "%%D:\\GOG Games\\%%~N"
    call :try "%%D:\\GOG Galaxy\\Games\\%%~N"
    call :try "%%D:\\Games\\%%~N"
    call :try "%%D:\\%%~N"
  )
)
exit /b

:ask
echo.
echo لم أجد مجلد اللعبة تلقائيًا.
echo اسحب مجلد اللعبة ^(الذي يحوي ZeroParades.exe^) إلى هذه النافذة أو الصق مساره، ثم اضغط Enter:
set "ANS="
set /p "ANS="
set "ANS=%ANS:"=%"
if "%ANS%"=="" exit /b 1
call :try "%ANS%"
if not defined GAME goto :ask

:found
if "%GAME:~-1%"=="\\" set "GAME=%GAME:~0,-1%"
>"%~dp0game_path.txt" echo %GAME%
echo مجلد اللعبة: %GAME%
echo ================================================================
echo   ZERO PARADES - تطبيق كل الإصلاحات دفعة واحدة  (v{ver})
echo ================================================================
echo أغلق اللعبة وSteam/GOG أولًا.
pause
set "S_FONT=skip" & set "S_TR=skip" & set "S_BIG=skip" & set "S_SB=skip"
"%PY%" tools\\store_check.py "%GAME%" --pre
"%PY%" tools\\version_guard.py "%GAME%"
"%PY%" tools\\port_arabic_font.py --game "%GAME%"
set "S_FONT=%errorlevel%"
"%PY%" tools\\rebuild_translation.py --game "%GAME%"
set "S_TR=%errorlevel%"
"%PY%" tools\\fix_spacing_big.py --game "%GAME%"
set "S_BIG=%errorlevel%"
"%PY%" tools\\fix_spacing_big.py --game "%GAME%" --bundles 997bd53a567ef5d457721758bc6bcd16.bundle ff109a53fc7ba40b5238fc7c63d0c4b7.bundle 42b0e343f2cf20a88ed268c45326b99e.bundle df35f51bd79be446abfacef19d6794a3.bundle b4eaac691daffe7383c27cded60a02bc.bundle 7c1b62aa1547cf298fd1304c258061af.bundle
set "S_SB=%errorlevel%"
"%PY%" tools\\store_check.py "%GAME%" --post
"%PY%" tools\\make_report.py "%GAME%" font=%S_FONT% translation=%S_TR% spacing_big=%S_BIG% spacing_bundles=%S_SB%
echo.
echo تم التثبيت. داخل اللعبة: اللغة German = العربية. راجع FIX_REPORT.txt.
pause
exit /b 0
"""

UNINSTALL_BAT = """@echo off
chcp 65001 >nul
set PYTHONUTF8=1
setlocal EnableExtensions
cd /d "%~dp0"
set "PY=%~dp0runtime\\python.exe"
if not exist "%PY%" (
  echo خطأ: مجلد runtime غير موجود.
  pause
  exit /b 1
)
set "GAME="
set "SAVED="
if exist "%~dp0game_path.txt" set /p SAVED=<"%~dp0game_path.txt"
if exist "%~1\\ZeroParades.exe" set "GAME=%~f1"
if not defined GAME if defined SAVED if exist "%SAVED%\\ZeroParades.exe" set "GAME=%SAVED%"
if not defined GAME if exist "%~dp0ZeroParades.exe" set "GAME=%~dp0"
if not defined GAME if exist "%~dp0..\\ZeroParades.exe" for %%P in ("%~dp0..") do set "GAME=%%~fP"
if not defined GAME (
  set /p GAME=الصق مسار مجلد اللعبة: 
  set "GAME=%GAME:"=%"
)
"%PY%" tools\\restore_original.py "%GAME%"
pause
exit /b 0
"""


def find_runtime_source(game_dir):
    cands = [
        os.path.join(game_dir, "ArabicPatch_Backup", "ZeroParades_Arabic_Setup_v7_2_old.exe"),
        os.path.join(game_dir, "ZeroParades_Arabic_Setup.exe"),
    ]
    for p in cands:
        if os.path.exists(p) and zipfile.is_zipfile(p):
            with zipfile.ZipFile(p) as z:
                if any(n.startswith("ZeroParades_Arabic/runtime/") for n in z.namelist()):
                    return p
    raise FileNotFoundError("Could not locate portable runtime source ZIP/EXE in backup or game folder.")


def compile_setup(out_exe, bg_path, zip_path, icon_path):
    gui_dir = os.path.join(HERE, "setup_gui")
    cs_path = os.path.join(gui_dir, "SetupGui.cs")
    asm_path = os.path.join(gui_dir, "AssemblyInfo.cs")
    manifest_path = os.path.join(gui_dir, "app.manifest")
    if not os.path.exists(cs_path):
        raise FileNotFoundError("Missing " + cs_path)
    if not os.path.exists(CSC):
        raise FileNotFoundError("Missing .NET C# compiler: " + CSC)
    if not os.path.exists(bg_path):
        raise FileNotFoundError("Missing background image: " + bg_path)

    fw_dir = os.path.dirname(CSC)
    cmd = [
        CSC,
        "/nologo",
        "/target:winexe",
        "/platform:x64",
        "/optimize+",
        "/utf8output",
        "/out:" + out_exe,
        "/resource:" + bg_path + ",ZeroParades.bg.jpg",
        "/resource:" + zip_path + ",ZeroParades.payload.zip",
        "/r:System.dll",
        "/r:System.Drawing.dll",
        "/r:System.Windows.Forms.dll",
        "/r:" + os.path.join(fw_dir, "System.IO.Compression.dll"),
        "/r:" + os.path.join(fw_dir, "System.IO.Compression.FileSystem.dll"),
    ]
    if os.path.exists(manifest_path):
        cmd.append("/win32manifest:" + manifest_path)
    if icon_path and os.path.exists(icon_path):
        cmd.append("/win32icon:" + icon_path)
    cmd.append(cs_path)
    if os.path.exists(asm_path):
        cmd.append(asm_path)

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"csc.exe failed ({res.returncode}):\n{res.stdout}\n{res.stderr}")


def build_payload_zip(zip_path, runtime_src_exe=None, runtime_dir=None):
    ver = open(os.path.join(HERE, "VERSION"), "r", encoding="utf-8").read().strip()
    tool_files = [
        fn for fn in sorted(os.listdir(HERE))
        if os.path.isfile(os.path.join(HERE, fn))
        and (fn.endswith(".py") or fn.endswith(".json") or fn in ("VERSION", "arabic_font.ttf"))
        and fn not in ("build_setup_exe.py", "build_nexus_zip.py", "build_legacy_setup_exe.py")
    ]

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as outz:
        # 1. Copy portable Python 3.12 runtime from directory or previous Setup archive
        if runtime_dir:
            runtime_dir = os.path.abspath(runtime_dir)
            for root, _, files in os.walk(runtime_dir):
                for fn in sorted(files):
                    if fn.endswith(".pyc"):
                        continue
                    full = os.path.join(root, fn)
                    rel = os.path.relpath(full, runtime_dir).replace("\\", "/")
                    outz.write(full, f"ZeroParades_Arabic/runtime/{rel}")
        else:
            with zipfile.ZipFile(runtime_src_exe, "r") as rtz:
                for info in rtz.infolist():
                    if info.filename.startswith("ZeroParades_Arabic/runtime/") and not info.is_dir():
                        outz.writestr(info.filename, rtz.read(info.filename))

        # 2. Updated v7.3 Excel
        xlsx_src = os.path.join(TK_DIR, "ZeroParades_Translation.xlsx")
        outz.write(xlsx_src, "ZeroParades_Arabic/ZeroParades_Translation.xlsx")

        # 3. Updated v7.3 tools + known_good catalogs
        for fn in tool_files:
            outz.write(os.path.join(HERE, fn), f"ZeroParades_Arabic/tools/{fn}")

        kg_dir = os.path.join(HERE, "known_good")
        for fn in sorted(os.listdir(kg_dir)):
            full = os.path.join(kg_dir, fn)
            if os.path.isfile(full):
                outz.write(full, f"ZeroParades_Arabic/tools/known_good/{fn}")

        # 4. Batch fallbacks
        outz.writestr("ZeroParades_Arabic/INSTALL.bat", INSTALL_BAT_TEMPLATE.format(ver=ver).encode("utf-8"))
        outz.writestr("ZeroParades_Arabic/UNINSTALL.bat", UNINSTALL_BAT.encode("utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default=r"D:\ZeroParades")
    ap.add_argument("--out", default="")
    ap.add_argument("--bg", default=os.path.join(HERE, "installer_bg.jpg"))
    ap.add_argument("--icon", default="")
    ap.add_argument("--runtime-dir", default="")
    args = ap.parse_args()

    game_dir = os.path.abspath(args.game)
    out_exe = args.out or os.path.join(game_dir, "ZeroParades_Arabic_Setup.exe")
    icon_path = args.icon or os.path.join(game_dir, "goggame-1726016440.ico")
    if not os.path.exists(icon_path):
        icon_path = ""

    runtime_dir = args.runtime_dir or (os.path.join(TK_DIR, "runtime") if os.path.isdir(os.path.join(TK_DIR, "runtime")) else "")
    runtime_src = None if runtime_dir else find_runtime_source(game_dir)
    print(f"Runtime source : {runtime_dir or runtime_src}")
    print(f"Background img : {args.bg}")
    print(f"Output Setup   : {out_exe}")

    with tempfile.TemporaryDirectory(prefix="zpar_bld_") as td:
        zip_path = os.path.join(td, "payload.zip")
        tmp_out = out_exe + ".tmp.exe"
        print("[1/2] Packing portable Python + v7.3 payload...")
        build_payload_zip(zip_path, runtime_src_exe=runtime_src, runtime_dir=runtime_dir)
        zip_size = os.path.getsize(zip_path)
        print(f"      payload zipped ({zip_size / (1024 * 1024):.2f} MB)")

        print("[2/2] Compiling clean .NET x64 PE (embedded resource + manifest + AssemblyInfo)...")
        compile_setup(tmp_out, args.bg, zip_path, icon_path)
        os.replace(tmp_out, out_exe)

    print(f"DONE: {out_exe} ({os.path.getsize(out_exe) / (1024 * 1024):.2f} MB)")


if __name__ == "__main__":
    main()
