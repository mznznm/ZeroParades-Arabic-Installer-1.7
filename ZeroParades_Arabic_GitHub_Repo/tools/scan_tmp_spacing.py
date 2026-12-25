#!/usr/bin/env python3
"""
scan_tmp_spacing.py - READ-ONLY census of TextMeshPro components that have letter spacing (m_characterSpacing != 0).
Arabic letters only stay joined when spacing is 0; tracked labels (skill names etc.) show broken letters.

For every such component it reports: bundle, size, path id, GameObject name + up to 4 parent names, sample text,
spacing, word/line spacing, font size, word wrap, RTL flag, font asset pointer.

Usage: python tools/scan_tmp_spacing.py --dir "<game>/ZeroParades_Data/StreamingAssets/aa/StandaloneWindows64" [--out tmp_spacing_report.json]
"""
import argparse, collections, glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ufs


def scan_file(data):
    sv, types, objs, reft = ufs.parse_serialized(data)
    for c, cn, ns, asm, nodes in reft:
        ufs.REFMAP[(cn, ns, asm)] = nodes
    idx = {pid: (off, sz, ti) for pid, off, sz, ti in objs}
    cache = {}

    def read(pid):
        if pid in cache: return cache[pid]
        if pid not in idx: return None
        off, sz, ti = idx[pid]
        nodes = types[ti][1]
        if not nodes: return None
        try:
            v, _ = ufs.read_val(ufs.R(data[off:off + sz]), nodes, 0)
        except Exception:
            v = None
        cache[pid] = (types[ti][0], v)
        return cache[pid]

    def go_chain(go_pid):
        names = []
        seen = set()
        cur = go_pid
        for _ in range(5):
            r = read(cur)
            if not r or r[0] != 1 or cur in seen: break
            seen.add(cur)
            names.append(r[1].get('m_Name', ''))
            father_go = None
            for comp in (r[1].get('m_Component') or {}).get('Array', []):
                cp = (comp.get('component') or comp).get('m_PathID')
                rc = read(cp)
                if rc and rc[0] in (4, 224):
                    f = rc[1].get('m_Father', {}).get('m_PathID')
                    rf = read(f) if f else None
                    if rf:
                        father_go = rf[1].get('m_GameObject', {}).get('m_PathID')
                    break
            if not father_go: break
            cur = father_go
        return names

    out = []
    tmp_types = {i for i, (cid, nodes) in enumerate(types) if cid == 114 and nodes and {'m_characterSpacing', 'm_text'} <= {n.name for n in nodes}}
    for pid, off, sz, ti in objs:
        if ti not in tmp_types: continue
        r = read(pid)
        if not r or not r[1]: continue
        v = r[1]
        sp = v.get('m_characterSpacing', 0)
        if not sp: continue
        gop = v.get('m_GameObject', {}).get('m_PathID')
        chain = go_chain(gop) if gop else []
        out.append({'path_id': pid, 'go': chain[0] if chain else '', 'parents': chain[1:], 'text': str(v.get('m_text', ''))[:60].replace('\n', ' '),
                    'char_spacing': sp, 'word_spacing': v.get('m_wordSpacing'), 'line_spacing': v.get('m_lineSpacing'),
                    'font_size': v.get('m_fontSize'), 'wrap': v.get('m_enableWordWrapping'), 'rtl': v.get('m_isRightToLeft'),
                    'font_asset': (v.get('m_fontAsset') or {}).get('m_PathID')})
    return out, len(tmp_types), sum(1 for pid, off, sz, ti in objs if ti in tmp_types)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True); ap.add_argument('--out', default='tmp_spacing_report.json')
    a = ap.parse_args()
    paths = sorted(glob.glob(os.path.join(a.dir, '*.bundle')))
    report, errors, total_tmp = {}, {}, 0
    for i, p in enumerate(paths, 1):
        bn = os.path.basename(p)
        try:
            files, *_ = ufs.load_bundle(p)
            found = []
            for name, data in files.items():
                if len(data) < 64 or data[:4] == b'Unit': continue
                try:
                    f, nt, n = scan_file(data)
                except Exception as ex:
                    if 'endian' not in str(ex): errors.setdefault(bn, []).append(str(ex))   # 'endian' = non-serialized node (.resS), harmless
                    continue
                found += f; total_tmp += n
            if found:
                report[bn] = {'size': os.path.getsize(p), 'tracked_components': found}
                print(f'[{i}/{len(paths)}] {bn}: {len(found)} tracked components')
        except Exception as ex:
            errors[bn] = str(ex); print(f'[{i}/{len(paths)}] {bn}: ERROR {ex}')
    spacing = collections.Counter(c['char_spacing'] for b in report.values() for c in b['tracked_components'])
    json.dump({'bundles_scanned': len(paths), 'tmp_components_seen': total_tmp, 'spacing_values': {str(k): v for k, v in spacing.most_common()},
               'bundles': report, 'errors': errors}, open(a.out, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print('TMP components seen:', total_tmp, '| spacing values:', dict(spacing.most_common(8)), '| report ->', a.out)


if __name__ == '__main__':
    main()
