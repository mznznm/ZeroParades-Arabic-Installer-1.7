#!/usr/bin/env python3
"""
scan_game_files.py - READ-ONLY. Lists the game folder and searches EVERY file in it (not only the bundles) for the skill-check line,
in the English original and in Arabic (logical order, reversed, shaped, UTF-8 / UTF-16 / \\uXXXX-escaped), to find where the Arabic text really lives.
Run from the game folder and send me scan_game_files_out.txt:
    python tools/scan_game_files.py
    python tools/scan_game_files.py --include-bundles      (also search the 124 bundles again with all the encodings - slower)
"""
import argparse, mmap, os, re, sys, unicodedata

EN = ['Passive Check result is your Skill Level', 'Passive Check result']
AR = ['الفحص السلبي', 'مستوى مهارتك', 'نتيجة الفحص']
MODS = ('bepinex', 'melonloader', 'mods', 'plugins', 'doorstop', 'xunity', 'translation', 'winhttp.dll', 'version.dll', 'dobby', 'unityplayer.dll', 'userlibs')

FORM, ALPHA = {}, {}
for cp in list(range(0xFE70, 0xFEFF)) + list(range(0xFB50, 0xFC00)):
    ch = chr(cp); dec = unicodedata.decomposition(ch)
    m = re.match(r'<(isolated|final|initial|medial)> (\S+)$', dec)
    if m and cp >= 0xFE70:
        FORM.setdefault(chr(int(m.group(2), 16)), {})[m.group(1)] = ch
DUAL = {c for c, f in FORM.items() if 'initial' in f}
RIGHT = {c for c, f in FORM.items() if 'initial' not in f and 'final' in f}


def shape(s):
    out = []
    for i, c in enumerate(s):
        if c not in FORM: out.append(c); continue
        pj = i > 0 and s[i - 1] in DUAL
        nj = i + 1 < len(s) and (s[i + 1] in DUAL or s[i + 1] in RIGHT)
        f = FORM[c]
        k = 'medial' if (pj and nj and c in DUAL) else 'final' if pj else 'initial' if (nj and c in DUAL) else 'isolated'
        out.append(f.get(k) or f.get('isolated') or c)
    return ''.join(out)


def texts(key):
    sh = shape(key)
    base = {'logical': key, 'shaped': sh}
    out = {}
    for n, t in base.items():
        out[n] = t
        out[n + ' reversed'] = t[::-1]
        out[n + ' words-reversed'] = ' '.join(w[::-1] for w in t.split())
    return out


def needles():
    nd = []
    for e in EN:
        nd.append((f'EN "{e}" utf8', e.encode())); nd.append((f'EN "{e}" utf16', e.encode('utf-16le')))
    for key in AR:
        for name, t in texts(key).items():
            nd.append((f'AR "{key}" {name} utf8', t.encode('utf8')))
            nd.append((f'AR "{key}" {name} utf16', t.encode('utf-16le')))
            esc = ''.join(f'\\u{ord(c):04x}' if ord(c) > 127 else c for c in t)
            nd.append((f'AR "{key}" {name} json-escaped', esc.encode()))
            nd.append((f'AR "{key}" {name} json-escaped-upper', esc.upper().replace('\\U', '\\u').encode()))
    seen, out = set(), []
    for n, b in nd:
        if b not in seen: seen.add(b); out.append((n, b))
    return out


def ctx(mm, pos, ln):
    a = max(0, pos - 60); b = min(len(mm), pos + ln + 120)
    raw = bytes(mm[a:b])
    for enc in ('utf-8', 'utf-16le'):
        try: return raw.decode(enc, 'replace')
        except Exception: pass
    return repr(raw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', default='.'); ap.add_argument('--include-bundles', action='store_true'); ap.add_argument('--out', default='scan_game_files_out.txt')
    ap.add_argument('--max-per-file', type=int, default=6); ap.add_argument('--max-total', type=int, default=80)
    a = ap.parse_args(); game = os.path.abspath(a.game)
    lines = []
    def P(*x):
        s = ' '.join(str(i) for i in x); print(s); lines.append(s)
    P('=== game folder:', game)
    skipdir = os.path.join('StreamingAssets', 'aa', 'StandaloneWindows64')
    for dp, dn, fn in os.walk(game):
        rel = os.path.relpath(dp, game); depth = 0 if rel == '.' else rel.count(os.sep) + 1
        if skipdir in rel and not rel.endswith(skipdir):
            dn[:] = []; continue
        if depth > 3: dn[:] = []; continue
        if rel.endswith(skipdir):
            P(f'[{rel}]  {len(fn)} file(s) (not listed)'); dn[:] = []; continue
        flag = '   <-- possible mod / translation folder' if any(m in rel.lower() for m in MODS) else ''
        shown = sorted(fn)[:60]
        P(f'[{rel}]{flag}')
        for f in shown:
            try: sz = os.path.getsize(os.path.join(dp, f))
            except OSError: sz = -1
            P(f'    {f}  ({sz:,} bytes)' + ('   <--' if any(m in f.lower() for m in MODS) else ''))
        if len(fn) > 60: P(f'    ... +{len(fn) - 60} more')
    nd = needles()
    P(f'\n=== searching {len(nd)} patterns in every file')
    total = 0
    for dp, dn, fn in os.walk(game):
        if not a.include_bundles and dp.endswith(skipdir): dn[:] = []; continue
        if os.sep + 'ArabicPatch_' in dp + os.sep: dn[:] = []; continue
        for f in fn:
            p = os.path.join(dp, f)
            try:
                if os.path.getsize(p) < 8: continue
                with open(p, 'rb') as fh:
                    mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
                    try:
                        cnt = 0
                        for name, b in nd:
                            start = 0
                            while cnt < a.max_per_file:
                                pos = mm.find(b, start)
                                if pos < 0: break
                                if total == 0 and cnt == 0: pass
                                P(f'\n--- {os.path.relpath(p, game)} @ {pos}: {name}')
                                P('    ' + repr(ctx(mm, pos, len(b)))[:600])
                                cnt += 1; total += 1; start = pos + len(b)
                            if total >= a.max_total: break
                    finally:
                        mm.close()
            except Exception as e:
                P(f'(could not read {os.path.relpath(p, game)}: {e})')
            if total >= a.max_total: break
        if total >= a.max_total: P('(stopped: reached the maximum number of hits)'); break
    P(f'\n{total} hit(s)')
    open(a.out, 'w', encoding='utf8').write('\n'.join(lines) + '\n')
    print(f'Written {a.out} - send me this file.')


if __name__ == '__main__':
    main()
