# -*- coding: utf-8 -*-
"""Build a clean Nexus Mods ZIP package with zero custom unsigned .exe files.
Uses PowerShell WinForms GUI (tools/launcher.ps1) + official signed Python 3.12 runtime.
"""
import argparse
import os
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TK_DIR = os.path.dirname(HERE)

INSTALL_GUI_BAT = """@echo off
cd /d "%~dp0"
start "" powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%~dp0tools\\launcher.ps1"
exit /b 0
"""

README_TXT = """============================================================
  ZERO PARADES - For Dead Spies | Arabic Localization (v{ver})
  Nexus Mods Clean Package (No Custom Executables)
============================================================

[العربية]
1. فك الضغط عن مجلد ZeroParades_Arabic في أي مكان (أو بجانب اللعبة).
2. شغّل ملف INSTALL_ARABIC.bat لفتح واجهة التثبيت الرسومية.
   (إذا لم تفتح الواجهة لأي سبب، استخدم INSTALL_CLI.bat).
3. يدعم المثبّت نسختي Steam وGOG تلقائيًا مع أخذ نسخة احتياطية قبل التعديل.
4. بعد التثبيت، افتح اللعبة واختر اللغة: German / العربية من الإعدادات.
5. لإزالة التعريب واستعادة الملفات الأصلية، اضغط "إلغاء التعريب" من نفس الواجهة
   أو شغّل UNINSTALL_CLI.bat.

[English]
1. Extract the ZeroParades_Arabic folder anywhere on your PC.
2. Double-click INSTALL_ARABIC.bat to open the graphical installer
   (or use INSTALL_CLI.bat for command-line mode).
3. Both Steam and GOG versions are auto-detected, with automatic backups.
4. In-game, select German (replaced with Arabic).
5. To uninstall and restore original files, use the Uninstall button in the GUI
   or run UNINSTALL_CLI.bat.

Note: This archive contains zero custom .exe binaries — only PowerShell GUI
scripts, open Python source scripts, and the official signed Python runtime.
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
    raise FileNotFoundError("Could not locate portable runtime source in backup or game folder.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default=r"D:\ZeroParades")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    game_dir = os.path.abspath(args.game)
    ver = open(os.path.join(HERE, "VERSION"), "r", encoding="utf-8").read().strip()
    out_zip = args.out or os.path.join(game_dir, f"ZeroParades_Arabic_v{ver}_NexusMods.zip")
    runtime_src = find_runtime_source(game_dir)

    from build_setup_exe import INSTALL_BAT_TEMPLATE, UNINSTALL_BAT

    tool_files = [
        fn for fn in sorted(os.listdir(HERE))
        if os.path.isfile(os.path.join(HERE, fn))
        and (fn.endswith(".py") or fn.endswith(".json") or fn in ("VERSION", "arabic_font.ttf", "installer_bg.jpg"))
        and fn not in ("build_setup_exe.py", "build_nexus_zip.py")
    ]

    launcher_ps1 = os.path.join(HERE, "setup_gui", "launcher.ps1")
    if not os.path.exists(launcher_ps1):
        raise FileNotFoundError("Missing " + launcher_ps1)

    tmp_zip = out_zip + ".tmp"
    with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as outz:
        with zipfile.ZipFile(runtime_src, "r") as rtz:
            for info in rtz.infolist():
                if info.filename.startswith("ZeroParades_Arabic/runtime/") and not info.is_dir():
                    outz.writestr(info.filename, rtz.read(info.filename))

        outz.write(os.path.join(TK_DIR, "ZeroParades_Translation.xlsx"), "ZeroParades_Arabic/ZeroParades_Translation.xlsx")

        for fn in tool_files:
            outz.write(os.path.join(HERE, fn), f"ZeroParades_Arabic/tools/{fn}")

        outz.write(launcher_ps1, "ZeroParades_Arabic/tools/launcher.ps1")

        kg_dir = os.path.join(HERE, "known_good")
        for fn in sorted(os.listdir(kg_dir)):
            full = os.path.join(kg_dir, fn)
            if os.path.isfile(full):
                outz.write(full, f"ZeroParades_Arabic/tools/known_good/{fn}")

        outz.writestr("ZeroParades_Arabic/INSTALL_ARABIC.bat", INSTALL_GUI_BAT.encode("utf-8"))
        outz.writestr("ZeroParades_Arabic/INSTALL_CLI.bat", INSTALL_BAT_TEMPLATE.format(ver=ver).encode("utf-8"))
        outz.writestr("ZeroParades_Arabic/UNINSTALL_CLI.bat", UNINSTALL_BAT.encode("utf-8"))
        outz.writestr("ZeroParades_Arabic/README.txt", README_TXT.format(ver=ver).encode("utf-8"))

    os.replace(tmp_zip, out_zip)
    print(f"DONE: {out_zip} ({os.path.getsize(out_zip) / (1024 * 1024):.2f} MB)")


if __name__ == "__main__":
    main()
