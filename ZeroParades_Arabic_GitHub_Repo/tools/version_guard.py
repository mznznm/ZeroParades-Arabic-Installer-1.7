#!/usr/bin/env python3
"""version_guard.py - يكتشف تحديث اللعبة وينقل النسخ الاحتياطية القديمة جانبًا (لا يحذف شيئًا). يُشغَّل من FIX_ALL.bat."""
import glob, os, sys, time
game = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
bk = os.path.join(game, 'ArabicPatch_Backup'); mk = os.path.join(bk, 'game_signature.txt')
aa = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa')


def rd(p):
    try: return open(p, encoding='utf8', errors='replace').read().strip()
    except OSError: return ''


sig = rd(os.path.join(game, 'version.txt')) + '|' + rd(os.path.join(aa, 'catalog.hash'))
cur = [os.path.basename(p) for p in glob.glob(os.path.join(aa, 'StandaloneWindows64', 'g5ibkj7vdwf2g67g_assets_all_*.bundle'))]
stale = False
if os.path.isdir(bk):
    if os.path.exists(mk): stale = rd(mk) != sig
    else:
        old = [os.path.basename(p) for p in glob.glob(os.path.join(bk, 'g5ibkj7vdwf2g67g_assets_all_*.bundle'))]
        stale = bool(old) and bool(cur) and not (set(old) & set(cur))
if stale:
    print('تنبيه: يبدو أن اللعبة حُدّثت منذ آخر تعريب، والنسخ الاحتياطية القديمة تخص الإصدار القديم.')
    print('قبل المتابعة يجب أن تكون قد نفّذت في Steam: خصائص > الملفات المثبتة > التحقق من سلامة الملفات.')
    ans = input('هل نفّذت ذلك؟ اكتب y للمتابعة أو n للإيقاف: ').strip().lower()
    if ans != 'y':
        print('أُوقف التنفيذ ولم يتغير شيء. نفّذ التحقق في Steam ثم أعد التشغيل.'); sys.exit(3)
    new = bk + '_before_update_' + time.strftime('%Y%m%d_%H%M%S')
    os.rename(bk, new); print('نُقلت النسخ القديمة إلى:', os.path.basename(new))
os.makedirs(bk, exist_ok=True)
open(mk, 'w', encoding='utf8').write(sig)
print('فحص الإصدار: تم')
