#!/usr/bin/env python3
"""store_check.py - يحدد متجر اللعبة (Steam / GOG) ويتحقق من catalog.bin. قراءة فقط، ولا يوقف FIX_ALL أبدًا.
  --pre   قبل التعريب: يعرض المتجر وتعليمات استعادة الملفات الأصلية المناسبة له.
  --post  بعد التعريب: يتحقق أن كل حزمة في مجلد اللعبة لها سجل بحجمها الفعلي في catalog.bin، ويقارنه بالكتالوج المُختبَر للمتجر.
الاستخدام: store_check.py GAME_FOLDER [--pre|--post]"""
import glob, hashlib, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MAGIC = 0x0de38942


def detect(game):
    if glob.glob(os.path.join(game, 'goggame-*.info')) or os.path.exists(os.path.join(game, 'ZeroParades_Data', 'Plugins', 'x86_64', 'Galaxy64.dll')):
        return 'gog'
    if os.path.exists(os.path.join(game, 'ZeroParades_Data', 'Plugins', 'x86_64', 'steam_api64.dll')):
        return 'steam'
    return 'unknown'


def hits(d, n):
    pat = struct.pack('<I', n); out = []; i = d.find(pat, 4)
    while i != -1:
        out.append(i); i = d.find(pat, i + 1)
    return out


def size_fields(d, sizes):
    """{size: [offsets]} للسجلات التي يسبقها حقل CRC (4 بايت) وتحمل هذا الحجم"""
    return {n: hits(d, n) for n in sizes}


def main():
    game = os.path.abspath(sys.argv[1]); mode = '--post' if '--post' in sys.argv else '--pre'
    store = detect(game); label = {'gog': 'GOG', 'steam': 'Steam', 'unknown': 'غير معروف'}[store]
    if mode == '--pre':
        print('متجر اللعبة: %s' % label)
        fix = {'gog': 'في GOG Galaxy: الإعدادات > إدارة التثبيت > التحقق / إصلاح', 'steam': 'في Steam: خصائص > الملفات المثبتة > التحقق من سلامة الملفات'}.get(store, 'تحقق من سلامة ملفات اللعبة من برنامج المتجر')
        print('لاستعادة الملفات الأصلية بعد أي تحديث: ' + fix)
        return 0
    aa = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa'); cat = os.path.join(aa, 'catalog.bin')
    lines = ['متجر اللعبة: ' + label]
    try:
        d = open(cat, 'rb').read()
        assert len(d) > 8 and struct.unpack_from('<I', d, 0)[0] == MAGIC
    except Exception:
        lines.append('فحص الكتالوج: catalog.bin غير موجود أو غير صالح')
        _save(game, lines); return 0
    bundles = sorted(glob.glob(os.path.join(aa, 'StandaloneWindows64', '*.bundle')))
    missing = []
    for p in bundles:
        if not hits(d, os.path.getsize(p)):
            missing.append(os.path.basename(p)[:12])
    if missing:
        lines.append('تحذير: %d حزمة حجمها الفعلي غير مسجَّل في catalog.bin (قد تفشل اللعبة في تحميلها): %s' % (len(missing), '، '.join(missing[:10])))
    else:
        lines.append('فحص الكتالوج: حجم كل حزمة (%d) مسجَّل في catalog.bin ✓' % len(bundles))
    ref = os.path.join(HERE, 'known_good', 'catalog_%s.bin' % store)
    if os.path.exists(ref):
        r = open(ref, 'rb').read()
        if hashlib.sha256(r).digest() == hashlib.sha256(d).digest():
            lines.append('الكتالوج يطابق الكتالوج المُختبَر لنسخة %s ✓' % label)
        elif len(r) == len(d):
            diff = sum(1 for a, b in zip(r, d) if a != b)
            lines.append('الكتالوج يختلف عن المُختبَر لنسخة %s في %d بايت (طبيعي إذا اختلف إصدار اللعبة أو الحزم)' % (label, diff))
        else:
            lines.append('حجم الكتالوج يختلف عن المُختبَر لنسخة %s (%d بدل %d): إصدار مختلف' % (label, len(d), len(r)))
    for l in lines: print(l)
    _save(game, lines)
    return 0


def _save(game, lines):
    try:
        bk = os.path.join(game, 'ArabicPatch_Backup'); os.makedirs(bk, exist_ok=True)
        open(os.path.join(bk, 'store_check.txt'), 'w', encoding='utf8').write('\n'.join(lines) + '\n')
    except OSError:
        pass


if __name__ == '__main__':
    try: sys.exit(main())
    except Exception as e:
        print('store_check: تعذّر الفحص (%r) - لا يؤثر على التعريب' % (e,)); sys.exit(0)
