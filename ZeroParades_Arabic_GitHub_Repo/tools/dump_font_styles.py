#!/usr/bin/env python3
"""
dump_font_styles.py - READ-ONLY. Prints every ScriptableObject/MonoBehaviour that contains a field called CharacterSpacing
(the game's "font style" presets: Micro Font Style, Name Font Style, ...) with ALL its values, per language.
Run from the game folder and send me font_styles_dump.txt:
    python tools/dump_font_styles.py            (checks the 2 bundles that contain CharacterSpacing)
    python tools/dump_font_styles.py --all      (scans every bundle - slower)
"""
import argparse, glob, mmap, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ufs, patch_tmp_spacing as pts
from dump_spacing_tables import fields_of

DEFAULT = ['997bd53a567ef5d457721758bc6bcd16.bundle', 'ff109a53fc7ba40b5238fc7c63d0c4b7.bundle']


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--game', default='.'); ap.add_argument('--bundles', nargs='*'); ap.add_argument('--all', action='store_true')
    ap.add_argument('--out', default='font_styles_dump.txt'); ap.add_argument('--max', type=int, default=9000)
    a = ap.parse_args(); game = os.path.abspath(a.game)
    bd = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa', 'StandaloneWindows64')
    names = a.bundles or ([os.path.basename(p) for p in sorted(glob.glob(os.path.join(bd, '*.bundle')), key=os.path.getsize)] if a.all else DEFAULT)
    lines = []
    def P(*x):
        s = ' '.join(str(i) for i in x); print(s); lines.append(s)
    for bn in names:
        path = os.path.join(bd, bn)
        if not os.path.exists(path): P('missing', bn); continue
        with open(path, 'rb') as fh:
            mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
            try:
                L = pts.read_layout(mm); stream, _s, _t = pts._decompress(mm, L, lambda *x: None)
            except Exception as e:
                P(f'{bn}: skipped ({e})'); mm.close(); continue
            finally:
                try: mm.close()
                except Exception: pass
        found = 0
        for no, ns, nf, name in L['nodes']:
            if name.endswith(('.resS', '.resource')) or ns < 64: continue
            data = bytes(stream[no:no + ns])
            if b'CharacterSpacing' not in data: continue
            try: sv, types, objs, reft = ufs.parse_serialized(data)
            except Exception: continue
            hit = {i for i, (cid, nodes) in enumerate(types) if cid == 114 and nodes and any(n.name == 'CharacterSpacing' for n in nodes)}
            for pid, off, sz, ti in objs:
                if ti not in hit: continue
                if found == 0: P(f'\n===== {bn}')
                found += 1
                try: f = fields_of(types, ti, data[off:off + sz])
                except Exception as e: P(f'-- [{name}] path_id {pid}: cannot parse ({e!r})'); continue
                P(f"\n-- [{name}] path_id {pid}  m_Name={f.get('m_Name')!r}")
                P('   top-level fields:', ', '.join(f'{n.name}:{n.type}' for n in types[ti][1] if n.level == 1))
                for k, v in f.items():
                    if k in ('m_GameObject', 'm_Script', 'm_Enabled'): continue
                    s = repr(v)
                    P(f'   {k} = ' + (s if len(s) <= a.max else s[:a.max] + f' ...(+{len(s) - a.max} chars)'))
        del stream
    open(a.out, 'w', encoding='utf8').write('\n'.join(lines) + '\n')
    print(f'\nWritten {a.out} - send me this file.')


if __name__ == '__main__':
    main()
