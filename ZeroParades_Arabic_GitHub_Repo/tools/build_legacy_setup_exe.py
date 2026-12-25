# -*- coding: utf-8 -*-
"""Build standalone graphical legacy installer 'المثبت القديم.exe'
from D:\\ZeroParades\\ZeroParades_Arabic_Installer with embedded resource (Overlay=0),
AssemblyInfo, app.manifest, and custom hero artwork.
"""
import argparse
import os
import subprocess
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CSC = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"


def build_legacy_zip(src_dir, out_zip):
    src_dir = os.path.abspath(src_dir)
    if not os.path.exists(os.path.join(src_dir, "manifest.json")):
        raise FileNotFoundError("Missing manifest.json in " + src_dir)
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for root, _, files in os.walk(src_dir):
            for fn in sorted(files):
                full = os.path.join(root, fn)
                rel = os.path.relpath(full, src_dir).replace("\\", "/")
                z.write(full, "ZeroParades_Arabic_Installer/" + rel)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=r"D:\ZeroParades\ZeroParades_Arabic_Installer")
    ap.add_argument("--out", default=r"D:\ZeroParades\المثبت القديم.exe")
    ap.add_argument("--bg", default=os.path.join(HERE, "installer_bg.jpg"))
    ap.add_argument("--icon", default=r"D:\ZeroParades\goggame-1726016440.ico")
    args = ap.parse_args()

    gui_dir = os.path.join(HERE, "setup_gui")
    cs_path = os.path.join(gui_dir, "LegacySetupGui.cs")
    asm_path = os.path.join(gui_dir, "AssemblyInfo.cs")
    manifest_path = os.path.join(gui_dir, "app.manifest")

    with tempfile.TemporaryDirectory(prefix="zpar_leg_") as td:
        zip_path = os.path.join(td, "legacy_payload.zip")
        tmp_exe = args.out + ".tmp.exe"
        print("[1/2] Packing ZeroParades_Arabic_Installer payload...")
        build_legacy_zip(args.src, zip_path)
        print(f"      payload zipped ({os.path.getsize(zip_path) / (1024 * 1024):.2f} MB)")

        print("[2/2] Compiling المثبت القديم.exe (clean .NET x64 PE)...")
        cmd = [
            CSC,
            "/nologo",
            "/target:winexe",
            "/platform:x64",
            "/optimize+",
            "/utf8output",
            "/out:" + tmp_exe,
            "/resource:" + args.bg + ",ZeroParades.bg.jpg",
            "/resource:" + zip_path + ",ZeroParades.legacy_payload.zip",
            "/r:System.dll",
            "/r:System.Drawing.dll",
            "/r:System.Windows.Forms.dll",
            "/r:" + os.path.join(os.path.dirname(CSC), "System.IO.Compression.dll"),
            "/r:" + os.path.join(os.path.dirname(CSC), "System.IO.Compression.FileSystem.dll"),
        ]
        if os.path.exists(manifest_path):
            cmd.append("/win32manifest:" + manifest_path)
        if args.icon and os.path.exists(args.icon):
            cmd.append("/win32icon:" + args.icon)
        cmd.extend([cs_path, asm_path])

        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"csc.exe failed ({res.returncode}):\n{res.stdout}\n{res.stderr}")
        os.replace(tmp_exe, args.out)

    print(f"DONE: {args.out} ({os.path.getsize(args.out) / (1024 * 1024):.2f} MB)")


if __name__ == "__main__":
    main()
