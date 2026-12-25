#!/usr/bin/env python3
"""
extract_dialogue_tree.py - استخراج شجرة الحوارات الكاملة وسياق المتحدث والمخاطَب والقاموس من حزمة اللعبة.

يقرأ حزمة النصوص الأصلية (ArabicPatch_Backup/g5ibkj7vdwf2g67g_assets_all_9eb206f8e0ca7a9202649e6666b53149.bundle)
وملف العمل (ZeroParades_Translation.xlsx)، ويبني شجرة الحوارات الكاملة (1,535 مسارًا / 81,895 بطاقة)
ويستخرج:
  1) Translation/ZeroParades_Dialogue_Tree.xlsx       (شجرة الحوارات الكاملة + فهرس المسارات + الواجهة والكيانات)
  2) Translation/ZeroParades_Glossary_And_Characters.xlsx (جدول الشخصيات الـ 273 + المهارات + القاموس الموحد)
  3) Translation/dialogue_tree_context.json         (قاعدة بيانات سياق الشجرة للاستخدام البرمجي)
  4) Translation/extract_tree_report.txt            (تقرير الفحص والاستخراج)
"""
import argparse
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ufs
import xlsx_min

B1 = 'g5ibkj7vdwf2g67g_assets_all_9eb206f8e0ca7a9202649e6666b53149.bundle'

# تصنيف جنس الشخصيات المؤكد (من بيانات الشخصيات والقرائن الروسية والإسبانية)
VERIFIED_GENDERS = {
    # البطلة والشخصيات المؤنثة المؤكدة
    'herschel': ('أنثى', 'بطلة اللعبة (هيرشل ويلك) — 986 قرينة روسية مؤنثة'),
    'yourhandler': ('أنثى', 'ميليتا — 44 قرينة روسية مؤنثة'),
    'yana': ('أنثى', '50 قرينة روسية مؤنثة'),
    'ultravioleta': ('أنثى', '39 قرينة روسية مؤنثة'),
    'silhouette': ('أنثى', 'المحررة المساعدة — 29 قرينة روسية مؤنثة + Correctora بالإسبانية'),
    'photolady': ('أنثى', 'كونستانز المصوّرة — 33 قرينة روسية مؤنثة'),
    'karolina': ('أنثى', '40 قرينة روسية مؤنثة'),
    'duchess': ('أنثى', 'الدوقة — 33 قرينة روسية مؤنثة'),
    'eszti': ('أنثى', 'إستي نيويتز — 22 قرينة روسية مؤنثة'),
    'haya': ('أنثى', 'رئيسة التحرير — 23 قرينة روسية مؤنثة'),
    'lucia': ('أنثى', 'لوسيا — 4 قرائن روسية مؤنثة'),
    'carmuna': ('أنثى', 'كارمونا — 10 قرائن روسية مؤنثة'),
    'grievingrelation': ('أنثى', 'مالين — 12 قرينة روسية مؤنثة'),
    'playgroundgirl': ('أنثى', '5 قرائن روسية مؤنثة'),
    'uv_cosplayer_2': ('أنثى', '5 قرائن روسية مؤنثة'),
    'metal_stripper': ('أنثى', '5 قرائن روسية مؤنثة'),
    'uv_cosplayer': ('أنثى', '6 قرائن روسية مؤنثة'),
    'nona': ('أنثى', '5 قرائن روسية مؤنثة'),
    'shrinelady': ('أنثى', 'عذراء المزار — 4 قرائن روسية مؤنثة'),
    'swimmingdaughter': ('أنثى', '3 قرائن روسية مؤنثة'),
    'agitatedgoon': ('أنثى', '5 قرائن روسية مؤنثة'),
    'tramdriver': ('أنثى', 'قائدة الترام — قرينتان روسيتان مؤنثتان'),
    'bulletbyyourheart': ('أنثى', 'قرينتان روسيتان مؤنثتان'),
    'gonzawife2': ('أنثى', 'الزوجة الثانية لغونزا'),
    'ghost_carmuna': ('أنثى', 'كارمونا الشابة'),
    'spamcaller': ('أنثى', 'المرأة ذات الصوت الأنفي'),
    'ignatz_cat': ('أنثى', 'قطة (кошка بالروسية / Katze بالألمانية)'),
    'feralboarmatriarch': ('أنثى', 'أم القطيع (matriarch)'),

    # الشخصيات المذكرة المؤكدة
    'holocene': ('مذكر', '80 قرينة روسية مذكرة'),
    'ramse': ('مذكر', 'رمسيس — 35 قرينة روسية مذكرة'),
    'pseudocide': ('مذكر', 'بسودوبود — 53 قرينة روسية مذكرة'),
    'hauzmann': ('مذكر', 'هاوزمان — 33 قرينة روسية مذكرة'),
    'kaleidoscope': ('مذكر', 'المشكال — 42 قرينة روسية مذكرة'),
    'drgonza': ('مذكر', 'الدكتور غونزا — 36 قرينة روسية مذكرة'),
    'ignatz': ('مذكر', 'إغناتس — 30 قرينة روسية مذكرة'),
    'goat_eyes': ('مذكر', '29 قرينة روسية مذكرة'),
    'oskarmetamoto': ('مذكر', 'أوسكار ميتاموتو — 23 قرينة روسية مذكرة'),
    'reno': ('مذكر', 'رينو — 35 قرينة روسية مذكرة'),
    'dante': ('مذكر', 'السجين — 22 قرينة روسية مذكرة'),
    'hundredeyedgolem': ('مذكر', 'تيسورو بوينديا — 22 قرينة روسية مذكرة'),
    'drabe': ('مذكر', 'الدكتور هوغو — 23 قرينة روسية مذكرة'),
    'septimus': ('مذكر', 'سبتيموس — 20 قرينة روسية مذكرة'),
    'bagman': ('مذكر', 'باغمان — 10 قرائن روسية مذكرة'),
    'boatman': ('مذكر', 'رجل القارب — 21 قرينة روسية مذكرة'),
    'petre': ('مذكر', 'بيتري — 8 قرائن روسية مذكرة'),
    'securityguard': ('مذكر', 'الشرطي موريتو — 14 قرينة روسية مذكرة'),
    'renoteltech': ('مذكر', 'فني رينوتل — 26 قرينة روسية مذكرة'),
    'frederick': ('مذكر', 'فريدريك — 13 قرينة روسية مذكرة'),
    'kurt': ('مذكر', 'الشاب المنفعل — 10 قرائن روسية مذكرة'),
    'marco': ('مذكر', 'ماركو — 15 قرينة روسية مذكرة'),
    'playgroundboy': ('مذكر', '5 قرائن روسية مذكرة'),
    'kingoftrade': ('مذكر', 'ملك التجارة — قرينة روسية مذكرة'),
    'party_alley_vendor': ('مذكر', 'بروس — 10 قرائن روسية مذكرة'),
    'third_expat_pilot': ('مذكر', 'بيجون — 8 قرائن روسية مذكرة'),
    'composedgoon': ('مذكر', 'الرجل المتماسك — 15 قرينة روسية مذكرة'),
    'feralpoet': ('مذكر', '3 قرائن روسية مذكرة'),
    'tonio': ('مذكر', 'تونيو — 3 قرائن روسية مذكرة'),
    'phantomengineer': ('مذكر', 'مهندس الخط الشبحي — 17 قرينة روسية مذكرة'),
    'bodydouble': ('مذكر', 'شبيه رييس — قرينتان روسيتان مذكرتان'),
    'somergoon': ('مذكر', '10 قرائن روسية مذكرة'),
    'fatherbycanal': ('مذكر', '3 قرائن روسية مذكرة'),
    'cardio_grandpa': ('مذكر', '9 قرائن روسية مذكرة'),
    'other_expat_pilot': ('مذكر', 'سلافا — قرينة روسية مذكرة'),
    'esztishusband': ('مذكر', 'باسكال زوج إستي — 3 قرائن روسية مذكرة'),
    'pensivegoon': ('مذكر', 'قرينة روسية مذكرة'),
    'moh': ('مذكر', 'عريس الطلب بالبريد — 9 قرائن روسية مذكرة'),
    'prettypaws': ('مذكر', 'قرينة روسية مذكرة'),
    'diego': ('مذكر', 'دييغو النادل'),
    'expat_pilot': ('مذكر', 'جواو الصاخب'),
    'rollerskateboy': ('مذكر', 'الفتى على الزلاجات'),
    'bruno_heartbreak': ('مذكر', 'برونو ليتشوغا'),
    'cleaner': ('مذكر', 'عامل التنظيف (Уборщик)'),
    'ancientpunk': ('مذكر', 'البانك العجوز (Alter Punk)'),
    'party_alley_gm': ('مذكر', 'حارس الزقاق (Гвардеец)'),
    'wholesaledealer': ('مذكر', 'تاجر الجملة (Großhändler)'),
    'ghost_probable': ('مذكر', 'العنصر بروبابل (Operario/Исполнитель)'),

    # جماد / غير عاقل / جماعة
    'mini_controller': ('جماد', 'وعاء احتواء الكيانات'),
    'project_autonomia_recording': ('جماد', 'تسجيل صوتي'),
    'uvfanclub': ('جماعة / غير مؤكد', 'نادي معجبي ألترا'),
    'narrator': ('راوٍ (محايد)', 'الراوي — يخاطب هيرشل'),
}

SKILLS = {
    'presence', 'wits', 'focus', 'senses', 'inspiration', 'affect', 'nerve',
    'recall', 'muscle', 'motivation', 'awareness', 'inference', 'entanglement',
    'vigour', 'coordination'
}
for _sk in SKILLS:
    VERIFIED_GENDERS[_sk] = ('مهارة داخلية (صوت في عقل هيرشل)', 'مهارة/ملكة عقلية — تخاطب هيرشل')

SILENT_CARD_CLASSES = {
    'RtStartCard', 'RtEndCard', 'RtC4HubCard', 'RtC4ForkCard', 'RtC4JumpCard',
    'RtInstructionCard', 'RtMinMaxCounterCard', 'RtUnlockSlotCard', 'RtSleepCard',
    'RtFlowReferenceCard'
}

# القاموس المعتمد المستخلص من تقارير المشروع وسجلات Change_Log_2 وملف المهارات
CORE_GLOSSARY = [
    ('Herschel Wilk', 'هيرشل ويلك', 'شخصية رئيسية', 'البطلة — مؤنث مفرد دائمًا'),
    ('Operant', 'العنصر', 'مصطلح عالم اللعبة', 'أُقرّ توحيدها إلى العنصر/العناصر في Change_Log_2'),
    ('CASCADE', 'شلال', 'مكان / منطقة', 'أُقرّ في Change_Log_2 (بدل كاسكيد)'),
    ('EMTERR', 'إمتر', 'منظمة / كيان', 'أُقرّ في Change_Log_2 (بدل إمتير)'),
    ('HOLOCENE', 'الهولوسين', 'كيان / حقبة', 'أُقرّ في Change_Log_2'),
    ('KALEIDOSCOPE', 'المشكال', 'شخصية / كيان', 'أُقرّ في Change_Log_2 (بدل كاليدوسكوب)'),
    ('PSEUDOPOD', 'بسودوبود', 'شخصية / كيان', 'أُقرّ في Change_Log (بدل سودوبود) — في character_full_name: القدم الكاذبة'),
    ('Luz', 'النور', 'مصطلح عالم اللعبة', 'أُقرّ في Change_Log_2 (بدل لوز/لوزيا)'),
    ('Luzian', 'نوري / نورية / النوريين', 'صفة / انتماء', 'أُقرّ في Change_Log_2 (بدل لوزيان)'),
    ('Renotel', 'رينوتل', 'شركة / مكان', 'أُقرّ في Change_Log_2 (بدل رينوتيل)'),
    ('Quisach', 'كيساتش', 'مكان', 'أُقرّ في Change_Log_2 (بدل كويساخ)'),
    ('Miracle Line', 'خط المعجزة', 'مكان / خط', 'أُقرّ توحيد المعجزات -> المعجزة في Change_Log_2'),
    ('Shrine', 'مزار', 'مكان', 'أُقرّ في Change_Log_2 (بدل ضريح)'),
    ('Grand Lich', 'الليتش الأعظم', 'لقب / كيان', 'أُقرّ في Change_Log'),
    ('Mircea', 'ميرشيا', 'اسم علم', 'أُقرّ في Change_Log_2 (بدل ميرسيا)'),
    ('Ignatz', 'إغناتس', 'شخصية', 'أُقرّ في Change_Log_2 (بدل إغناتز)'),
    ('Bagman', 'باغمان', 'شخصية', 'أُقرّ في Change_Log_2 (بدل باجمان)'),
    ('Maurito', 'موريتو', 'شخصية', 'أُقرّ في Change_Log_2 (بدل ماوريتو)'),
    ('Petre', 'بيتري', 'شخصية', 'أُقرّ في Change_Log_2 (بدل بيتر)'),
    ('Ramses', 'رمسيس', 'شخصية', 'أُقرّ في Change_Log_2'),
    ('Subeditor', 'المحررة المساعدة', 'لقب شخصية', 'شخصية أنثى (silhouette) — تصحيح عن المذكر'),
    ('Passive Check', 'الفحص السلبي', 'آلية لعب', 'من wrap_config وfind_text'),
    ('Active Check / White Check', 'الفحص الأبيض', 'آلية لعب', ''),
    ('Red Check', 'الفحص الأحمر', 'آلية لعب', ''),
    ('Delirium', 'الهذيان', 'مقياس حالة', ''),
    ('Fatigue', 'الإرهاق', 'مقياس حالة', ''),
    ('Anxiety', 'القلق', 'مقياس حالة', ''),
    ('Shadowplay', 'التسلّل في الظلال', 'مهارة (presence)', 'اسم معتمد في 15_Skills_Stats'),
    ('Personalism', 'الشخصانية', 'مهارة (wits)', 'اسم معتمد في 15_Skills_Stats'),
    ('Grey Matter', 'المادة الرمادية', 'مهارة (focus)', 'اسم معتمد في 15_Skills_Stats'),
    ('Sensors', 'الحواس', 'مهارة (senses)', 'اسم معتمد في 15_Skills_Stats'),
    ('Poetics', 'الشعرية', 'مهارة (inspiration)', 'اسم معتمد في 15_Skills_Stats'),
    ('Cold Read', 'القراءة الباردة', 'مهارة (affect)', 'اسم معتمد في 15_Skills_Stats'),
    ('Nerve', 'رباطة الجأش', 'مهارة (nerve)', 'اسم معتمد في 15_Skills_Stats'),
    ('Records', 'المعارف المتراكمة', 'مهارة (recall)', 'اسم معتمد في 15_Skills_Stats'),
    ('Instincts', 'الغرائز', 'مهارة (muscle)', 'اسم معتمد في 15_Skills_Stats'),
    ('Blueprints', 'المخططات', 'مهارة (motivation)', 'اسم معتمد في 15_Skills_Stats'),
    ('Statehood', 'سلطة الدولة', 'مهارة (awareness)', 'اسم معتمد في 15_Skills_Stats'),
    ('Technoflex', 'تطويع التقنية', 'مهارة (inference)', 'اسم معتمد في 15_Skills_Stats'),
    ('Entanglement', 'التشابك', 'مهارة (entanglement)', 'اسم معتمد في 15_Skills_Stats'),
    ('Doppelgäng', 'الشبيه', 'مهارة (vigour)', 'اسم معتمد في 15_Skills_Stats'),
    ('Coordination', 'التناسق الحركي', 'مهارة (coordination)', 'اسم معتمد في 15_Skills_Stats'),
]


def resolve_game_dir(arg_game):
    if arg_game and os.path.exists(os.path.join(arg_game, 'ZeroParades.exe')):
        return os.path.abspath(arg_game)
    candidates = [
        '.',
        os.path.dirname(HERE),
        os.path.dirname(os.path.dirname(HERE)),
    ]
    gp_file = os.path.join(os.path.dirname(HERE), 'game_path.txt')
    if os.path.exists(gp_file):
        candidates.insert(0, open(gp_file, encoding='utf8').read().strip())
    for c in candidates:
        if c and os.path.exists(os.path.join(c, 'ZeroParades.exe')):
            return os.path.abspath(c)
    raise FileNotFoundError('لم يتم العثور على مجلد اللعبة (ZeroParades.exe). مرّر --game PATH')


def resolve_xlsx_path(game, arg_xlsx):
    cands = []
    if arg_xlsx:
        cands.append(arg_xlsx)
    cands.extend([
        os.path.join(os.path.dirname(HERE), 'ZeroParades_Translation.xlsx'),
        os.path.join(game, 'Translation', 'ZeroParades_Translation.xlsx'),
        os.path.join(game, 'ZeroParades_Arabic_Toolkit', 'ZeroParades_Translation.xlsx'),
    ])
    for p in cands:
        if p and os.path.exists(p):
            return os.path.abspath(p)
    raise FileNotFoundError('لم يتم العثور على ZeroParades_Translation.xlsx')


def format_condition(rid, refs, seen=None):
    if rid is None or rid < 0:
        return ''
    if seen is None:
        seen = set()
    if rid in seen:
        return '...'
    seen = seen | {rid}
    item = refs.get(rid)
    if not item or not isinstance(item.get('data'), dict):
        return ''
    cls = item['type']['class']
    d = item['data']
    if cls == 'RtStructuredConditionHook':
        hc = d.get('m_hookCall', {})
        hname = hc.get('m_hookName', '')
        args = []
        for a in hc.get('m_args', {}).get('Array', []):
            aro = refs.get(a['rid'])
            if aro and isinstance(aro.get('data'), dict):
                val = aro['data'].get('m_value', '')
                if val != '':
                    args.append(str(val))
        return f"{hname}({', '.join(args)})" if args else hname
    if cls == 'RtStructuredConditionFlag':
        return f"Flag({d.get('m_flagName', '')})"
    if cls == 'RtStructuredConditionLogicalAND':
        parts = [format_condition(c['rid'], refs, seen) for c in d.get('m_children', {}).get('Array', [])]
        parts = [p for p in parts if p]
        return '(' + ' AND '.join(parts) + ')' if len(parts) > 1 else (parts[0] if parts else '')
    if cls == 'RtStructuredConditionLogicalOR':
        parts = [format_condition(c['rid'], refs, seen) for c in d.get('m_children', {}).get('Array', [])]
        parts = [p for p in parts if p]
        return '(' + ' OR '.join(parts) + ')' if len(parts) > 1 else (parts[0] if parts else '')
    if cls == 'RtStructuredConditionLogicalNOT':
        parts = [format_condition(c['rid'], refs, seen) for c in d.get('m_children', {}).get('Array', [])]
        parts = [p for p in parts if p]
        return 'NOT ' + parts[0] if parts else ''
    return cls


def detect_ru_2nd_gender(ru_text):
    if not ru_text:
        return ''
    if re.search(r'\bты\s+(?:не\s+|бы\s+|уже\s+|сама\s+)?[а-яё]+ла(?:сь)?\b', ru_text, re.I):
        return 'F'
    if re.search(r'\bты\s+(?:не\s+|бы\s+|уже\s+|сам\s+)?[а-яё]+л(?:ся)?\b', ru_text, re.I):
        return 'M'
    if re.search(r'\bвы\s+(?:не\s+|бы\s+|уже\s+)?[а-яё]+ли(?:сь)?\b', ru_text):
        return 'P'
    return ''


def detect_es_2nd_gender(es_text):
    if not es_text:
        return ''
    if re.search(r'\b(?:tú|estás|eres|pareces|sigues|quedas)\s+(?:muy\s+|tan\s+)?[a-záéíóúñ]+a\b', es_text, re.I):
        return 'F'
    if re.search(r'\b(?:tú|estás|eres|pareces|sigues|quedas)\s+(?:muy\s+|tan\s+)?[a-záéíóúñ]+o\b', es_text, re.I):
        return 'M'
    return ''


def detect_ru_1st_gender(ru_text):
    if not ru_text:
        return ''
    if re.search(r'\bя\s+(?:не\s+|бы\s+|уже\s+|сама\s+)?[а-яё]+ла(?:сь)?\b', ru_text, re.I):
        return 'F'
    if re.search(r'\bя\s+(?:не\s+|бы\s+|уже\s+|сам\s+)?[а-яё]+л(?:ся)?\b', ru_text, re.I):
        return 'M'
    if re.search(r'\bмы\s+[а-яё]+ли(?:сь)?\b', ru_text, re.I):
        return 'P'
    return ''


def strip_rich(s, limit=70):
    s = re.sub(r'<[^>]+>', '', s or '').replace('\n', ' ').strip()
    return (s[:limit] + '…') if len(s) > limit else s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', default=None)
    ap.add_argument('--xlsx', default=None)
    ap.add_argument('--out-dir', default=None)
    args = ap.parse_args()

    t0 = time.time()
    game = resolve_game_dir(args.game)
    xlsx_path = resolve_xlsx_path(game, args.xlsx)
    out_dir = os.path.abspath(args.out_dir or os.path.join(game, 'Translation'))
    os.makedirs(out_dir, exist_ok=True)

    bpath = os.path.join(game, 'ArabicPatch_Backup', B1)
    if not os.path.exists(bpath):
        bpath = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa', 'StandaloneWindows64', B1)
    if not os.path.exists(bpath):
        raise FileNotFoundError('لم يتم العثور على حزمة النصوص: ' + bpath)

    print(f'[1/5] قراءة الحزمة الأصلية: {os.path.basename(bpath)} ...')
    files, nodes, blocks, flags_b, ver_b = ufs.load_bundle(bpath)
    cab = list(files)[0]
    data = files[cab]
    sv, types, objs, reft = ufs.parse_serialized(data)
    ufs.REFMAP = {(cn, ns, asm): nds for cid, cn, ns, asm, nds in reft}

    # 1) قراءة جداول اللغات المرجعية
    loc_tables = {}
    for i, (pid, off, sz, ti) in enumerate(objs):
        cid, tn = types[ti]
        if cid == 114 and tn and any(n.name == 'm_languageCode' for n in tn):
            v, _ = ufs.read_val(ufs.R(data[off:off + sz]), tn, 0)
            loc_tables[v['m_Name']] = dict(zip(v['m_data']['m_keys']['Array'], v['m_data']['m_values']['Array']))
    de_map = loc_tables.get('deLocalizationTable', {})
    es_map = loc_tables.get('es_mxLocalizationTable', {})
    ru_map = loc_tables.get('ruLocalizationTable', {})

    # 2) قراءة ملف الإكسل الحالي
    print(f'[2/5] قراءة ملف الترجمة الحالي: {os.path.basename(xlsx_path)} ...')
    xl_rows = xlsx_min.read_sheet(xlsx_path, 'Merged')
    xl_by_key = {}
    for idx, r in enumerate(xl_rows[1:], 2):
        r = r + [''] * (14 - len(r))
        k = r[10].strip()
        if not k:
            continue
        xl_by_key[k] = {
            'row_idx': idx,
            'sheet': r[0].strip(),
            'en': r[1].strip(),
            'clean': r[2].strip(),
            'ar_from_de': r[3].strip(),
            'ar_from_en': r[4].strip(),
            'de': r[5].strip(),
            'speaker': r[6].strip(),
            'speaker_name': r[7].strip(),
            'ar': r[8].strip(),
            'rules': r[9].strip(),
            'match_type': r[11].strip(),
            'es': r[13].strip(),
        }

    # 3) استخراج قاعدة البيانات (Obj 71) وكل البطاقات
    print('[3/5] تفكيك قاعدة الحوارات والكيانات والبطاقات (81,895 بطاقة) ...')
    pid71, off71, sz71, ti71 = objs[71]
    v71, _ = ufs.read_val(ufs.R(data[off71:off71 + sz71]), types[ti71][1], 0)
    refs71 = {item['rid']: item for item in v71['references']['RefIds']['Array']}

    flow_to_chunk = dict(zip(v71['m_flowToChunkId']['m_keys']['Array'], v71['m_flowToChunkId']['m_values']['Array']))
    flows = {}
    for fk, fref in zip(v71['m_flows']['m_keys']['Array'], v71['m_flows']['m_values']['Array']):
        fro = refs71.get(fref['rid'])
        if not fro or not isinstance(fro.get('data'), dict):
            continue
        fd = fro['data']
        flows[fk] = {
            'id': fd.get('m_id', fk),
            'label': fd.get('m_label', fk),
            'flowType': fd.get('m_flowType', ''),
            'startCardId': fd.get('m_startCardId', ''),
            'altStartCardIds': fd.get('m_alternativeStartCardIds', {}).get('Array', []),
            'chunkId': flow_to_chunk.get(fk, ''),
            'skillReq': fd.get('m_skillRequirement', ''),
        }

    # الكيانات والنصوص المرتبطة بها
    entities = {}
    entity_en_keys = {}
    characters = {}
    for ek, eref in zip(v71['m_entities']['m_keys']['Array'], v71['m_entities']['m_values']['Array']):
        ero = refs71.get(eref['rid'])
        if not ero or not isinstance(ero.get('data'), dict):
            continue
        ec = ero['type']['class']
        ed = ero['data']
        entities[ek] = {'class': ec, 'fullName': ed.get('m_fullName', ''), 'description': ed.get('m_description', '')}

        if ec == 'RtC4CharacterEntity':
            characters[ek] = {
                'id': ek,
                'fullName': ed.get('m_fullName', ''),
                'description': ed.get('m_description', ''),
                'collection': ed.get('m_entityCollection', ''),
            }
            if ed.get('m_fullName'):
                entity_en_keys[f'{ek}/character_full_name'] = ed['m_fullName']
            if ed.get('m_description'):
                entity_en_keys[f'{ek}/character_description'] = ed['m_description']
            for idx, alt in enumerate(ed.get('m_alternativeNames', {}).get('Array', [])):
                if alt:
                    entity_en_keys[f'{ek}/alternativeNames_{idx}'] = alt
        elif ec == 'RtTaskEntity':
            if ed.get('m_fullName'): entity_en_keys[f'{ek}/character_full_name'] = ed['m_fullName']
            if ed.get('m_description'): entity_en_keys[f'{ek}/description'] = ed['m_description']
            if ed.get('m_alternativeName'): entity_en_keys[f'{ek}/task_alternative_name'] = ed['m_alternativeName']
            if ed.get('m_alternativeDescription'): entity_en_keys[f'{ek}/task_alternative_description'] = ed['m_alternativeDescription']
        elif ec in ('RtStatusEffectEntity', 'RtDissonanceStatusEffectEntity'):
            if ed.get('m_fullName'): entity_en_keys[f'{ek}/character_full_name'] = ed['m_fullName']
            if ed.get('m_description'): entity_en_keys[f'{ek}/description'] = ed['m_description']
            if ed.get('m_source'): entity_en_keys[f'{ek}/source'] = ed['m_source']
            cl = ed.get('m_counterListener') or {}
            if isinstance(cl, dict) and cl.get('Description'):
                entity_en_keys[f'{ek}.counter_listener/description'] = cl['Description']
        elif ec == 'RtThoughtEntity':
            if ed.get('m_fullName'): entity_en_keys[f'{ek}/character_full_name'] = ed['m_fullName']
            if ed.get('m_description'): entity_en_keys[f'{ek}/description'] = ed['m_description']
            if ed.get('m_uniqueEffectsDescription'): entity_en_keys[f'{ek}/uniqueEffectsDescription'] = ed['m_uniqueEffectsDescription']
            if ed.get('m_dissonanceTriggerDescription'): entity_en_keys[f'{ek}/dissonanceTriggerDescription'] = ed['m_dissonanceTriggerDescription']
            if ed.get('m_suppressedStateDescription'): entity_en_keys[f'{ek}/suppressedStateDescription'] = ed['m_suppressedStateDescription']
            if ed.get('m_reinforcedStateDescription'): entity_en_keys[f'{ek}/reinforcedStateDescription'] = ed['m_reinforcedStateDescription']
        elif ec == 'RtItemEntity':
            if ed.get('m_fullName'): entity_en_keys[f'{ek}/character_full_name'] = ed['m_fullName']
            if ed.get('m_description'): entity_en_keys[f'{ek}/fullDescription'] = ed['m_description']
            if ed.get('m_shortDescription'): entity_en_keys[f'{ek}/shortDescription'] = ed['m_shortDescription']
        elif ec == 'RtSkillEntity':
            if ed.get('m_fullName'): entity_en_keys[f'{ek}/character_full_name'] = ed['m_fullName']
            if ed.get('m_description'): entity_en_keys[f'{ek}/description'] = ed['m_description']
            if ed.get('m_shortDescription'): entity_en_keys[f'{ek}/short_description'] = ed['m_shortDescription']
        elif ec == 'RtLocalizationTableEntity':
            entries = ed.get('m_entries') or {}
            for lk, lv in zip(entries.get('m_keys', {}).get('Array', []), entries.get('m_values', {}).get('Array', [])):
                if isinstance(lv, dict):
                    entity_en_keys[f'{ek}/{lk}'] = lv.get('text', '') or lv.get('m_value', '') or str(lv)
                else:
                    entity_en_keys[f'{ek}/{lk}'] = lv
        else:
            if ed.get('m_fullName'): entity_en_keys[f'{ek}/character_full_name'] = ed['m_fullName']
            if ed.get('m_description'): entity_en_keys[f'{ek}/description'] = ed['m_description']

    # قراءة كل البطاقات من Obj 71 ومن جميع الـ Chunks
    cards = {}           # (flowId, cardId) -> card dict
    cards_by_id = {}     # cardId -> card dict
    flow_cards = defaultdict(list)

    def ingest_refs(refs):
        for item in refs.values():
            cls = item['type']['class']
            if not cls.endswith('Card') or not isinstance(item.get('data'), dict):
                continue
            d = item['data']
            cid_str = d.get('m_cardId', '')
            fid_str = d.get('m_flowId', '')
            if not cid_str:
                continue

            cd = d.get('m_cardData', {})
            props = {}
            for pk, pv in zip(cd.get('m_keys', {}).get('Array', []), cd.get('m_values', {}).get('Array', [])):
                pro = refs.get(pv['rid'])
                if pro and isinstance(pro.get('data'), dict):
                    props[pk] = pro

            spk = ''
            if 'character_short_name' in props:
                spk = props['character_short_name']['data'].get('m_value', '')

            texts = {}  # suffix -> en_text
            conds = []

            if cls in ('RtWhiteCheckCard', 'RtRedCheckCard'):
                sk = d.get('m_skillID', '')
                th = d.get('m_threshold', 0)
                if sk:
                    conds.append(f"[{cls[2:-4]}: {sk} >= {th}]")
            elif cls in ('RtPassiveCard', 'RtAntiPassiveCard'):
                th = d.get('m_threshold', 0)
                if th:
                    conds.append(f"[{cls[2:-4]} >= {th}]")

            for pk, pro in props.items():
                pc = pro['type']['class']
                pd = pro['data']
                if pc in ('RtStringPropertyData', 'RtWritableStringPropertyData') and pk != 'character_short_name':
                    texts[pk] = pd.get('m_value', '')
                elif pc == 'RtStructuredConditionPropertyData':
                    cs = format_condition(pd.get('m_condition', {}).get('rid'), refs)
                    if cs:
                        conds.append(f"{pk}: {cs}")
                elif pc == 'RtHookArrayPropertyData' and pk == 'modifier':
                    for idx, elem in enumerate(pd.get('m_array', {}).get('Array', [])):
                        ero = refs.get(elem['rid'])
                        if ero and ero['type']['class'] == 'RtPropertyGroupData' and isinstance(ero.get('data'), dict):
                            for cprop in ero['data'].get('m_childProperties', {}).get('Array', []):
                                cro = refs.get(cprop['rid'])
                                if cro and isinstance(cro.get('data'), dict) and cro['data'].get('m_name') == 'explanation':
                                    texts[f'modifier[{idx}]/explanation'] = cro['data'].get('m_value', '')

            for pin in d.get('m_inputPins', {}).get('Array', []):
                crid = (pin.get('m_condition') or {}).get('rid', -2)
                cs = format_condition(crid, refs)
                if cs:
                    conds.append(f"inPin: {cs}")

            children = []
            for ch in d.get('m_children', {}).get('Array', []):
                edge = refs.get(ch['rid'])
                if not edge or not isinstance(edge.get('data'), dict):
                    continue
                pin_idx = edge['data'].get('m_outputPinIndex', 0)
                for ref in edge['data'].get('m_cardsReferences', {}).get('Array', []):
                    children.append((ref.get('m_flowId', fid_str), ref.get('m_cardId', ''), pin_idx))

            node = {
                'cardId': cid_str,
                'flowId': fid_str,
                'class': cls,
                'cardType': d.get('m_cardType', ''),
                'speaker': spk,
                'texts': texts,
                'conds': conds,
                'children': children,
                'parents': [],
                'treeOrder': 0,
                'depth': 0,
            }
            uid = (fid_str, cid_str)
            if uid not in cards or texts:
                cards[uid] = node
                cards_by_id[cid_str] = node
                flow_cards[fid_str].append(uid)

    ingest_refs(refs71)
    for i, (pid, off, sz, ti) in enumerate(objs):
        if i == 71:
            continue
        cid, tn = types[ti]
        if cid == 114 and tn and any(n.name == 'm_cards' for n in tn):
            v, _ = ufs.read_val(ufs.R(data[off:off + sz]), tn, 0)
            ingest_refs({item['rid']: item for item in v['references']['RefIds']['Array']})

    # بناء روابط الآباء (Parents)
    for uid, node in cards.items():
        for cfid, ccid, _ in node['children']:
            target = (cfid, ccid)
            if target in cards:
                cards[target]['parents'].append(uid)
            elif ccid in cards_by_id:
                cards_by_id[ccid]['parents'].append(uid)

    # 4) الاجتياز الشجري (Iterative DFS) لكل مسار (Flow) وحساب السياق
    print('[4/5] بناء شجرة الحوارات وحساب السابق واللاحق والمخاطَب والنوع ...')
    flow_dominant_npc = {}
    for fid, uids in flow_cards.items():
        npc_counts = Counter()
        for uid in uids:
            spk = cards[uid]['speaker']
            if spk and spk not in ('herschel', 'narrator') and spk not in SKILLS:
                npc_counts[spk] += 1
        flow_dominant_npc[fid] = npc_counts.most_common(1)[0][0] if npc_counts else ''

        finfo = flows.get(fid, {})
        starts = []
        if finfo.get('startCardId'):
            starts.append((fid, finfo['startCardId']))
        for ac in finfo.get('altStartCardIds', []):
            starts.append((fid, ac))

        visited = set()
        order = 0

        def dfs_from(start_uid):
            nonlocal order
            if start_uid not in cards or start_uid in visited:
                return
            stack = [(start_uid, 0)]
            while stack:
                cur, dep = stack.pop()
                if cur in visited or cur not in cards:
                    continue
                visited.add(cur)
                order += 1
                cards[cur]['treeOrder'] = order
                cards[cur]['depth'] = dep
                # دفع الأبناء بترتيب عكسي ليُعالج الأول أولًا
                ch_list = cards[cur]['children']
                for cfid, ccid, _ in reversed(ch_list):
                    nxt = (cfid, ccid)
                    if nxt in cards and nxt not in visited and cfid == fid:
                        stack.append((nxt, dep + 1))

        for s in starts:
            dfs_from(s)
        for uid in uids:
            if uid not in visited:
                dfs_from(uid)

    def is_spoken(node):
        return bool(node['texts']) and ('dialog_lines' in node['texts'] or any(k.startswith('alternative') for k in node['texts']))

    def nearest_spoken(start_uid, direction='prev', max_nodes=3):
        """المشي عبر العقد الصامتة للعثور على أقرب بطاقات منطوقة سابقة أو لاحقة"""
        res = []
        seen = {start_uid}
        q = []
        start_node = cards.get(start_uid)
        if not start_node:
            return res
        if direction == 'prev':
            for p in start_node['parents']:
                q.append((p, 1))
        else:
            for cfid, ccid, _ in start_node['children']:
                tgt = (cfid, ccid) if (cfid, ccid) in cards else None
                if tgt:
                    q.append((tgt, 1))
        while q and len(res) < max_nodes:
            cur, dist = q.pop(0)
            if cur in seen or dist > 12 or cur not in cards:
                continue
            seen.add(cur)
            nd = cards[cur]
            if is_spoken(nd):
                res.append(nd)
                continue
            # بطاقة توجيه صامتة: تابع العبور
            if direction == 'prev':
                for p in nd['parents']:
                    if p not in seen:
                        q.append((p, dist + 1))
            else:
                for cfid, ccid, _ in nd['children']:
                    tgt = (cfid, ccid) if (cfid, ccid) in cards else None
                    if tgt and tgt not in seen:
                        q.append((tgt, dist + 1))
        return res

    # حساب إحصاءات المتحدثين وجنس كل سطر في الحزمة
    char_lines = Counter()
    char_ru_1st = defaultdict(Counter)
    for uid, nd in cards.items():
        spk = nd['speaker']
        if spk:
            char_lines[spk] += 1
            ru_txt = ru_map.get(f"{nd['cardId']}/dialog_lines", '')
            g1 = detect_ru_1st_gender(ru_txt)
            if g1:
                char_ru_1st[spk][g1] += 1

    def speaker_gender_of(spk):
        if spk in VERIFIED_GENDERS:
            return VERIFIED_GENDERS[spk][0]
        votes = char_ru_1st.get(spk)
        if votes:
            if votes.get('F', 0) > votes.get('M', 0) * 2 and votes.get('F', 0) >= 1:
                return 'أنثى'
            if votes.get('M', 0) > votes.get('F', 0) * 2 and votes.get('M', 0) >= 1:
                return 'مذكر'
        return 'غير مؤكد'

    def resolve_addressee(nd, prev_nodes, next_nodes, ru_txt, es_txt):
        spk = nd['speaker']
        ru2 = detect_ru_2nd_gender(ru_txt)
        es2 = detect_es_2nd_gender(es_txt)
        if spk == 'narrator' or spk in SKILLS:
            if ru2 == 'P':
                return 'هيرشل (أو جمع في السياق)', 'أنثى / جمع'
            return 'herschel (هيرشل)', 'أنثى'
        if spk and spk != 'herschel':
            # NPC يتحدث: هل يخاطب هيرشل أم NPC آخر؟
            adj_spks = [p['speaker'] for p in prev_nodes + next_nodes if p['speaker']]
            if 'herschel' in adj_spks or ru2 == 'F' or es2 == 'F':
                return 'herschel (هيرشل)', 'أنثى'
            other_npcs = [s for s in adj_spks if s not in ('herschel', 'narrator') and s not in SKILLS]
            if other_npcs and ru2 == 'M':
                tgt = other_npcs[0]
                return f'{tgt}', speaker_gender_of(tgt)
            if ru2 == 'M':
                return 'مخاطب مذكر (قرينة روسية)', 'مذكر'
            if ru2 == 'P':
                return 'جمع / رسمي (قرينة روسية)', 'جمع'
            return 'herschel (هيرشل - افتراضي)', 'أنثى'
        if spk == 'herschel':
            # هيرشل تتحدث: ابحث عن الـ NPC في السطر السابق ثم اللاحق ثم السائد في المشهد
            npc_cands = [p['speaker'] for p in prev_nodes if p['speaker'] and p['speaker'] not in ('herschel', 'narrator') and p['speaker'] not in SKILLS]
            if not npc_cands:
                npc_cands = [n['speaker'] for n in next_nodes if n['speaker'] and n['speaker'] not in ('herschel', 'narrator') and n['speaker'] not in SKILLS]
            if not npc_cands:
                dom = flow_dominant_npc.get(nd['flowId'], '')
                if dom:
                    npc_cands = [dom]
            if npc_cands:
                tgt = npc_cands[0]
                tg = speaker_gender_of(tgt)
                if ru2 == 'P':
                    return f'{tgt} (أو جمع)', f'{tg} / جمع'
                if ru2 == 'F' and tg == 'مذكر':
                    return f'{tgt} (تعارض روسي: أنثى)', 'غير مؤكد'
                if ru2 == 'M' and tg == 'أنثى':
                    return f'{tgt} (تعارض روسي: مذكر)', 'غير مؤكد'
                return tgt, tg
            if ru2 == 'F':
                return 'أنثى (قرينة روسية)', 'أنثى'
            if ru2 == 'M':
                return 'مذكر (قرينة روسية)', 'مذكر'
            if ru2 == 'P':
                return 'جمع (قرينة روسية)', 'جمع'
            return 'غير مؤكد (داخل حوار/فكرة)', 'غير مؤكد'
        return 'غير متاح', 'غير مؤكد'

    # تجميع كل مفاتيح اللغات في deLocalizationTable
    all_keys = list(de_map.keys())
    card_key_rows = []
    other_key_rows = []
    tree_context = {}
    used_keys = set()

    # المرور على البطاقات حسب ترتيب الشجرة لكل Flow
    sorted_flows = sorted(flows.values(), key=lambda f: (f['flowType'], f['label'], f['id']))
    seen_flow_ids = set()
    for finfo in sorted_flows:
        fid = finfo['id']
        seen_flow_ids.add(fid)
        uids = sorted(flow_cards.get(fid, []), key=lambda u: cards[u]['treeOrder'])
        for uid in uids:
            nd = cards[uid]
            prev_n = nearest_spoken(uid, 'prev', 2)
            next_n = nearest_spoken(uid, 'next', 3)
            prev_str = ' || '.join(f"[{p['speaker'] or '?'}] {strip_rich(p['texts'].get('dialog_lines', ''), 85)}" for p in prev_n)
            next_str = ' || '.join(f"[{n['speaker'] or '?'}] {strip_rich(n['texts'].get('dialog_lines', ''), 70)}" for n in next_n)
            cond_str = ' ; '.join(nd['conds'])

            for suffix, en_txt in nd['texts'].items():
                if '.' in suffix:
                    k = f"{nd['cardId']}.{suffix}"
                else:
                    k = f"{nd['cardId']}/{suffix}"
                if k not in de_map or k in used_keys:
                    continue
                used_keys.add(k)
                xl = xl_by_key.get(k, {})
                ru_txt = ru_map.get(k, '')
                es_txt = es_map.get(k, xl.get('es', ''))
                de_txt = de_map.get(k, xl.get('de', ''))
                spk = nd['speaker'] or xl.get('speaker', '')
                spk_g = speaker_gender_of(spk) if spk else 'غير متاح'
                addr, addr_g = resolve_addressee(nd, prev_n, next_n, ru_txt, es_txt)
                en_final = en_txt or xl.get('en', '')
                ar_final = xl.get('ar', '')
                notes = f"Sheet={xl.get('sheet', '')} | Card={nd['class'][2:-4]}"
                if xl.get('rules'):
                    notes += f" | Rules={xl['rules']}"

                row_tuple = (
                    k, en_final, ar_final, spk, spk_g, notes,
                    addr, addr_g, f"{finfo['label']} ({fid})", finfo['flowType'],
                    nd['treeOrder'], nd['depth'], prev_str, next_str, cond_str,
                    ru_txt, es_txt
                )
                card_key_rows.append(row_tuple)
                tree_context[k] = {
                    'speaker': spk,
                    'speaker_gender': spk_g,
                    'addressee': addr,
                    'addressee_gender': addr_g,
                    'flow_id': fid,
                    'flow_label': finfo['label'],
                    'flow_type': finfo['flowType'],
                    'tree_order': nd['treeOrder'],
                    'depth': nd['depth'],
                    'prev_spoken': prev_str,
                    'next_spoken': next_str,
                    'conditions': cond_str,
                    'en': en_final,
                    'de': de_txt,
                    'es': es_txt,
                    'ru': ru_txt,
                }

    # أي بطاقات تنتمي لـ flowId غير مسجل في flows
    for fid, uids in flow_cards.items():
        if fid in seen_flow_ids:
            continue
        for uid in sorted(uids, key=lambda u: cards[u]['treeOrder']):
            nd = cards[uid]
            for suffix, en_txt in nd['texts'].items():
                k = f"{nd['cardId']}.{suffix}" if '.' in suffix else f"{nd['cardId']}/{suffix}"
                if k not in de_map or k in used_keys:
                    continue
                used_keys.add(k)
                xl = xl_by_key.get(k, {})
                spk = nd['speaker'] or xl.get('speaker', '')
                spk_g = speaker_gender_of(spk) if spk else 'غير متاح'
                row_tuple = (
                    k, en_txt or xl.get('en', ''), xl.get('ar', ''), spk, spk_g,
                    f"Sheet={xl.get('sheet', '')} | OrphanFlow={fid}",
                    'غير متاح', 'غير مؤكد', fid, 'unknown', nd['treeOrder'], nd['depth'],
                    '', '', ' ; '.join(nd['conds']), ru_map.get(k, ''), es_map.get(k, '')
                )
                card_key_rows.append(row_tuple)
                tree_context[k] = {
                    'speaker': spk, 'speaker_gender': spk_g, 'addressee': 'غير متاح',
                    'addressee_gender': 'غير مؤكد', 'flow_id': fid, 'flow_label': fid,
                    'flow_type': 'unknown', 'tree_order': nd['treeOrder'], 'depth': nd['depth'],
                    'prev_spoken': '', 'next_spoken': '', 'conditions': ' ; '.join(nd['conds']),
                    'en': en_txt or xl.get('en', ''), 'de': de_map.get(k, ''),
                    'es': es_map.get(k, ''), 'ru': ru_map.get(k, ''),
                }

    # المفاتيح غير البطاقية (الواجهة، العناصر، المهارات، المهام، والمفاتيح المضافة من التحديث)
    for k in all_keys:
        if k in used_keys:
            continue
        xl = xl_by_key.get(k, {})
        en_val = xl.get('en', '') or entity_en_keys.get(k, '')
        ar_val = xl.get('ar', '')
        spk = xl.get('speaker', '')
        prefix = k.split('/')[0].split('.')[0]
        if not spk and prefix in characters:
            spk = prefix
        spk_g = speaker_gender_of(spk) if spk in VERIFIED_GENDERS else 'غير متاح (واجهة/كيان)'
        note = f"Sheet={xl.get('sheet', '')}"
        if not en_val:
            note += ' | مفتاح جدول ترجمة فقط (بلا بطاقة نشطة في الحزمة؛ متاح بالألمانية/الإسبانية/الروسية)'
        if xl.get('rules'):
            note += f" | Rules={xl['rules']}"
        other_key_rows.append((
            k, en_val, ar_val, spk, spk_g, note,
            de_map.get(k, ''), es_map.get(k, ''), ru_map.get(k, '')
        ))
        tree_context[k] = {
            'speaker': spk, 'speaker_gender': spk_g, 'addressee': 'واجهة/كيان',
            'addressee_gender': 'غير منطبق', 'flow_id': '', 'flow_label': xl.get('sheet', ''),
            'flow_type': 'entity_or_ui', 'tree_order': 0, 'depth': 0,
            'prev_spoken': '', 'next_spoken': '', 'conditions': '',
            'en': en_val, 'de': de_map.get(k, ''), 'es': es_map.get(k, ''), 'ru': ru_map.get(k, ''),
        }

    # 5) كتابة المخرجات المنظمة
    print('[5/5] كتابة ملفات Excel و JSON والتقرير ...')
    import openpyxl
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font, PatternFill, Alignment

    hdr_font = Font(name='Calibri', size=11, bold=True, color='FFFFFF')
    hdr_fill = PatternFill('solid', fgColor='1F4E78')
    hdr_align = Alignment(horizontal='center', vertical='center', wrap_text=True)

    _BAD_XML = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')

    def clean_cell(val):
        if val is None or isinstance(val, (int, float)):
            return val
        if isinstance(val, dict):
            val = val.get('text', '') or str(val)
        elif not isinstance(val, str):
            val = str(val)
        return _BAD_XML.sub('', val)

    def make_hdr_row(ws, cols):
        cells = []
        for col in cols:
            c = WriteOnlyCell(ws, value=col)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = hdr_align
            cells.append(c)
        return cells

    # أ) ملف شجرة الحوارات
    tree_xlsx = os.path.join(out_dir, 'ZeroParades_Dialogue_Tree.xlsx')
    wb = openpyxl.Workbook(write_only=True)

    ws1 = wb.create_sheet('Dialogue_Tree')
    ws1.views.sheetView[0].rightToLeft = True
    ws1.freeze_panes = 'A2'
    cols1 = [
        'ID', 'الأصل', 'الترجمة', 'المتحدث', 'الجنس', 'الحد الأقصى / ملاحظات',
        'المخاطَب', 'جنس المخاطَب', 'المشهد (Flow)', 'نوع المسار',
        'ترتيب الشجرة', 'العمق', 'السطر السابق (Parent)', 'السطر اللاحق (Children)',
        'الشروط', 'المرجع الروسي (ru)', 'المرجع الإسباني (es_mx)'
    ]
    for ci, w in enumerate([26, 52, 52, 18, 18, 28, 22, 16, 30, 16, 12, 8, 48, 48, 30, 42, 42], 1):
        ws1.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w
    ws1.append(make_hdr_row(ws1, cols1))
    for row in card_key_rows:
        ws1.append([clean_cell(x) for x in row])

    ws2 = wb.create_sheet('UI_And_Entities')
    ws2.views.sheetView[0].rightToLeft = True
    ws2.freeze_panes = 'A2'
    cols2 = ['ID', 'الأصل', 'الترجمة', 'المتحدث', 'الجنس', 'الحد الأقصى / ملاحظات', 'الألمانية (de)', 'الإسبانية (es_mx)', 'الروسية (ru)']
    for ci, w in enumerate([34, 48, 48, 20, 18, 36, 44, 44, 44], 1):
        ws2.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w
    ws2.append(make_hdr_row(ws2, cols2))
    for row in other_key_rows:
        ws2.append([clean_cell(x) for x in row])

    ws3 = wb.create_sheet('Flows_Index')
    ws3.views.sheetView[0].rightToLeft = True
    ws3.freeze_panes = 'A2'
    cols3 = ['Flow_ID', 'المشهد (Label)', 'نوع المسار', 'الحزمة الفرعية (Chunk)', 'عدد البطاقات', 'المتحدث السائد']
    for ci, w in enumerate([22, 36, 22, 24, 14, 22], 1):
        ws3.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w
    ws3.append(make_hdr_row(ws3, cols3))
    for finfo in sorted_flows:
        fid = finfo['id']
        ws3.append([clean_cell(x) for x in (fid, finfo['label'], finfo['flowType'], finfo['chunkId'], len(flow_cards.get(fid, [])), flow_dominant_npc.get(fid, ''))])

    wb.save(tree_xlsx)

    # ب) ملف الشخصيات والقاموس الموحد
    gloss_xlsx = os.path.join(out_dir, 'ZeroParades_Glossary_And_Characters.xlsx')
    wb_g = openpyxl.Workbook(write_only=True)
    wg1 = wb_g.create_sheet('Characters')
    wg1.views.sheetView[0].rightToLeft = True
    wg1.freeze_panes = 'A2'
    for ci, w in enumerate([26, 32, 32, 20, 42, 12, 18, 55], 1):
        wg1.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w
    wg1.append(make_hdr_row(wg1, ['ID', 'الاسم الإنجليزي', 'الاسم العربي الحالي', 'الجنس', 'دليل الجنس', 'عدد الأسطر', 'الفئة', 'الوصف الإنجليزي']))

    all_cast_ids = sorted(set(characters) | SKILLS | {'narrator'}, key=lambda s: char_lines.get(s, 0), reverse=True)
    for cid_s in all_cast_ids:
        cinfo = characters.get(cid_s, {})
        en_name = cinfo.get('fullName', '') or xl_by_key.get(f'{cid_s}/character_full_name', {}).get('en', cid_s)
        ar_name = xl_by_key.get(f'{cid_s}/character_full_name', {}).get('ar', '')
        g_val = speaker_gender_of(cid_s)
        g_ev = VERIFIED_GENDERS.get(cid_s, ('', f'ru_1st={dict(char_ru_1st.get(cid_s, {}))}'))[1]
        wg1.append([cid_s, en_name, ar_name, g_val, g_ev, char_lines.get(cid_s, 0), cinfo.get('collection', 'skill' if cid_s in SKILLS else ''), cinfo.get('description', '')])

    wg2 = wb_g.create_sheet('Glossary')
    wg2.views.sheetView[0].rightToLeft = True
    wg2.freeze_panes = 'A2'
    for ci, w in enumerate([28, 30, 22, 48], 1):
        wg2.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w
    wg2.append(make_hdr_row(wg2, ['المصطلح الإنجليزي', 'المقابل العربي المعتمد', 'التصنيف', 'ملاحظات السياق']))
    for row in CORE_GLOSSARY:
        wg2.append(list(row))

    wb_g.save(gloss_xlsx)

    # ج) حفظ JSON السياق الشجري
    ctx_json = os.path.join(out_dir, 'dialogue_tree_context.json')
    with open(ctx_json, 'w', encoding='utf8') as f:
        json.dump(tree_context, f, ensure_ascii=False)

    # د) تقرير الفحص والاستخراج
    rep_path = os.path.join(out_dir, 'extract_tree_report.txt')
    elapsed = time.time() - t0
    rep_lines = [
        'PASS',
        f'استخراج شجرة الحوارات لـ ZeroParades - {time.strftime("%Y-%m-%d %H:%M")}',
        f'1. الحزمة الأصلية: {os.path.basename(bpath)}',
        f'2. المسارات المستخرجة (Flows): {len(flows)}',
        f'3. إجمالي البطاقات المفككة (Cards): {len(cards)}',
        f'4. الكيانات (Entities): {len(entities)} (منها {len(characters)} شخصية + {len(SKILLS)} مهارة)',
        f'5. المفاتيح المربوطة بشجرة الحوارات: {len(card_key_rows)} | المفاتيح الأخرى (واجهة/كيانات/تحديث): {len(other_key_rows)} | الإجمالي: {len(card_key_rows) + len(other_key_rows)}',
        f'6. المخرجات:',
        f'   - {tree_xlsx}',
        f'   - {gloss_xlsx}',
        f'   - {ctx_json}',
        f'7. الزمن المستغرق: {elapsed:.1f} ثانية',
    ]
    with open(rep_path, 'w', encoding='utf8') as f:
        f.write('\n'.join(rep_lines) + '\n')

    print(f'تم بنجاح في {elapsed:.1f} ثانية:')
    print(' -', tree_xlsx)
    print(' -', gloss_xlsx)
    print(' -', rep_path)


if __name__ == '__main__':
    main()
