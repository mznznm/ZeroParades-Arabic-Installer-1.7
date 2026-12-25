#!/usr/bin/env python3
"""
rebuild_translation.py - edit the Excel, run this, the game gets your Arabic.  (plain Python 3, no extra packages)

Reads Translation/ZeroParades_Translation.xlsx (sheet 'Merged'): column 'Key' (K) = game text id, column 'الترجمة الأساسية (المصلحة)' (I) = Arabic,
rebuilds the localization bundle FROM THE ORIGINAL (ArabicPatch_Backup), fixes the catalog and installs both into the game folder.
Run from the game folder (next to ZeroParades.exe):  python tools/rebuild_translation.py
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import xlsx_min

B1 = 'g5ibkj7vdwf2g67g_assets_all_9eb206f8e0ca7a9202649e6666b53149.bundle'
ORIG_SIZE = 29417910
PAT = re.compile(r'\{\d+\}|</?color[^>]*>')


def die(msg):
    print('\nERROR:', msg)
    sys.exit(1)


def check_only(tj, krows, game):
    import arabic_text
    wcfg = arabic_text.load_wrap_config(os.path.join(HERE, 'wrap_config.json'))
    hind = sum(1 for t in tj.values() if re.search('[\u0660-\u0669\u06f0-\u06f9\u066a-\u066c]', t))
    n = lines = 0
    worst = {}
    aligned = 0
    sample = []
    for m in krows:
        t = tj[m['key']]
        out = arabic_text.prepare_entry(t, wcfg, m['sheet'], m['speaker'], m['key'])
        n += 1
        if out.startswith(wcfg['right_align'].get('open', '<align=right>')): aligned += 1
        for ln in out.replace('<align=right>', '').replace('</align>', '').split('\n'):
            lines += 1
            em = arabic_text.em_width(ln)
            sp = m['speaker'] if m['speaker'] in (wcfg.get('speakers') or {}) else '(others)'
            if em > worst.get(sp, (0, ''))[0]: worst[sp] = (em, m['key'])
        if m['speaker'] == 'narrator' and len(sample) < 3 and len(t) > 90: sample.append((t, out))
    print('rows prepared: %d, lines: %d, right-aligned entries: %d' % (n, lines, aligned))
    print('rows that contained Arabic-Indic/Persian digits (now converted to 0-9): %d' % hind)
    for sp, (em, k) in worst.items(): print('widest line (%s): %.2f em  <- %s' % (sp, em, k))
    path = os.path.join(game, 'Translation', 'check_preview.txt')
    with open(path, 'w', encoding='utf8') as f:
        for t, out in sample: f.write('LOGICAL: ' + t + '\nGAME   :\n' + out + '\n\n')
    print('preview written: ' + path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', default='.')
    ap.add_argument('--xlsx', default=os.path.join('Translation', 'ZeroParades_Translation.xlsx'))
    ap.add_argument('--sheet', default='Merged')
    ap.add_argument('--check', action='store_true', help='only read the Excel and show what the new text would look like (no game files needed, nothing is changed)')
    a = ap.parse_args()
    game = os.path.abspath(a.game)
    os.makedirs(os.path.join(game, 'Translation'), exist_ok=True)   # v7.1c: المجلد قد لا يكون موجودًا (التقارير تُكتب فيه)
    aa = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa')
    inst_bundle = os.path.join(aa, 'StandaloneWindows64', B1)
    inst_cat = os.path.join(aa, 'catalog.bin')
    orig = os.path.join(game, 'ArabicPatch_Backup', B1)
    xlsx = os.path.join(game, a.xlsx)
    if not os.path.exists(xlsx):   # الإكسل بجوار الأداة إن لم يكن في مجلد اللعبة
        for alt in (os.path.join(os.path.dirname(HERE), a.xlsx), os.path.join(os.path.dirname(HERE), os.path.basename(a.xlsx))):
            if os.path.exists(alt): xlsx = alt; break
    if not a.check:
        if not os.path.exists(os.path.join(game, 'ZeroParades.exe')): die('run this from the game folder (next to ZeroParades.exe)')
        if not os.path.exists(orig) and os.path.exists(inst_bundle) and os.path.getsize(inst_bundle) == ORIG_SIZE:   # أول مرة بعد التحديث: احفظ الأصل
            os.makedirs(os.path.dirname(orig), exist_ok=True)
            shutil.copyfile(inst_bundle, orig + '.part'); os.replace(orig + '.part', orig)
            print('حُفظت نسخة احتياطية من حزمة النصوص الأصلية.')
        if not os.path.exists(orig): die('لا توجد نسخة أصلية من حزمة النصوص. نفّذ في Steam: التحقق من سلامة الملفات ثم أعد التشغيل.')
        if os.path.getsize(orig) != ORIG_SIZE: die('the backup bundle is not the original (size %d). Restore the original game file into ArabicPatch_Backup.' % os.path.getsize(orig))
    if not os.path.exists(xlsx): die('Excel file not found: ' + xlsx)

    print('1/4 reading Excel ...')
    rows = xlsx_min.read_sheet(xlsx, a.sheet)
    hdr = rows[0]
    ik = hdr.index('Key') if 'Key' in hdr else None
    if ik is None: die("column 'Key' not found in sheet " + a.sheet)
    it = next((i for i, h in enumerate(hdr) if h.strip().startswith('الترجمة الأساسية')), 8)
    tj, krows, blank, warn = {}, [], 0, []
    for n, r in enumerate(rows[1:], 2):
        r = r + [''] * (max(ik, it) + 1 - len(r))
        key, txt = r[ik].strip(), r[it].strip()
        if not key: continue
        if not txt: blank += 1; continue
        tj[key] = txt
        krows.append({'key': key, 'sheet': r[0] or 'Texts', 'speaker': r[6].strip()})
        en = r[1]
        if sorted(PAT.findall(en)) != sorted(PAT.findall(txt)): warn.append((n, key, en[:60], txt[:60]))
    print('   %d translations, %d blank rows (kept in German), %d rows whose {0}/<color> tags differ from English' % (len(tj), blank, len(warn)))
    rep = os.path.join(game, 'Translation', 'rebuild_report.txt')
    with open(rep, 'w', encoding='utf8') as f:
        f.write('Rows where {n} placeholders or <color> tags differ from the English (check them in Excel):\n')
        for n, k, e, t in warn: f.write(f'row {n} | {k}\n   EN: {e}\n   AR: {t}\n')
    if a.check:
        return check_only(tj, krows, game)
    tmp = tempfile.mkdtemp()
    jp, kp = os.path.join(tmp, 'tr.json'), os.path.join(tmp, 'keys.json')
    json.dump(tj, open(jp, 'w', encoding='utf8'), ensure_ascii=False)
    json.dump({'rows': krows}, open(kp, 'w', encoding='utf8'), ensure_ascii=False)

    print('2/4 building the bundle from the original (about 2 minutes) ...')
    out = os.path.join(tmp, 'out')
    r = subprocess.call([sys.executable, os.path.join(HERE, 'inject_arabic.py'), '--bundle', orig, '--translations-json', jp, '--keys', kp, '--out-dir', out])
    if r != 0: die('bundle build failed (see messages above)')
    nb = os.path.join(out, B1)

    print('3/4 updating catalog ...')
    cands = []
    if os.path.exists(inst_bundle): cands.append(os.path.getsize(inst_bundle))
    cands.append(ORIG_SIZE)
    nc = os.path.join(out, 'catalog.bin')
    ok = False
    for size in dict.fromkeys(cands):
        if subprocess.call([sys.executable, os.path.join(HERE, 'patch_catalog_crc.py'), '--catalog', inst_cat, '--bundle', nb, '--old-size', str(size), '--out', nc]) == 0:
            ok = True; break
    if not ok: die('could not patch catalog.bin (is the game catalog the one from install.bat?)')

    print('4/4 installing ...')
    shutil.copyfile(nb, inst_bundle); shutil.copyfile(nc, inst_cat)
    pf = os.path.join(game, 'ArabicPatch_Files')
    if os.path.isdir(pf): shutil.copyfile(nb, os.path.join(pf, B1)); shutil.copyfile(nc, os.path.join(pf, 'catalog.bin'))
    shutil.rmtree(tmp, ignore_errors=True)
    print('\nDONE. Start the game (German language). Report: ' + rep)


if __name__ == '__main__':
    main()
