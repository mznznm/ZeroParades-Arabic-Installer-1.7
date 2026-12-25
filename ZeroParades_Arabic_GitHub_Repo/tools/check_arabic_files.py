#!/usr/bin/env python3
"""
check_arabic_files.py - makes sure the 6 Arabic-patched font/UI bundles of the ORIGINAL Arabic patch are really installed in the game.
(The 7th, the localization bundle g5ibkj..., is rebuilt by rebuild_translation.py.)
These bundles carry the Arabic glyphs of the fonts. If they are missing (Steam "verify", uninstall.bat, a game update ...) the text is Arabic but every
letter shows as a square - and the spacing/translation fixes cannot help.
If a bundle has the wrong size it is restored from the first good copy found in ArabicPatch_Files, files\\ (original patch) or ArabicPatch_Backup\\before_in_place_patch (saved by the spacing fix); if none exists, you are told what to do.
"""
import argparse, json, os, shutil, sys

EXPECTED = {   # file name -> size of the Arabic-patched file (as shipped in ArabicPatch_Files)
    '42b0e343f2cf20a88ed268c45326b99e.bundle': 5215492,
    '7c1b62aa1547cf298fd1304c258061af.bundle': 68478476,
    '997bd53a567ef5d457721758bc6bcd16.bundle': 13940287,
    'b4eaac691daffe7383c27cded60a02bc.bundle': 28660069,
    'df35f51bd79be446abfacef19d6794a3.bundle': 4148764,
    'ff109a53fc7ba40b5238fc7c63d0c4b7.bundle': 35735444,
}


def patched_sizes(game):
    """sizes the spacing fix (fix_spacing_big.py --bundles ...) recorded for the bundles it patched in place: those files are GOOD too"""
    try:
        return {k: int(v) for k, v in json.load(open(os.path.join(game, 'ArabicPatch_Backup', 'patched_sizes.json'), encoding='utf8')).items()}
    except (OSError, ValueError):
        return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', default='.')
    ap.add_argument('--check-only', action='store_true')
    a = ap.parse_args()
    game = os.path.abspath(a.game)
    bd = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa', 'StandaloneWindows64')
    # places where a good copy of an Arabic-patched bundle may be: the original patch's folders and the copies our in-place fix saved
    sources = [os.path.join(game, 'ArabicPatch_Files'), os.path.join(game, 'files'),
               os.path.join(game, 'ArabicPatch_Backup', 'before_in_place_patch')]
    problems = []
    known = patched_sizes(game)
    for name, size in EXPECTED.items():
        inst = os.path.join(bd, name)
        cur = os.path.getsize(inst) if os.path.exists(inst) else -1
        if cur == size:
            print(f'OK        {name}  ({size:,} bytes)')
            continue
        if cur > 0 and cur == known.get(name):
            print(f'OK        {name}  ({cur:,} bytes, letter-spacing fix applied)')
            continue
        print(f'WRONG     {name}  installed {cur:,} bytes, expected {size:,}')
        good = None
        for d in sources:
            p = os.path.join(d, name)
            have = os.path.getsize(p) if os.path.exists(p) else -1
            print(f'            {os.path.relpath(d, game)}: ' + ('missing' if have < 0 else f'{have:,} bytes' + ('  <- good' if have == size else '')))
            if have == size and good is None:
                good = p
        if good and not a.check_only:
            shutil.copyfile(good, inst + '.part')
            os.replace(inst + '.part', inst)
            print(f'RESTORED  {name}  from {os.path.relpath(os.path.dirname(good), game)}')
        else:
            problems.append(name)
    if problems:
        print('\nERROR: no good copy was found for:')
        for n in problems:
            print('  ', n)
        print('Extract the ArabicPatch_Files folder of the original patch (ArabicPatch_Files.part01.rar ...) next to the game, then run this again.')
        return 1
    print('\nAll Arabic font bundles are in place.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
