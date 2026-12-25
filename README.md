[README.md](https://github.com/user-attachments/files/36825738/README.md)
# ZERO PARADES — Arabic Localization Installer (v7.3)

Standalone Windows localization installer and open-source patching toolkit for **ZERO PARADES - For Dead Spies** (compatible with both **Steam** and **GOG** builds).

## Overview & Security Transparency

- **GUI Executable (`ZeroParades_Arabic_Setup.exe`)**:
  - Compiled directly with Microsoft's `.NET Framework 4.8` C# compiler (`C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`) from `tools/setup_gui/SetupGui.cs` and `tools/setup_gui/AssemblyInfo.cs`.
  - Uses `tools/setup_gui/app.manifest` (`requestedExecutionLevel level="asInvoker"`, no UAC elevation requested).
  - Embeds `tools/installer_bg.jpg` and the ZIP payload as standard .NET managed resources (`ZeroParades.bg.jpg` and `ZeroParades.payload.zip`) — **no PE overlay, no obfuscation, no packers (UPX/etc.)**.
  - Extracts the runtime to `%LOCALAPPDATA%\ZeroParades_Arabic\` during installation/uninstallation and cleans up afterwards.
  - Only modifies Unity Addressables `.bundle` files and `catalog.bin` inside the user-selected game folder, with full automatic backup (`ArabicPatch_Backup\`) and uninstall/restore support (`tools/restore_original.py`).
- **Script-Only Alternative (`tools/build_nexus_zip.py`)**:
  - Also supports packaging a zero-custom-executable archive using `tools/setup_gui/launcher.ps1` (PowerShell WinForms GUI) + the official Python 3.12 runtime.

---

## Repository Structure

```text
.
├── ZeroParades_Translation.xlsx       # Complete Arabic localization table (73,708 keys)
├── CHANGELOG.txt                      # Version history
├── requirements.txt                   # Only third-party dependency: lz4==4.4.5
└── tools/
    ├── setup_gui/
    │   ├── SetupGui.cs                # .NET 4.8 WinForms single-file installer source
    │   ├── AssemblyInfo.cs            # PE version/product metadata
    │   ├── app.manifest               # Windows 10/11 & asInvoker manifest
    │   └── launcher.ps1               # Alternative PowerShell WinForms GUI
    ├── build_setup_exe.py             # Builds ZeroParades_Arabic_Setup.exe
    ├── build_nexus_zip.py             # Builds executable-free ZIP package
    ├── port_arabic_font.py            # Injects Arabic font (arabic_font.ttf) into bundle
    ├── rebuild_translation.py         # Compiles & injects localized strings into bundle
    ├── fix_spacing_big.py             # Adjusts TMP spacing/kerning tables in bundles
    ├── patch_catalog_crc.py           # Updates Addressables catalog.bin sizes/CRCs
    ├── store_check.py                 # Validates Steam & GOG catalog integrity
    ├── version_guard.py               # Verifies game version & protects backups
    ├── restore_original.py            # Restores original game files on uninstall
    ├── make_report.py                 # Generates FIX_REPORT.txt
    ├── arabic_text.py                 # Arabic shaping & bidi helper for TextMeshPro
    ├── ufs.py / bundle_edit.py        # Self-contained UnityFS / AssetBundle reader-writer
    ├── xlsx_min.py                    # Self-contained XLSX reader
    ├── arabic_font.ttf                # Arabic font asset
    ├── installer_bg.jpg               # Installer hero artwork
    ├── VERSION                        # Current version (7.3)
    └── known_good/                    # Reference Steam/GOG catalog.bin files
```

---

## Build Instructions (Windows 10 / 11)

### Prerequisites
1. **Windows 10 or Windows 11** with **.NET Framework 4.8** (pre-installed; provides `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`).
2. **Python 3.12 (x64)** installed on your build machine, with `lz4`:
   ```powershell
   pip install -r requirements.txt
   ```

### Step 1: Prepare the Portable `runtime/` Directory (Official Python 3.12)
The installer bundles an isolated Python 3.12 runtime so end users do not need Python installed:
1. Download the official **Python 3.12.x Windows x86-64** distribution from `https://www.python.org/downloads/windows/` (or copy your clean Python 3.12 folder) into `./runtime/`.
2. Install `lz4==4.4.5` into `./runtime/Lib/site-packages`:
   ```powershell
   .\runtime\python.exe -m pip install lz4==4.4.5
   ```
   *(Verify no extra executables exist in `runtime/` other than official signed `python.exe` and `pythonw.exe`.)*

### Step 2: Build `ZeroParades_Arabic_Setup.exe`
Run the build script from the repository root:
```powershell
python tools\build_setup_exe.py --runtime-dir runtime --out ZeroParades_Arabic_Setup.exe
```
This script:
1. Zips `runtime/`, `ZeroParades_Translation.xlsx`, `tools/*.py`, `tools/known_good/`, `tools/arabic_font.ttf`, `tools/VERSION`, and batch fallbacks into a temporary `payload.zip`.
2. Invokes `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe` with `/target:winexe /platform:x64 /optimize+`, embedding `tools/installer_bg.jpg` and `payload.zip` as managed resources alongside `tools/setup_gui/app.manifest` and `tools/setup_gui/AssemblyInfo.cs`.

### Step 3: Verify the Built Executable
```powershell
.\ZeroParades_Arabic_Setup.exe --inspect
```
Expected output confirms the embedded resource payload size and ZIP entry count.
