#!/usr/bin/env python3
"""
find_text.py - READ-ONLY. Finds where a text is stored inside the game's bundles and shows HOW it is stored
(shaped / reversed / with line breaks / where the brackets and numbers sit).
Default: looks for the skill-check line ("Passive Check result ...", "نتيجة الفحص السلبي" ...).
Run from the game folder, then send me find_text_out.txt:
    python tools/find_text.py
    python tools/find_text.py --key "Passive Check" --key "الفحص السلبي"     (your own search words)
    python tools/find_text.py --bundles a.bundle b.bundle                    (only these bundles)
"""
import argparse, glob, mmap, os, re, sys, unicodedata
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ufs, patch_tmp_spacing as pts

DEFAULT_KEYS = ['Passive Check', 'الفحص السلبي', 'مستوى مهارتك']
RUN = re.compile(rb'(?:[\x09\x0a\x0d\x20-\x7e]|[\xd8-\xdb][\x80-\xbf]|\xef[\xad-\xbb][\x80-\xbf]|\xe2[\x80-\x8f][\x80-\xbf]|\xe2\x80[\xa8-\xaf])+')


def norm(s):
    s = unicodedata.normalize('NFKC', s)
    return s.replace('\u0640', '')


def variants(key):
    k = norm(key)
    return {k, k[::-1], ' '.join(w for w in reversed(k.split())), ' '.join(w[::-1] for w in k.split()),
            ' '.join(w[::-1] for w in reversed(k.split()))}


def classify(s, keys):
    n = norm(s)
    out = []
    for key in keys:
        k = norm(key)
        if k in n: out.append(f'contains "{key}" in LOGICAL letter order')
        elif k[::-1] in n: out.append(f'contains "{key}" with the letters REVERSED (visual order)')
        elif ' '.join(w[::-1] for w in k.split()) in n: out.append(f'contains "{key}" with each word reversed')
    return out


def cp(s, width=24):
    return ' '.join(f'{ord(c):04X}' for c in s[:width])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', default='.'); ap.add_argument('--bundles', nargs='*'); ap.add_argument('--key', action='append')
    ap.add_argument('--out', default='find_text_out.txt'); ap.add_argument('--max', type=int, default=60)
    a = ap.parse_args(); game = os.path.abspath(a.game)
    keys = a.key or DEFAULT_KEYS
    bd = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa', 'StandaloneWindows64')
    files = [os.path.join(bd, b) for b in a.bundles] if a.bundles else sorted(glob.glob(os.path.join(bd, '*.bundle')), key=os.path.getsize)
    lines = []
    def P(*x):
        s = ' '.join(str(i) for i in x); print(s); lines.append(s)
    P(f'keys: {keys}'); P(f'{len(files)} bundle(s) - this can take a few minutes')
    hits = 0
    for f in files:
        bn = os.path.basename(f)
        try:
            with open(f, 'rb') as fh:
                mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
                try:
                    L = pts.read_layout(mm); stream, _s, _t = pts._decompress(mm, L, lambda *x: None)
                finally:
                    mm.close()
        except Exception as e:
            P(f'{bn}: skipped ({e})'); continue
        for no, ns, nf, name in L['nodes']:
            if name.endswith(('.resS', '.resource')) or ns < 16: continue
            data = bytes(stream[no:no + ns])
            for m in RUN.finditer(data):
                b = m.group()
                if len(b) < 10: continue
                if b.isascii():
                    try: s = b.decode('ascii')
                    except Exception: continue
                    if not any(k.isascii() and k.lower() in s.lower() for k in keys): continue
                else:
                    try: s = b.decode('utf8')
                    except Exception: continue
                    if not classify(s, [k for k in keys if not k.isascii()]): continue
                hits += 1
                if hits > a.max: continue
                pre = data[m.start() - 4:m.start()]
                plen = int.from_bytes(pre, 'little') if len(pre) == 4 else -1
                P(f'\n--- [{bn}] node {name} offset {m.start()}  (4 bytes before = {plen}, string length {len(b)} -> {"looks like a Unity string" if plen == len(b) else "inside a bigger string/blob"})')
                if not b.isascii():
                    for c in classify(s, [k for k in keys if not k.isascii()]): P('   ' + c)
                P(f'   newlines inside: {s.count(chr(10))}   shaped presentation forms: {sum(1 for c in s if 0xFB50 <= ord(c) <= 0xFEFF)}')
                P('   text: ' + repr(s[:700]) + (' ...' if len(s) > 700 else ''))
                for mm2 in list(re.finditer(r'[\[\]\(\)\{\}<>]|\d|\+', s))[:1]:
                    seg = s[max(0, mm2.start() - 8):mm2.start() + 16]
                    P('   around the first bracket/number: ' + repr(seg) + '   code points: ' + cp(seg, 30))
        del stream
    P(f'\n{hits} hit(s)' + (f' (first {a.max} shown)' if hits > a.max else ''))
    open(a.out, 'w', encoding='utf8').write('\n'.join(lines) + '\n')
    print(f'Written {a.out} - send me this file.')


if __name__ == '__main__':
    main()
