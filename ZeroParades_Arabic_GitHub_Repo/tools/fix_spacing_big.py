#!/usr/bin/env python3
"""
fix_spacing_big.py - patch letter spacing in the three big scene-like bundles of ZERO PARADES (needs 64-bit Python 3 only).
Run from the game folder (next to ZeroParades.exe):  python tools/fix_spacing_big.py [--dry-run] [--strict] [--verify-full]
Also patches the game's FONT STYLE presets (CharacterSpacing), which the game applies to TMP at run time.

  --bundles A.bundle B.bundle   IN-PLACE mode for other bundles (e.g. the font-style bundles): patches the file that is installed RIGHT NOW,
                                keeping everything any earlier patch already changed in it; the pre-patch copy goes to
                                ArabicPatch_Backup\\before_in_place_patch\\

How it stays safe:
  * originals are copied to ArabicPatch_Backup first (copy goes to a .part file, so a half-copied backup is never mistaken for an original)
  * every patched bundle and the new catalog.bin are built in ArabicPatch_Staging and checked BEFORE the game folder is touched
  * the final swap is all-or-nothing: old files are renamed to *.old, new ones moved in, and if anything fails everything is rolled back;
    if the PC dies in the middle, the next run restores the previous state automatically
  * the patch is always built from the backed-up original, so running it again is harmless
Needs about 3 GB free RAM and ~2 GB free disk space on the game drive; takes a few minutes (much faster with:  pip install lz4).
  --dry-run      only report what would be patched, change nothing
  --strict       abort if any file inside a bundle could not be scanned
  --verify-full  after patching, re-read every patched bundle completely and make sure nothing is left to patch (slower)
"""
import argparse, json, os, shutil, struct, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import patch_tmp_spacing as pts
import patch_catalog_crc as pcc
import ufs

BIG = {'47ab2a53d75460116058cb6d4f4cdd4c.bundle': 361854819, '5bcde2c1e3f8e4b3908b5453239f8e12.bundle': 244286486, '71628995d4eb9e2268e73a7b2cd65876.bundle': 337440850}
MB = 1048576
LOG = []


def say(*a):
    s = ' '.join(str(x) for x in a)
    print(s); LOG.append(s)


def die(m):
    say('\nERROR:', m)
    say('Nothing in the game folder was changed by this failed step (or it was rolled back). Fix the problem and run again.')
    sys.exit(1)


def recover(stage, targets):
    """undo an interrupted final swap, drop leftovers"""
    marker = os.path.join(stage, 'COMMIT_IN_PROGRESS')
    if os.path.exists(marker):
        say('A previous run was interrupted during the final swap - restoring the previous state first ...')
        for t in targets:
            if os.path.exists(t + '.old'):
                os.replace(t + '.old', t)
    else:
        for t in targets:
            if os.path.exists(t + '.old'):
                os.remove(t + '.old')
    if os.path.isdir(stage):
        shutil.rmtree(stage, ignore_errors=True)



def _unique_rec(catd, n):
    pat = struct.pack('<I', n)
    hits, i = [], catd.find(pat, 4)
    while i != -1:
        hits.append(i); i = catd.find(pat, i + 1)
    c = [i for i in hits if catd[i - 4:i] != b'\0\0\0\0'] or hits
    if len(c) > 1:
        c = [i for i in c if i % 4 == 0] or c
    return len(c) == 1


def size_ok(path, osize, catd):
    """True if the file has the size this toolkit expects (Steam build), or it is within 4 KB of it and catalog.bin still holds an
    untouched record for it (the catalog lists either the expected size or this exact size) = another store's build (e.g. GOG).
    The bundle parser and the staging checks still validate the file itself before anything is written to the game folder."""
    n = os.path.getsize(path)
    if n == osize:
        return True
    if abs(n - osize) <= 4096 and (_unique_rec(catd, osize) or _unique_rec(catd, n)):
        say(f'  note: size {n} differs from the expected {osize} by {osize - n} bytes - other store build (GOG?), catalog still describes it; continuing.')
        return True
    return False


def ensure_backup(inst, back, osize, name, catd):
    if os.path.exists(back):
        if not size_ok(back, osize, catd):
            die(f'{name}: the file in ArabicPatch_Backup is not the original ({os.path.getsize(back)} bytes, expected {osize}). Delete it and let Steam "verify integrity" restore the original first.')
        return
    if not size_ok(inst, osize, catd):
        die(f'{name}: unexpected size {os.path.getsize(inst)} (expected {osize}) - game version differs or the file was modified. Use Steam "verify integrity" and run again.')
    say(f'  backing up {name}')
    tmp = back + '.part'
    shutil.copyfile(inst, tmp)
    os.replace(tmp, back)


def commit(stage, pairs):
    """all-or-nothing swap of (target, staged) pairs on the same drive"""
    marker = os.path.join(stage, 'COMMIT_IN_PROGRESS')
    open(marker, 'w').write('swap in progress\n')
    moved = []
    try:
        for t, _s in pairs:
            os.replace(t, t + '.old'); moved.append(t)
        for t, s in pairs:
            os.replace(s, t)
    except BaseException as e:
        say(f'\nSwap failed ({e!r}) - rolling back ...')
        for t in moved:
            os.replace(t + '.old', t)
        os.remove(marker)
        raise
    os.remove(marker)
    for t, _s in pairs:
        try: os.remove(t + '.old')
        except OSError: pass


def sync_patch_files(game, names, cat, say):
    """keep the installer copies (ArabicPatch_Files) equal to the game, so install.bat / update_translation.bat can never bring the old spacing or old CRCs back"""
    pf = os.path.join(game, 'ArabicPatch_Files')
    if not os.path.isdir(pf):
        return
    bd = os.path.join(os.path.dirname(cat), 'StandaloneWindows64')
    try:
        for n in names:
            if os.path.exists(os.path.join(pf, n)):
                shutil.copyfile(os.path.join(bd, n), os.path.join(pf, n) + '.part'); os.replace(os.path.join(pf, n) + '.part', os.path.join(pf, n))
                say(f'  ArabicPatch_Files\\{n} updated')
        if os.path.exists(os.path.join(pf, 'catalog.bin')):
            shutil.copyfile(cat, os.path.join(pf, 'catalog.bin') + '.part'); os.replace(os.path.join(pf, 'catalog.bin') + '.part', os.path.join(pf, 'catalog.bin'))
            say('  ArabicPatch_Files\\catalog.bin updated')
    except OSError as e:
        say(f'  (could not update ArabicPatch_Files: {e})')


STATE_NAME = 'patched_sizes.json'


def load_state(bk):
    try:
        return {k: int(v) for k, v in json.load(open(os.path.join(bk, STATE_NAME), encoding='utf8')).items()}
    except (OSError, ValueError):
        return {}


def save_state(bk, state):
    tmp = os.path.join(bk, STATE_NAME + '.part')
    json.dump(state, open(tmp, 'w', encoding='utf8'), indent=1)
    os.replace(tmp, os.path.join(bk, STATE_NAME))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', default='.')
    ap.add_argument('--names', nargs='*', help='testing only: name:original_size ...')
    ap.add_argument('--bundles', nargs='*', help='in-place mode: patch these installed bundles as they are now (see top of file)')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--strict', action='store_true')
    ap.add_argument('--verify-full', action='store_true')
    a = ap.parse_args()
    if sys.maxsize <= 2 ** 32:
        die('this is 32-bit Python - install 64-bit Python 3 (the bundles need several GB of RAM).')
    big = dict(BIG)
    if a.names: big = {n.split(':')[0]: int(n.split(':')[1]) for n in a.names}
    inplace = bool(a.bundles)
    game = os.path.abspath(a.game)
    aa = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa'); bd = os.path.join(aa, 'StandaloneWindows64')
    bk = os.path.join(game, 'ArabicPatch_Backup'); stage = os.path.join(game, 'ArabicPatch_Staging')
    cat = os.path.join(aa, 'catalog.bin')
    if not os.path.exists(os.path.join(game, 'ZeroParades.exe')): die('run this from the game folder (next to ZeroParades.exe)')
    if not os.path.exists(cat): die('missing ' + cat)
    if inplace:
        big = {n: None for n in a.bundles}
    for name in big:
        if not os.path.exists(os.path.join(bd, name)): die('missing ' + os.path.join(bd, name))
    if inplace:
        big = {n: os.path.getsize(os.path.join(bd, n)) for n in big}      # 'original' = what is installed now
        bk_ip = os.path.join(bk, 'before_in_place_patch')
    recover(stage, [os.path.join(bd, n) for n in big] + [cat])
    say('fix_spacing_big v7.1c (tolerates GOG build sizes)')
    say(f'LZ4 decoder: {"native (fast)" if ufs.NATIVE_LZ4 else "pure Python (slow - pip install lz4 makes it much faster)"}')
    free_ram = pts.free_ram_mb()
    if free_ram is not None: say(f'free RAM: {free_ram} MB')
    dry = a.dry_run
    if not dry:
        bdir = bk_ip if inplace else bk
        need = sum(big.values()) + sum(s for n, s in big.items() if not os.path.exists(os.path.join(bdir, n))) + 200 * MB
        free = shutil.disk_usage(game).free
        if free < need: die(f'not enough disk space on the game drive: {free // MB} MB free, about {need // MB} MB needed.')
        os.makedirs(bdir, exist_ok=True); os.makedirs(stage, exist_ok=True)
    catd = bytearray(open(cat, 'rb').read())
    state = load_state(bk)                           # size each bundle had after an earlier run: the catalog still records it even if the file was restored
    patched = []                                   # (name, installed path, staged path, stats)
    report = []
    for i, (name, osize) in enumerate(big.items(), 1):
        inst = os.path.join(bd, name); back = os.path.join(bk, name)
        say(f'[{i}/{len(big)}] {name}' + ('  (in-place)' if inplace else ''))
        if inplace:
            if dry:
                src, out = inst, None
            else:
                ib = os.path.join(bk_ip, name)
                if not os.path.exists(ib):
                    say(f'  saving the current file to before_in_place_patch\\{name}')
                    shutil.copyfile(inst, ib + '.part'); os.replace(ib + '.part', ib)
                src, out = inst, os.path.join(stage, name)
        elif dry:
            src = back if os.path.exists(back) else inst
            if not size_ok(src, osize, catd): die(f'{name}: unexpected size {os.path.getsize(src)} (expected {osize})')
            out = None
        else:
            ensure_backup(inst, back, osize, name, catd)
            src, out = back, os.path.join(stage, name)
        try:
            st = pts.patch_bundle_blocks(src, out, progress=say)
        except pts.BundleError as e:
            die(f'{name}: {e}')
        if st['failed'] and a.strict:
            die(f'{name}: {len(st["failed"])} file(s) inside the bundle could not be scanned (--strict).')
        if st['count'] == 0:
            say('   nothing to patch in this bundle (no positive spacing, no runtime switch, no <cspace> tag) - left unchanged')
            report.append((name, st, 'unchanged')); continue
        if dry:
            report.append((name, st, 'would be patched')); continue
        if a.verify_full:
            say('   verifying the patched bundle completely ...')
            try:
                v = pts.verify_bundle(out, progress=say)
            except pts.BundleError as e:
                die(f'{name}: verification failed: {e}')
            if v['count'] or v['failed']:
                die(f'{name}: verification found {v["count"]} unpatched spot(s) and {len(v["failed"])} unreadable file(s).')
            say('   verification OK: nothing left to patch')
        try:
            cand = [os.path.getsize(inst), osize] + ([os.path.getsize(back)] if os.path.exists(back) else []) + ([state[name]] if name in state else [])   # installed size first, then the stock / backed-up / recorded sizes
            pcc.patch_catalog(catd, cand, os.path.getsize(out))
        except pcc.CatalogError as e:
            die(f'{name}: catalog.bin: {e}')
        patched.append((name, inst, out, st))
        report.append((name, st, 'patched'))
        say(f"   staged ({st['size_out'] // MB} MB)")
    if dry:
        say('\nDRY RUN finished - nothing was written.')
    elif not patched:
        shutil.rmtree(stage, ignore_errors=True)
        say('\nNothing needed patching - the game files were left untouched.')
    else:
        newcat = os.path.join(stage, 'catalog.bin')
        open(newcat, 'wb').write(catd)
        pairs = [(inst, out) for _n, inst, out, _s in patched] + [(cat, newcat)]
        say('\nAll bundles built and checked. Swapping files into the game folder ...')
        try:
            commit(stage, pairs)
        except BaseException as e:
            shutil.rmtree(stage, ignore_errors=True)
            die(f'could not replace the game files ({e!r}). Close the game / antivirus / Steam and run again. Everything was rolled back.')
        shutil.rmtree(stage, ignore_errors=True)
        say('Swap complete.')
        for n, i_, _o, _s in patched:
            state[n] = os.path.getsize(i_)
        save_state(bk, state)
        sync_patch_files(game, [n for n, _i, _o, _s in patched], cat, say)
    say('\n==== summary ====')
    for name, st, what in report:
        say(f"{name}: {what}; {st['size_in'] // MB} MB -> {(st['size_out'] or st['size_in']) // MB} MB; "
            f"{st['floats']} floats, {st['flags']} switches, {st['cspace']} <cspace>; {st['touched']}/{st['blocks']} blocks; "
            f"{len(st['failed'])} unreadable file(s); {int(st['seconds'])}s")
        for n, why in st['failed']: say(f'     unreadable: {n}: {why}')
        if st['mspace']: say(f"     {st['mspace']} <mspace> tag(s) found - not edited (they force monospace and can break joining)")
    if any(st['failed'] for _n, st, _w in report):
        say('WARNING: some files could not be scanned - spacing in them is NOT fixed. Send me the lines above.')
    if not dry:
        if patched:
            open(os.path.join(bk, 'big_patched.txt'), 'w').write('big bundles patched\n')
        open(os.path.join(bk, 'big_patch_log.txt'), 'w', encoding='utf8').write('\n'.join(LOG) + '\n')
        say('\nDONE. Start the game.')


if __name__ == '__main__':
    main()
