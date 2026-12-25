#!/usr/bin/env python3
"""restore_original.py - يعيد ملفات اللعبة الأصلية من ArabicPatch_Backup (يُشغَّل من uninstall.bat)."""
import glob, os, shutil, sys
game = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
aa = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa'); bd = os.path.join(aa, 'StandaloneWindows64')
bk = os.path.join(game, 'ArabicPatch_Backup'); fp = os.path.join(bk, 'before_font_port')
if not os.path.isdir(bk): print('لا توجد نسخة احتياطية. استخدم Steam: التحقق من سلامة الملفات.'); sys.exit(1)
n = 0


def put(src, dst):
    global n
    shutil.copyfile(src, dst + '.part'); os.replace(dst + '.part', dst); n += 1; print('استُعيد:', os.path.basename(dst))


done = set()
for p in glob.glob(os.path.join(bk, '*.bundle')):
    put(p, os.path.join(bd, os.path.basename(p))); done.add(os.path.basename(p))
for p in glob.glob(os.path.join(fp, '*.bundle')):          # الخط: الأصل قبل حقن العربية
    bn = os.path.basename(p)
    if bn not in done:
        put(p, os.path.join(bd, bn)); done.add(bn)
ip = os.path.join(bk, 'before_in_place_patch')
for p in glob.glob(os.path.join(ip, '*.bundle')):
    bn = os.path.basename(p)
    if bn not in done:
        put(p, os.path.join(bd, bn)); done.add(bn)
cat = os.path.join(fp, 'catalog.bin')
if not os.path.exists(cat): cat = os.path.join(bk, 'catalog.bin')
if os.path.exists(cat): put(cat, os.path.join(aa, 'catalog.bin'))
else: print('تحذير: لا توجد نسخة من catalog.bin؛ استخدم Steam للتحقق من الملفات.')
for marker in ('patched_sizes.json', 'big_patched.txt'):
    mp = os.path.join(bk, marker)
    if os.path.exists(mp):
        try: os.remove(mp)
        except OSError: pass
print('تمت الاستعادة (%d ملفًا). إن بقيت مشكلة فاستخدم Steam: التحقق من سلامة الملفات.' % n)
