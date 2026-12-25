#!/usr/bin/env python3
"""
diagnose_spacing.py - READ-ONLY report of everything that can still break Arabic letter joining in a Unity/TMP game.
Run from the game folder:  python tools/diagnose_spacing.py [--game .] [--only name1.bundle name2.bundle ...]

For every bundle it counts: positive TMP m_characterSpacing, runtime spacing switches, <cspace> tags, <mspace> tags,
and lists every OTHER serialized field whose name contains 'spacing' (e.g. a per-language spacing table in a ScriptableObject).
It also looks for 'characterSpacing' inside the game code (Managed/*.dll or il2cpp metadata): if it is there, the game may set spacing from code.
"""
import argparse, glob, mmap, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ufs, patch_tmp_spacing as pts

KNOWN = {'m_characterSpacing', 'm_applySpacingFromFontSizeType'}


def other_spacing_fields(data):
    sv, types, objs, reft = ufs.parse_serialized(data)
    found = set()
    for cid, nodes in types:
        if cid == 114 and nodes:
            for n in nodes:
                if 'spacing' in n.name.lower() and n.name not in KNOWN and n.name not in ('m_wordSpacing', 'm_lineSpacing', 'm_paragraphSpacing', 'm_lineSpacingMax'):
                    found.add(n.name)
    return found


def scan_code(game):
    pats = [b'characterSpacing', b'set_characterSpacing', b'applySpacingFromFontSizeType']
    files = glob.glob(os.path.join(game, '*_Data', 'Managed', 'Assembly-CSharp*.dll')) + glob.glob(os.path.join(game, '*_Data', 'il2cpp_data', 'Metadata', 'global-metadata.dat')) + glob.glob(os.path.join(game, 'GameAssembly.dll'))
    if not files:
        print('code: no Assembly-CSharp.dll / global-metadata.dat found'); return
    for f in files:
        with open(f, 'rb') as fh:
            mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
            hit = [p.decode() for p in pats if mm.find(p) != -1 or mm.find(p.decode().encode('utf-16le')) != -1]
            mm.close()
        print(f'code: {os.path.relpath(f, game)}: ' + (', '.join(hit) if hit else 'no spacing-related names') +
              ('   <- the game may set spacing from code: inspect with dnSpy / Il2CppDumper' if hit else ''))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--game', default='.'); ap.add_argument('--only', nargs='*')
    a = ap.parse_args(); game = os.path.abspath(a.game)
    bd = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa', 'StandaloneWindows64')
    files = sorted(glob.glob(os.path.join(bd, '*.bundle')), key=os.path.getsize)
    if a.only: files = [f for f in files if os.path.basename(f) in a.only]
    print(f'{len(files)} bundle(s). LZ4: {"native" if ufs.NATIVE_LZ4 else "pure Python (slow)"}\n')
    tot = {'files': 0}; extra = {}
    for f in files:
        st = pts.new_stats(); fields = set()
        try:
            with open(f, 'rb') as fh:
                mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
                try:
                    L = pts.read_layout(mm); stream, _s, _t = pts._decompress(mm, L, lambda *x: None)
                finally:
                    mm.close()
            for node in L['nodes']:
                st['count'] += len(pts._scan_node(stream, node, st))
                no, ns, nf, name = node
                if not name.endswith(('.resS', '.resource')) and ns >= 64:
                    try: fields |= other_spacing_fields(bytes(stream[no:no + ns]))
                    except Exception: pass
            del stream
        except Exception as e:
            print(f'{os.path.basename(f)}: SKIPPED ({e})'); continue
        if st['count'] or fields or st['mspace'] or st['failed']:
            tot['files'] += 1
            print(f"{os.path.basename(f)} ({os.path.getsize(f) // pts.MB} MB): needs patch: {st['floats']} spacing, {st['flags']} switches, {st['cspace']} cspace"
                  f"{'; mspace ' + str(st['mspace']) if st['mspace'] else ''}{'; UNREADABLE ' + str(len(st['failed'])) if st['failed'] else ''}"
                  f"{'; other spacing fields: ' + ', '.join(sorted(fields)) if fields else ''}")
            for fld in fields: extra.setdefault(fld, []).append(os.path.basename(f))
    print(f'\n{tot["files"]} bundle(s) still need attention.  Patch them with:\n  python tools/patch_tmp_spacing.py --bundles <file> --out-dir spacing_out --catalog <aa>/catalog.bin   (small)   or add --blocks (big)')
    if extra: print('\nField names with "spacing" that this tool does NOT patch (check what they drive):', ', '.join(sorted(extra)))
    print()
    scan_code(game)


if __name__ == '__main__':
    main()
