#!/usr/bin/env python3
"""
check_fonts.py - READ-ONLY. Lists every TextMeshPro font asset in the game's bundles with its number of ARABIC glyphs, so we can see
where the Arabic letters really live (squares on screen = a font asset without Arabic glyphs).
    python tools/check_fonts.py                 (the 11 bundles that matter)
    python tools/check_fonts.py --all           (every bundle - a few minutes)
    python tools/check_fonts.py --dir ArabicPatch_Files            (another folder, e.g. the files of the original patch)
Send me check_fonts_out.txt.
"""
import argparse, glob, mmap, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ufs, patch_tmp_spacing as pts

DEFAULT = ['g5ibkj7vdwf2g67g_assets_all_9eb206f8e0ca7a9202649e6666b53149.bundle', '997bd53a567ef5d457721758bc6bcd16.bundle', '42b0e343f2cf20a88ed268c45326b99e.bundle',
           'df35f51bd79be446abfacef19d6794a3.bundle', 'b4eaac691daffe7383c27cded60a02bc.bundle', 'ff109a53fc7ba40b5238fc7c63d0c4b7.bundle',
           '7c1b62aa1547cf298fd1304c258061af.bundle', '75429db092795189989d1c242e57b595.bundle', '47ab2a53d75460116058cb6d4f4cdd4c.bundle',
           '5bcde2c1e3f8e4b3908b5453239f8e12.bundle', '71628995d4eb9e2268e73a7b2cd65876.bundle']


def top_fields(types, ti, obj):
    nodes = types[ti][1]
    r = ufs.R(obj); k = 1; out = {}
    while k < len(nodes):
        if nodes[k].level != 1:
            k += 1; continue
        v, k2 = ufs.read_val(r, nodes, k)
        out[nodes[k].name] = v; k = k2
    return out


def count(chars):
    n = {'chars': 0, 'basic': 0, 'forms': 0}
    for c in chars:
        u = c.get('m_Unicode') if isinstance(c, dict) else None
        if not isinstance(u, int): continue
        n['chars'] += 1
        if 0x0600 <= u <= 0x06FF: n['basic'] += 1
        elif 0xFB50 <= u <= 0xFDFF or 0xFE70 <= u <= 0xFEFF: n['forms'] += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', default='.'); ap.add_argument('--dir'); ap.add_argument('--all', action='store_true'); ap.add_argument('--out', default='check_fonts_out.txt')
    a = ap.parse_args(); game = os.path.abspath(a.game)
    d = os.path.abspath(a.dir) if a.dir else os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa', 'StandaloneWindows64')
    names = [os.path.basename(p) for p in sorted(glob.glob(os.path.join(d, '*.bundle')))] if a.all else [n for n in DEFAULT if os.path.exists(os.path.join(d, n))]
    lines = []
    def P(s=''):
        print(s); lines.append(s)
    P(f'folder: {d}'); P()
    for bn in names:
        path = os.path.join(d, bn)
        try:
            with open(path, 'rb') as fh:
                mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
                try:
                    L = pts.read_layout(mm); stream, _s, _t = pts._decompress(mm, L, lambda *x: None)
                finally:
                    mm.close()
        except Exception as e:
            P(f'{bn}: skipped ({e})'); continue
        rows = []
        for no, ns, nf, name in L['nodes']:
            if name.endswith(('.resS', '.resource')) or ns < 64: continue
            data = bytes(stream[no:no + ns])
            try: sv, types, objs, reft = ufs.parse_serialized(data)
            except Exception: continue
            hit = {i for i, (cid, nodes) in enumerate(types) if cid == 114 and nodes and {'m_CharacterTable', 'm_GlyphTable'} <= {n.name for n in nodes}}
            for pid, off, sz, ti in objs:
                if ti not in hit: continue
                try: f = top_fields(types, ti, data[off:off + sz])
                except Exception as e: rows.append((f'<unreadable {e!r}>', {}, 0)); continue
                ct = f.get('m_CharacterTable'); ct = ct.get('Array') if isinstance(ct, dict) else ct
                fb = f.get('m_FallbackFontAssetTable'); fb = fb.get('Array') if isinstance(fb, dict) else fb
                rows.append((f.get('m_Name'), count(ct or []), len(fb or []), f.get('m_AtlasPopulationMode')))
        del stream
        P(f'{bn} ({os.path.getsize(path):,} bytes): {len(rows)} TMP font asset(s)')
        for r in rows:
            if len(r) == 3: P(f'    {r[0]}'); continue
            nm, c, fbn, mode = r
            P(f"    {nm!s:34} glyphs={c['chars']:5}  arabic 06xx={c['basic']:3}  forms FBxx/FExx={c['forms']:3}  fallbacks={fbn}  populationMode={mode}")
    open(a.out, 'w', encoding='utf8').write('\n'.join(lines) + '\n')
    print(f'\nWritten {a.out} - send me this file.')


if __name__ == '__main__':
    main()
