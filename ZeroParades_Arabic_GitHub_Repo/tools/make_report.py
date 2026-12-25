#!/usr/bin/env python3
"""make_report.py - قراءة فقط: يكتب FIX_REPORT.txt (أول كلمة PASS/WARN/FAIL). الاستخدام: make_report.py GAME step=code ..."""
import glob, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
game = os.path.abspath(sys.argv[1]); steps = dict(a.split('=') for a in sys.argv[2:] if '=' in a)
aa = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa'); bk = os.path.join(game, 'ArabicPatch_Backup')
rd = lambda p: (open(p, encoding='utf8', errors='replace').read().strip() if os.path.exists(p) else 'غير موجود')
ver = open(os.path.join(HERE, 'VERSION')).read().strip()
names = {'font': 'الخط العربي', 'translation': 'حقن النصوص', 'spacing_big': 'تباعد الحزم الكبيرة', 'spacing_bundles': 'تباعد الحزم الستة'}
failed = [names.get(k, k) for k, v in steps.items() if v != '0']
ran = [names.get(k, k) for k, v in steps.items() if v == '0']
try:
    r = subprocess.run([sys.executable, os.path.join(HERE, 'port_arabic_font.py'), '--game', game, '--check-only'], capture_output=True, text=True, encoding='utf8', errors='replace')
    fontok = r.returncode == 0
except Exception: fontok = False
try: patched = sorted(json.load(open(os.path.join(bk, 'patched_sizes.json'), encoding='utf8')))
except Exception: patched = []
verdict = 'FAIL' if failed else 'WARN'      # أقصى نتيجة WARN: العرض داخل اللعبة لم يُختبر
L = [verdict, 'ZeroParades Arabic Toolkit v%s - %s' % (ver, time.strftime('%Y-%m-%d %H:%M')),
 '1. إصدار اللعبة: %s | catalog.hash=%s' % (rd(os.path.join(game, 'version.txt')), rd(os.path.join(aa, 'catalog.hash'))),
 '2. الملفات المعدلة: ' + (('، '.join(p[:8] for p in patched) or 'لا شيء مسجّل') + ' | الترجمة: ' + ('نعم' if steps.get('translation') == '0' else 'لا')),
 '3. الملفات المستخرجة: لا تنطبق (الأداة تحقن ولا تستخرج)',
 '4. حقن النصوص: ' + ('نجح' if steps.get('translation') == '0' else 'فشل أو لم يُنفَّذ'),
 '5. تثبيت الخط: ' + ('الخط العربي موجود في 997bd53a' if fontok else 'غير مؤكد/غير موجود'),
 '6. دعم العربية واتصال الحروف: غير مُتحقَّق داخل اللعبة',
 '7. اتجاه RTL: يُنفَّذ بقلب الترتيب البصري في arabic_text؛ غير مُتحقَّق داخل اللعبة',
 '8. الأخطاء والتحذيرات: ' + ('فشلت الخطوات: ' + '، '.join(failed) if failed else 'لا أخطاء في الأوامر؛ نجاح الأوامر لا يعني نجاح العرض'),
 '9. ما لم يُتحقق منه: ظهور العربية صحيحة داخل اللعبة، مفاتيح النصوص الجديدة بعد التحديث (CHECK_TEXT.bat)',
 '9ب. المتجر والكتالوج: ' + ' | '.join(l for l in rd(os.path.join(bk, 'store_check.txt')).splitlines() if l),
 '10. النسخة الاحتياطية والتراجع: ' + ('ArabicPatch_Backup موجودة؛ التراجع بـ uninstall.bat' if os.path.isdir(bk) else 'لا توجد نسخة احتياطية')]
open(os.path.join(game, 'FIX_REPORT.txt'), 'w', encoding='utf8').write('\n'.join(L) + '\n')
print('\nالنتيجة:', verdict, '- التقرير: FIX_REPORT.txt')
