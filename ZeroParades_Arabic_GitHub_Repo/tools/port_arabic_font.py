#!/usr/bin/env python3
"""
port_arabic_font.py (v7) - puts the Arabic-capable LiberationSans font (tools/arabic_font.ttf) into the CURRENT game version.
Why: the game's own LiberationSans has no Arabic letters; the old Arabic patch swapped that one font file inside bundle 997bd53a...
After a game update the old patched bundle must NOT be copied back - this tool rebuilds it from the new original.
Run from the game folder:  python tools/port_arabic_font.py [--check-only]  (v7.1; messages in Arabic, UTF-8)
Safe: backup first, staged build + verification, all-or-nothing swap, running it twice changes nothing.
"""
import argparse, hashlib, json, os, shutil, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bundle_edit as be, ufs, patch_catalog_crc as pcc

NAME = '997bd53a567ef5d457721758bc6bcd16.bundle'
FONT_PID = 2716190411336593533          # Font object "LiberationSans"
TTF_SHA = 'e3864ec702cfca65ecac8a1a4c6da831d2958699d0d0e47bd31370288026ede6'


def die(m):
    print('\nخطأ:', m); print('لم يتغير أي شيء في ملفات اللعبة.'); sys.exit(1)


def font_span(data):
    sv, types, objs, reft = ufs.parse_serialized(data)
    for i, (pid, off, sz, ti) in enumerate(objs):
        if pid == FONT_PID:
            obj = data[off:off + sz]
            s, e = be.find_field_span(types, ti, obj, 'm_FontData')
            if s is None: die('حقل بيانات الخط غير موجود (بنية اللعبة تغيّرت).')
            return i, obj, s, e
    die('خط LiberationSans غير موجود في %s (بنية اللعبة تغيّرت).' % NAME)


def current_ttf(obj, s, e):
    n = struct.unpack_from('<I', obj, s)[0]
    return bytes(obj[s + 4:s + 4 + n])


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--game', default='.'); ap.add_argument('--check-only', action='store_true')
    a = ap.parse_args()
    game = os.path.abspath(a.game)
    aa = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa')
    inst = os.path.join(aa, 'StandaloneWindows64', NAME); cat = os.path.join(aa, 'catalog.bin')
    bk = os.path.join(game, 'ArabicPatch_Backup'); stage = os.path.join(game, 'ArabicPatch_Staging')
    if not os.path.exists(inst) or not os.path.exists(cat): die('شغّل الأداة من مجلد اللعبة بجوار ZeroParades.exe: الحزمة أو catalog.bin غير موجودة.')
    ttf = open(os.path.join(HERE, 'arabic_font.ttf'), 'rb').read()
    if hashlib.sha256(ttf).hexdigest() != TTF_SHA: die('ملف tools/arabic_font.ttf تالف.')
    b = be.read_bundle(inst)
    ni = next((k for k, (n, f, d) in enumerate(b['nodes']) if not n.endswith('.resS')), None)
    data = b['nodes'][ni][2]
    i, obj, s, e = font_span(data)
    if current_ttf(obj, s, e) == ttf:
        print('سليم: الخط العربي مثبّت مسبقًا في', NAME); return 0
    print('الخط العربي غير موجود في', NAME, '(الحجم الحالي %d بايت)' % os.path.getsize(inst))
    if a.check_only: return 2
    size_now = os.path.getsize(inst)
    os.makedirs(bk, exist_ok=True)
    back = os.path.join(bk, 'before_font_port'); os.makedirs(back, exist_ok=True)
    if not os.path.exists(os.path.join(back, NAME)):
        shutil.copyfile(inst, os.path.join(back, NAME) + '.part'); os.replace(os.path.join(back, NAME) + '.part', os.path.join(back, NAME))
        shutil.copyfile(cat, os.path.join(back, 'catalog.bin') + '.part'); os.replace(os.path.join(back, 'catalog.bin') + '.part', os.path.join(back, 'catalog.bin'))
        print('حُفظت نسخة احتياطية في ArabicPatch_Backup\\before_font_port')
    pad = (-len(ttf)) % 4
    newfield = struct.pack('<I', len(ttf)) + ttf + b'\0' * pad
    new_obj = obj[:s] + newfield + obj[e:]
    ndata = be.replace_object(data, i, new_obj)
    nodes = [(n, f, ndata if k == ni else d) for k, (n, f, d) in enumerate(b['nodes'])]
    shutil.rmtree(stage, ignore_errors=True); os.makedirs(stage)
    sb = os.path.join(stage, NAME); newsize = be.write_bundle(sb, b, nodes)
    # verify what was written
    b2 = be.read_bundle(sb); d2 = b2['nodes'][ni][2]; i2, o2, s2, e2 = font_span(d2)
    if current_ttf(o2, s2, e2) != ttf or len(b2['nodes']) != len(b['nodes']): die('فشل التحقق من الحزمة الجديدة.')
    cd = bytearray(open(cat, 'rb').read())
    try: pcc.patch_catalog(cd, [size_now], newsize)
    except pcc.CatalogError as ex: die('الكتالوج: %s' % ex)
    sc = os.path.join(stage, 'catalog.bin'); open(sc, 'wb').write(cd)
    pairs = [(inst, sb), (cat, sc)]; moved = []
    try:
        for t, _ in pairs: os.replace(t, t + '.old'); moved.append(t)
        for t, sfile in pairs: os.replace(sfile, t)
    except BaseException as ex:
        for t in moved: os.replace(t + '.old', t)
        die('فشل الاستبدال وتم التراجع: %r' % ex)
    for t, _ in pairs:
        try: os.remove(t + '.old')
        except OSError: pass
    shutil.rmtree(stage, ignore_errors=True)
    stf = os.path.join(bk, 'patched_sizes.json')
    try: st = json.load(open(stf, encoding='utf8'))
    except (OSError, ValueError): st = {}
    st[NAME] = newsize; json.dump(st, open(stf, 'w', encoding='utf8'), indent=1)
    print('تم: ثُبّت الخط العربي (%d ← %d بايت) وحُدّث الكتالوج.' % (size_now, newsize)); return 0


if __name__ == '__main__':
    sys.exit(main())
