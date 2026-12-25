#!/usr/bin/env python3
"""
dump_spacing_tables.py - READ-ONLY. Prints the game's own runtime spacing tables (the components that have fields like
m_fontSizeSpacing / m_fontSizeSpacingLanguageOverrides / m_applySpacingOverridePerLanguage / m_applySpacingFromFontSizeType),
so we can see which values drive the letter spacing at run time.
Run from the game folder and send me the file spacing_dump.txt:
  python tools/dump_spacing_tables.py
"""
import argparse, glob, mmap, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ufs, patch_tmp_spacing as pts

WANT_ANY = ('m_fontSizeSpacing', 'm_fontSizeSpacingLanguageOverrides', 'm_applySpacingOverridePerLanguage', 'm_applySpacingFromFontSizeType',
            'm_tickerTextsSpacing', 'CharacterSpacing', 'boldSpacing', 'normalSpacingOffset', 'm_IgnoreSpacingAdjustments')
DEFAULT_BUNDLES = ['42b0e343f2cf20a88ed268c45326b99e.bundle', 'b4eaac691daffe7383c27cded60a02bc.bundle',
                   'ff109a53fc7ba40b5238fc7c63d0c4b7.bundle', '7c1b62aa1547cf298fd1304c258061af.bundle', '997bd53a567ef5d457721758bc6bcd16.bundle']


def short(v, n=1500):
    s = repr(v)
    return s if len(s) <= n else s[:n] + f' ...(+{len(s) - n} chars)'


def fields_of(types, ti, obj):
    nodes = types[ti][1]; r = ufs.R(obj); k = 1; out = {}
    while k < len(nodes):
        nd = nodes[k]
        if nd.level != 1:
            k += 1; continue
        v, k2 = ufs.read_val(r, nodes, k)
        out[nd.name] = v; k = k2
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--game', default='.'); ap.add_argument('--bundles', nargs='*'); ap.add_argument('--out', default='spacing_dump.txt')
    a = ap.parse_args(); game = os.path.abspath(a.game)
    bd = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa', 'StandaloneWindows64')
    names = a.bundles or DEFAULT_BUNDLES
    lines = []
    def P(*x):
        s = ' '.join(str(i) for i in x); print(s); lines.append(s)
    for bn in names:
        path = os.path.join(bd, bn)
        if not os.path.exists(path): P('missing', bn); continue
        P(f'\n===== {bn}')
        with open(path, 'rb') as fh:
            mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
            try:
                L = pts.read_layout(mm); stream, _s, _t = pts._decompress(mm, L, lambda *x: None)
            finally:
                mm.close()
        seen = {}
        for no, ns, nf, name in L['nodes']:
            if name.endswith(('.resS', '.resource')) or ns < 64: continue
            data = bytes(stream[no:no + ns])
            try: sv, types, objs, reft = ufs.parse_serialized(data)
            except Exception: continue
            hit = {i for i, (cid, nodes) in enumerate(types) if cid == 114 and nodes and any(n.name in WANT_ANY for n in nodes)}
            for pid, off, sz, ti in objs:
                if ti not in hit: continue
                try: f = fields_of(types, ti, data[off:off + sz])
                except Exception as e: P(f'  [{name}] path_id {pid}: could not parse ({e!r})'); continue
                keys = tuple(sorted(k for k in f))
                sig = (keys, short({k: f[k] for k in f if k in WANT_ANY or 'pacing' in k.lower()}, 4000))
                if sig in seen: seen[sig][0] += 1; continue
                seen[sig] = [1, name, pid, f, types[ti][1]]
        P(f'{len(seen)} distinct component state(s)')
        for (keys, _), (cnt, name, pid, f, nodes) in list(seen.items())[:12]:
            P(f'\n-- x{cnt}  [{name}] path_id {pid}')
            P('   all fields:', ', '.join(f'{n.name}:{n.type}' for n in nodes if n.level == 1))
            for k, v in f.items():
                if k in WANT_ANY or 'pacing' in k.lower() or k in ('m_Name', 'm_Script', 'm_GameObject'):
                    P(f'   {k} = {short(v)}')
        del stream
    open(a.out, 'w', encoding='utf8').write('\n'.join(lines) + '\n')
    print(f'\nWritten {a.out} - send me this file.')


if __name__ == '__main__':
    main()
