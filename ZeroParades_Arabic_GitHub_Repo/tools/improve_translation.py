# -*- coding: utf-8 -*-
"""Apply dialogue-tree-aware improvements, 1267 missing translations,
glossary unification, gender fixes, and style cleanup to ZeroParades_Translation.xlsx.
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
import zipfile
import xml.etree.ElementTree as ET

import openpyxl
from openpyxl.cell import WriteOnlyCell

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import xlsx_min

TAG_RE = re.compile(r"\{\d+\}|</?(?:color|u|b|size)[^>]*>", re.IGNORECASE)
AR_LETTER_RE = re.compile(r"[\u0621-\u064A]")
EASTERN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Verified key-level manual fixes (UI, foreign stubs, gender/context/tag repairs)
EXACT_KEY_FIXES = {
    # UI tags & terminology
    "effects/thought_effect_disadvantage_underlined": "اكتساب '<u>عيب {0}</u>'",
    "effects/thought_effect_disadvantage": "اكتساب 'عيب {0}'",
    "effects/thought_effect_noExert": "{0} مكافأة لفحوصات {1}",
    "effects/thought_effect_autoSave": "مكافأة {0} لجميع الفحوصات الحمراء",
    "effects/thought_condition_equippedCounter": "عند اختيار خيارات '{0}' أثناء حمل {1}",
    "effects/thought_condition_equippedCounter_finalsociety": "عند اختيار خيارات '{0}' أثناء حمل منتجات نورية",
    "effects/thought_effect_equippedCounter": "كسب {0}{1} سول",
    "effects/thought_effect_efficientExerting": "بذل الجهد في فحوصات {0} يكلّف {1} {2}",
    "effects/thought_effect_unlockedBonus": "{0} مكافأة لجميع الفحوصات النشطة المفتوحة ليلًا",
    "effects/thought_condition_reinforced": "عند تعزيز الفكرة",
    "effects/thought_effect_noLevel": "رفع المهارات معطّل",
    "effects/thought_effect_elevatedEffect": "اكتساب تأثير الحالة '{0}'",
    "effects/thought_effect_statusStatus": "اكتساب تأثير الحالة '{0}'",
    "dialogue/white_check_unlocked": "فُتح الفحص: {0}",
    "dialogue/dissonance_triggered": "تعارض الفكرة: {0}",
    "dialogue/pressure_limit_reached": "بلوغ حد {0}",
    "dialogue/pressures_are_lowered": "انخفاض {0}: -{1}",
    "dialogue/pressures_are_raised": "ارتفاع {0}: +{1}",
    "dialogue/skill_downgraded": "تراجع {0}",
    "notifications/title_check_unlocked": "فُتح الفحص",
    "notifications/title_checks_unlocked": "فُتحت الفحوصات",
    "notifications/title_thought_dissonant": "انتهاك الفكرة",
    "notifications/title_thought_discovered": "اكتشاف فكرة",
    "notifications/title_thought_forgotten": "نُسيَت الفكرة",
    "notifications/title_skill_downgraded": "تراجع مستوى المهارة",
    "map/key_label_checks": "الفحوصات البيضاء",
    "skillchecks/difficulty_locked_check": "فحص مغلق",
    "skillchecks/difficulty_3": "مواتٍ للغاية",
    "skillchecks/difficulty_5": "فرصة نجاح راجحة",
    "skillchecks/difficulty_8": "تمسّكي بالأمل",
    "skillchecks/difficulty_10": "توقّعي اليأس",
    "skillchecks/dice_label_advantage": "حقّقي {0} على الأقل\nبأعلى نردين",
    "skillchecks/dice_label_disadvantage": "حقّقي {0} على الأقل\nبأدنى نردين",
    "skillchecks/dice_label_regular": "حقّقي {0} على الأقل",
    "skillchecks/dice_label_roll": "ارمي {0} نرد",
    "skillchecks/type_label_anti_passive": "فحص مضاد للسلبي",
    "skillchecks/type_label_passive": "فحص سلبي",
    "skillchecks/type_label_red": "فحص أحمر",
    "skillchecks/type_label_white": "فحص أبيض",
    "skillchecks/type_label_white_locked": "فحص أبيض (مغلق)",
    "skillchecks/result_modal_label_locked": "افتحي فحص المهارة هذا باكتساب المُعدِّلات، أو رفع مستوى مهارتكِ، أو النوم.",
    "skillchecks/result_modal_label_passives": "نتيجة الفحص السلبي هي مستوى مهارتكِ [{0}]+{1}",
    "skillchecks/skill_modal_no_exert_modifier_description": "تغطية محدودة معدَّلة",
    "skillchecks/skill_modal_disadvantage_modifier_description": "عيب ناجم عن تأثير حالة",
    "skillchecks/skill_modal_dissonance_modifier_description_format": "تعارض الفكرة المعزَّزة '{0}'",
    "skillchecks/skill_modal_faculty_modifier_description_format": "جميع مهارات {0}",
    "menu/settings_title_redcheckcolor": "لون الفحص الأحمر",
    "menu/settings_controls_desc_twitchvote": "في حال تفعيل التكامل مع Twitch، سيؤدي ذلك إلى بدء تصويت المشاهدين على مهام الحوار واليوميّات أو إيقافه.",
    "statuses/dossier_blocked_sleep": "لا يمكنكِ النوم",
    "statuses/dossier_lower_pressure": "خفض {0}",
    "statuses/dossier_raise_pressure": "رفع {0}",
    "statuses/dossier_disadvantage": "عيب في فحوصات {0}",
    "statuses/dossier_no_exert": "لا يمكن بذل الجهد في فحوصات {0}",
    "statuses/dossier_single_dissonance": "فكرة واحدة متعارضة حاليًا",
    "statuses/dossier_multiple_dissonance": "{0} أفكار متعارضة حاليًا",
    "statuses/dossier_dissonance_title": "انتهاك {0}",
    "system/directory_name_saves": "بيانات حفظ Zero Parades",
    "silhouette/character_full_name": "المحررة المساعدة",
    "herschel/character_full_name": "أنتِ",
    "sittingonbench/character_full_name": "اجلسي على مقعد",
    "smellingjasmine/character_full_name": "استنشقي بعض الياسمين",
    "boatmandockjob/character_full_name": "انقلي الصناديق مع رجل القارب",
    "toniosweeping/character_full_name": "اكنسي الأرض مع تونيو",
    "inference/short_description": "اللغة السرية للآلات والمنتجات الاستهلاكية. سيطري على أي جهاز أو نظام حسب رغبتكِ.",
    "inspiration/short_description": "انظري وعبّري عمّا لا يستطيع الآخرون رؤيته أو التعبير عنه. فعّلي محرككِ الإبداعي. التفكير الجانبي والارتباطات اللاواعية.",
    "nerve/short_description": "حين تتطلب المهمة يدًا ثابتة وعقلًا هادئًا. لا تدعي العالم يرى ما وراء المرآة.",
    "presence/short_description": "لأي عمل تفضّلين إنجازه دون أن يُكتشف. تقنيات تجسس سرية متقدمة. صوت تدريبكِ.",
    "senses/short_description": "إدراكات العالم المحسوس ومتعه. انتبهي للتفاصيل التي يغفل عنها الآخرون.",
    "vigour/short_description": "حين يتعين عليكِ فعل أكثر مما تقوى عليه نفسٌ واحدة. القوة الداخلية ومقاومة الضغط.",
    "wits/short_description": "ما الذي يحرّك الناس، بمن فيهم أنتِ؟ التعاطف والتلاعب. إنسانيتكِ في مجملها.",
    # Missing-1267 glossary touch-ups
    "9nt2tkonlzwgn_8n.modifier[3]/explanation": "استفسرتِ منها عن هوبسكوتش.",
    "recruit_holocene_task/task_alternative_name": "التواصل مع منظمة M.I.H.O.",
    # Dialogue bugs, untranslated/corrupted foreign stubs, gender & style fixes
    "8v83x_4tvm115qco/dialog_lines": "<<أخبرتك يا شلال، أعدني إلى الداخل!>>",
    "1ghuoz2a_pqn_e6b.modifier[13]/explanation": "سلاحٌ صُنع على هيئة وانغ.",
    "40jtl5c_a2ed2ind/alternative1": "\"كل ما يوجد خارج الإمبراطورية لا قيمة له.\" تزفر قائلة: \"وداعًا يا هيرشل.\"",
    "40jtl5c_a2ed2ind/dialog_lines": "\"كل ما يوجد خارج الإمبراطورية لا قيمة له.\" تزفر قائلة: \"وداعًا.\"",
    "2fce2mplal4pd0x2/dialog_lines": "\"أجل، يا أرنبتي الصغيرة. ثقبٌ للمضاجعة.\"",
    "n1kaqa9k_p4df7tp/dialog_lines": "... مما أدى إلى إلقاء العنصر (ج) اللوم على \"أشخاص غير مرئيين\" في كل شيء، حتى في أبسط إخفاقاتها الشخصية مثل تفويت الترام الهوائي. ويُلاحظ أنه لم يثبت قطّ بطلان أي من هذه الادعاءات، بل كان لبعضها وجاهة في رأي هذا المؤلف.",
    "ewnfqcuxqki6503o/dialog_lines": "\"أنا وحيد الآن. أقف خارج هذا الباب وأتعرض للشتائم. لم أذهب إلى المدرسة، ولم أرَ أخي، ولم أرَ أصدقائي. لا أريد هذا.\"",
    "3mlsux_1xzm4nho2/dialog_lines": "\"تيمبو ديل سور.\"",
    "4ozls503s11by83g/dialog_lines": "\"تحيا كيساتش!\"",
    "kwd81bi085eo3c99/dialog_lines": "انتكاسة مؤلمة.",
    "hedacwil5st6hwzl/dialog_lines": "\"'أوبرا فيوريوزا، نقطتان رأسيتان، قراءة متأنية لمكتب العناصر وتناقضاته'، أو 'متناثرون في كوكبة، نقطتان رأسيتان، تأملات ثانية حول الحدود الجماعية'.\"",
    "3_idyf8m5bdy0hmk/dialog_lines": "\"Die Grenzen sind Illusionen...\"",
    "n4y_v4meifmvmqci/dialog_lines": "\"أحرى بدفتر حساباتي أن يُلقى نحو عتبةٍ متوهجة...\"",
    "td25p8vkjkqgehae/dialog_lines": "\"أحرى بدفتر حساباتي أن يُلقى نحو عتبةٍ متوهجة...\"",
    "v6rdmyttlurzkd2x/dialog_lines": "\"أحرى بدفتر حساباتي أن يُلقى نحو عتبةٍ متوهجة، ألا تتكرّم بمنحنا رشفةً متقاسمة؟ رشفةٌ رقيقة قابعة في خلوةٍ عند العتبة، إن راقت لك هذه الأرجاء...\"",
    "0x1mx60s6mf27yp5/dialog_lines": "\"تشغغ-تشغغ-تشغغ-فرووو-فرووو!\"",
    "c4rb9p_s9knympau/dialog_lines": "\"فرووووو-فرووووو.\"",
    "x9llw_q_yyj8zhow.modifier[0]/explanation": "دخولٌ محتوم.",
    "a_1fw3kuwur0ktdc/dialog_lines": "T+16:34: فقدان جميع البيانات.",
    "mygsxcsqvcn1jgal/dialog_lines": "\"......آآآه، آآآآآآه.\"",
    "p8fto5yjl00vjdz2/dialog_lines": "\"هيا يا كيساتش!\"",
    "y3fl9dcz_cb4rrf5/dialog_lines": "\"كحح... خررر... ههه...\"",
    "02ifydus148d_7lf/dialog_lines": "'بينفينيدو أ لا كايي ديل بارتيدو' — أي: مرحبًا بكم في شارع الحزب.",
    "l1omsl82dyocdhbn/dialog_lines": "\"يااااااااارغ!\"",
    "b052f_s05k_tea7w.modifier[3]/explanation": "جنونٌ مشترك.",
    "clw3yl7to6kno0rq/dialog_lines": "'المتتابع قصيرًا'. 'التروخي المزدوج'. 'الإيامب المزدوج'. 'الكوريامب'. 'الأنتيباست'. 'السبوندي المزدوج'.",
    "7ru7_6gh2_u9ycdr/alternative2": "\"إليكم توصيتي: غدًا صباحًا، ستسافرون أنتم وبسودوبود وكارولينا إلى مزار مجرمي الحرب بالترام الهوائي، في أبكر وقتٍ تستطيعونه.\"",
    "jo17sz4yon9yam4x/dialog_lines": "لكن بأي ثمن؟ لتصبحي الحكم الأعلى في رأس المال البشري، لا شك أنكِ ستضطرين إلى المقايضة بشيءٍ من رأس مالكِ البشري نفسه.",
    "0uokhzhay47b1cbp/dialog_lines": "لكن بأي ثمن؟ لتصبحي الحكم الأعلى في رأس المال البشري، لا شك أنكِ ستضطرين إلى المقايضة بشيءٍ من رأس مالكِ البشري نفسه.",
    "gxqhp9nxazqy6xiy/dialog_lines": "هذا ما يريده المستشعرون عن بُعد أن تعتقديه.",
    "hf8djyk3ashvqrg0/dialog_lines": "\"لا ينحصر الأمر في 'العين الباكية' وحدها؛ فالشرطة ستتدخل، في الوقت المناسب أو بعد فوات الأوان. وإذا كان ثمة مدنيون في الجوار، فاحتمال احتجاز الرهائن مطروحٌ أيضًا...\"",
    "lddfwk3cntiuu6k5/dialog_lines": "\"كنتُ أعرفكما يا يانا قبل عملية الطبع. أنتِ لستِ مجرد تيمبو أو يانا فحسب؛ لكِ شخصيتكِ المستقلة الآن. مشكالٌ ثنائي اللون.\"",
    "4dz_swwi6gcoc91v/dialog_lines": "\"شكرًا لكِ يا هيرش.\" تنظر إليكِ نجمة البوب بنظرةٍ تختلف قليلًا عن ذي قبل. \"شلال...\"",
    "dugi3y7iyj6osvyc/dialog_lines": "<< AVE IMPERIO LUMINOSO >>\n\nتقلع الشاشة مع تحية الإمبراطورية النورية.",
    "oqnom6io5_1ij0y0/dialog_lines": "الهوس بالواردات الأجنبية. سيلجأ المصابون بما يُسمى 'الهوس النوري' إلى الجدار.",
    "rjdb1qnwy93_2fje/dialog_lines": "نوريةٌ ونجمةُ بوب؟ ارتجفوا أمام هذا؛ لقد انتشر ورمان سرطانيان أوليّان معًا.",
    "yk1k13ykayxrdkwy/dialog_lines": "\"إيه سي إم - كارولينا! يا إلهي!\" احمرّ وجهها خجلًا. \"شكرًا على إخباري يا هيرش، هذا جنون!\"",
    "sfbt42tlhx3quxd7/dialog_lines": "\"كنتُ أراقبكِ وأتحقق من أمركِ يا عزيزتي هيرشل. لدينا الكثير لنناقشه.\"",
    "v4zbdlkfsuomnhsa/dialog_lines": "\"اهدئي يا عزيزتي... حين يحين الوقت، سأكون هنا.\"",
    "63rei1ihan105r52/dialog_lines": "دي جي شلال، هل يمكنكِ رفع تلك الهوائيات في الهواء؟",
}

ADJ_PAIRS = [
    ("متأكد", "متأكدة"), ("مستعد", "مستعدة"), ("آسف", "آسفة"), ("سعيد", "سعيدة"),
    ("حزين", "حزينة"), ("قلق", "قلقة"), ("وحيد", "وحيدة"), ("ميت", "ميتة"),
    ("حي", "حية"), ("مخطئ", "مخطئة"), ("صادق", "صادقة"), ("جاد", "جادة"),
    ("مضطر", "مضطرة"), ("جاهز", "جاهزة"), ("متعب", "متعبة"), ("منهك", "منهكة"),
    ("خائف", "خائفة"), ("مرتاح", "مرتاحة"), ("فخور", "فخورة"), ("محظوظ", "محظوظة"),
    ("مجنون", "مجنونة"), ("غاضب", "غاضبة"), ("موافق", "موافقة"), ("قادر", "قادرة"),
    ("عاجز", "عاجزة"), ("واثق", "واثقة"), ("جائع", "جائعة"), ("ثمل", "ثملة"),
    ("محق", "محقة"), ("حر", "حرة"), ("آمن", "آمنة"), ("غريب", "غريبة"),
    ("واحد", "واحدة"), ("كبير", "كبيرة"), ("صغير", "صغيرة"), ("جديد", "جديدة"),
    ("قديم", "قديمة"), ("لطيف", "لطيفة"), ("ذكي", "ذكية"), ("غبي", "غبية"),
    ("جميل", "جميلة"), ("قوي", "قوية"), ("ضعيف", "ضعيفة"), ("بارع", "بارعة"),
    ("ماهر", "ماهرة"), ("سيئ", "سيئة"), ("جيد", "جيدة"), ("طيب", "طيبة"),
    ("صريح", "صريحة"), ("وقح", "وقحة"), ("شجاع", "شجاعة"), ("جبان", "جبانة"),
    ("مشهور", "مشهورة"), ("معروف", "معروفة"), ("مدين", "مدينة"), ("مسؤول", "مسؤولة"),
    ("موجود", "موجودة"), ("مهم", "مهمة"), ("مختلف", "مختلفة"), ("مرتبك", "مرتبكة"),
    ("مندهش", "مندهشة"), ("متفاجئ", "متفاجئة"), ("متوتر", "متوترة"), ("متحمس", "متحمسة"),
    ("مصر", "مصرة"), ("مقتنع", "مقتنعة"), ("مهتم", "مهتمة"), ("معتاد", "معتادة"),
]
ADJ_DICT = dict(ADJ_PAIRS)

P1_ADJ_RE = re.compile(
    r"(^|[\s\"«(])(أنا|إنني|أني|سأكون|كنتُ|لستُ|أصبحتُ|صرتُ)\s+("
    + "|".join(ADJ_DICT.keys())
    + r")(ًا|ٌ)?(?=\s|[.!،؟\"»)]|$)"
)
P1_AMBIG_RE = re.compile(
    r"(^|[\s\"«(])(كنت|لست|أصبحت|صرت)\s+("
    + "|".join(ADJ_DICT.keys())
    + r")(ًا|ٌ)?(?=\s|[.!،؟\"»)]|$)"
)
EN_1P_WAS_RE = re.compile(r"\b(i was|i wasn't|i am not|i'm not|i became|i have become|i felt)\b", re.IGNORECASE)
EN_2P_WERE_RE = re.compile(r"\b(if you|when you|you're|you are|you were|were you|you're not|you aren't|aren't you|are you not|you became)\b", re.IGNORECASE)
EN_1P_COND_RE = re.compile(r"\b(if i|when i|i was|i'm|i am)\b", re.IGNORECASE)

P2_ADJ_RE = re.compile(
    r"(^|[\s\"«(])([وفل]?أنت[َِ]?|[وفلبك]?أنك[َِ]?|[وف]?إنك[َِ]?|لعلك[َِ]?|ستكون|كنت[َِ]?|لست[َِ]?)\s+("
    + "|".join(ADJ_DICT.keys())
    + r")(ًا|ٌ)?(?=\s|[.!،؟\"»)]|$)"
)

P2_VERB_IND = {
    "تفعل": "تفعلين", "تريد": "تريدين", "تعتقد": "تعتقدين", "تظن": "تظنين",
    "تعرف": "تعرفين", "تعلم": "تعلمين", "تفهم": "تفهمين", "تشعر": "تشعرين",
    "تحب": "تحبين", "تكره": "تكرهين", "تبحث": "تبحثين", "تحتاج": "تحتاجين",
    "ترى": "ترين", "تسمع": "تسمعين", "تقول": "تقولين", "تبدو": "تبدين",
    "تتذكر": "تتذكرين", "تنظر": "تنظرين", "تعمل": "تعملين", "تحاول": "تحاولين",
}
P2_VERB_IND_RE = re.compile(
    r"(^|[\s\"«(])(هل|أنت[َِ]?|أنك[َِ]?|كما|كيف|لماذا|ماذا|متى|أين)\s+("
    + "|".join(P2_VERB_IND.keys())
    + r")(?=\s|[.!،؟\"»)]|$)"
)

P2_SUBJ = {
    "تفعل": "تفعلي", "تذهب": "تذهبي", "تجد": "تجدي", "تنظر": "تنظري",
    "ترى": "تري", "تقول": "تقولي", "تعرف": "تعرفي", "تدرك": "تدركي",
    "تتوقف": "تتوقفي", "تترك": "تتركي", "تبقى": "تبقي", "تحصل": "تحصلي",
    "تعود": "تعودي", "تفهم": "تفهمي", "تسأل": "تسألي", "تأخذ": "تأخذي",
    "تدخل": "تدخلي", "تخرج": "تخرجي", "تتذكر": "تتذكري", "تنسى": "تنسي",
    "تتأكد": "تتأكدي", "تساعد": "تساعدي", "تحاول": "تحاولي", "تبدأ": "تبدئي",
    "تثق": "تثقي", "تصدق": "تصدقي", "تلاحظ": "تلاحظي", "تنتبه": "تنتبهي",
    "تتحدث": "تتحدثي", "تتصل": "تتصلي", "تتولى": "تتولي",
}
P2_SUBJ_RE = re.compile(
    r"(^|[\s\"«(])((?:هل\s+)?(?:لا\s+)?(?:يمكنك[ِ]?|بإمكانك[ِ]?|عليك[ِ]?))\s+أن\s+("
    + "|".join(P2_SUBJ.keys())
    + r")(?=\s|[.!،؟\"»)]|$)"
)

P2_NEG_IMP = {
    "تقلق": "تقلقي", "تخف": "تخافي", "تنسَ": "تنسي", "تنس": "تنسي",
    "تتوقف": "تتوقفي", "تتردد": "تترددي", "تترك": "تتركي",
    "تفعل": "تفعلي", "تذهب": "تذهبي", "تصدق": "تصدقي", "تهتم": "تهتمي",
}
P2_NEG_IMP_RE = re.compile(
    r"(^|[.!؟«\"(\[\n]\s*)لا\s+(" + "|".join(P2_NEG_IMP.keys()) + r")(?=\s|[.!،؟\"»)]|$)"
)

# Imperatives that are NOT 3rd-person past tense
P2_SAFE_IMP = {
    "تعال": "تعالي", "قل لي": "قولي لي", "خذ": "خذي", "ابقَ": "ابقي",
    "ابق": "ابقي", "انسَ": "انسي", "عد": "عودي", "ثق بي": "ثقي بي",
    "أخبرني": "أخبريني", "أعطني": "أعطيني", "ساعدني": "ساعديني",
    "دعني": "دعيني", "صدّقني": "صدّقيني", "صدقني": "صدقيني",
    "تفضّل": "تفضّلي", "تفضل": "تفضلي", "اهدأ": "اهدئي",
    "اقرأ": "اقرئي", "امسك": "امسكي", "أمسك": "أمسكي", "افحص": "افحصي",
    "اجلس": "اجلسي", "افتح": "افتحي", "أغلق": "أغلقي",
    "ادخل": "ادخلي", "اخرج": "اخرجي", "اذهب": "اذهبي",
    "تكلّم": "تكلّمي", "تكلم": "تكلمي", "تحدّث": "تحدّثي", "تحدث": "تحدثي",
    "استمع": "استمعي", "اسمع": "اسمعي", "انتبه": "انتبهي", "احذر": "احذري",
    "ارفع": "ارفعي", "اخفض": "اخفضي", "ابتسم": "ابتسمي",
}
P2_SAFE_IMP_RE = re.compile(
    r"(^|[.!؟«\"(\[\n]\s*)("
    + "|".join(sorted(P2_SAFE_IMP.keys(), key=len, reverse=True))
    + r")(?=\s|[.!،؟\"»)\]]|$)"
)

P2_PURP = {
    "لتُظهر": "لتُظهري", "لتظهر": "لتظهري",
    "لتعرف": "لتعرفي", "لتحصل": "لتحصلي",
    "لتجد": "لتجدي", "لتفهم": "لتفهمي",
    "لترى": "لتري", "لتصبح": "لتصبحي",
}
P2_PURP_RE = re.compile(
    r"(^|[\s\"«(])(" + "|".join(P2_PURP.keys()) + r")(?=\s|[.!،؟\"»)]|$)"
)

P2_KASRA_MAP = {
    "أنتَ": "أنتِ", "أنت": "أنتِ",
    "فأنتَ": "فأنتِ", "فأنت": "فأنتِ",
    "وأنتَ": "وأنتِ", "وأنت": "وأنتِ",
    "لأنتَ": "لأنتِ", "لأنت": "لأنتِ",
    "أنكَ": "أنكِ", "أنك": "أنكِ",
    "بأنكَ": "بأنكِ", "بأنك": "بأنكِ",
    "لأنكَ": "لأنكِ", "لأنك": "لأنكِ",
    "كأنكَ": "كأنكِ", "كأنك": "كأنكِ",
    "وكأنكَ": "وكأنكِ", "وكأنك": "وكأنكِ",
    "فأنكَ": "فأنكِ", "فأنك": "فأنكِ",
    "إنكَ": "إنكِ", "إنك": "إنكِ",
    "فإنكَ": "فإنكِ", "فإنك": "فإنكِ",
    "وإنكَ": "وإنكِ", "وإنك": "وإنكِ",
    "كنتَ": "كنتِ", "لستَ": "لستِ",
    "لعلكَ": "لعلكِ", "لعلك": "لعلكِ",
    "لكَ": "لكِ", "لك": "لكِ",
    "ولكَ": "ولكِ", "ولك": "ولكِ",
    "بكَ": "بكِ", "بك": "بكِ",
    "منكَ": "منكِ", "منك": "منكِ",
    "إليكَ": "إليكِ", "إليك": "إليكِ",
    "عليكَ": "عليكِ", "عليك": "عليكِ",
    "فعليكَ": "فعليكِ", "فعليك": "فعليكِ",
    "وعليكَ": "وعليكِ", "وعليك": "وعليكِ",
    "معكَ": "معكِ", "معك": "معكِ",
    "ومعكَ": "ومعكِ", "ومعك": "ومعكِ",
    "لديكَ": "لديكِ", "لديك": "لديكِ",
    "ولديكَ": "ولديكِ", "ولديك": "ولديكِ",
    "يمكنكَ": "يمكنكِ", "يمكنك": "يمكنكِ",
    "ويمكنكَ": "ويمكنكِ", "ويمكنك": "ويمكنكِ",
    "بإمكانكَ": "بإمكانكِ", "بإمكانك": "بإمكانكِ",
    "نفسكَ": "نفسكِ", "نفسك": "نفسكِ",
    "بنفسكَ": "بنفسكِ", "بنفسك": "بنفسكِ",
    "لنفسكَ": "لنفسكِ", "لنفسك": "لنفسكِ",
    "وحدكَ": "وحدكِ", "وحدك": "وحدكِ",
    "بمفردكَ": "بمفردكِ", "بمفردك": "بمفردكِ",
    "إياكَ": "إياكِ", "إياك": "إياكِ",
    "أرجوكَ": "أرجوكِ", "أرجوك": "أرجوكِ",
    "أشكركَ": "أشكركِ", "أشكرك": "أشكركِ",
}
P2_KASRA_RE = re.compile(
    r"(?<![\u0621-\u064A])("
    + "|".join(sorted(P2_KASRA_MAP.keys(), key=len, reverse=True))
    + r")(?![\u0621-\u064A\u064B-\u0652])"
)

PRO_REDUNDANT_RE = re.compile(
    r"(^|[.!؟«\"(\n]\s*)أنا\s+(أظن|أعتقد|أعلم|أدري|أعرف|أشعر|أريد|أحب|أكره|أرى|أسمع|أفهم|أتذكر|أنسى|أوافق|أرفض|أعدك|أعمل|أبحث|أحاول|أمضي|أذهب|أعود|أحتاج|أتمنى|آمل|أخشى|أخاف|أتساءل|أفكر)\b"
)

IBARA_AN_RE = re.compile(
    r"(?<![\u0621-\u064A])(?!.*(?:كان|كانت|يكون|تكون|كون|سيكون|ستكون|أصبح|أصبحت|صار|صارت|ليس|ليست))(?:\s*(?:هو|هي)\s+)?عبارة عن\s+"
)


def tags_signature(s):
    if not s:
        return []
    return sorted(TAG_RE.findall(s))


def apply_glossary(key, text):
    if "القدم الكاذبة" in text and key != "zcr3ghjfy1ph6mfe/dialog_lines":
        text = text.replace('"القدم الكاذبة"', "بسودوبود")
        text = text.replace("والقدم الكاذبة", "وبسودوبود")
        text = text.replace("للقدم الكاذبة", "لبسودوبود")
        text = text.replace("بالقدم الكاذبة", "ببسودوبود")
        text = text.replace("القدم الكاذبة", "بسودوبود")
    if "سودوبود" in text:
        text = re.sub(r"(?<![\u0621-\u064A])سودوبود", "بسودوبود", text)
    if "رينوتيل" in text:
        text = text.replace("رينوتيل", "رينوتل")
    if "اللوزيانية" in text:
        text = text.replace("اللوزيانية", "النورية")
    if "لوزيانية" in text:
        text = text.replace("لوزيانية", "نورية")
    if "اللوزيانيين" in text:
        text = text.replace("اللوزيانيين", "النوريين")
    if "لوزيانيين" in text:
        text = text.replace("لوزيانيين", "نوريين")
    if "اللوزياني" in text:
        text = text.replace("اللوزياني", "النوري")
    if "لوزياني" in text:
        text = text.replace("لوزياني", "نوري")
    if "الضريح" in text:
        text = text.replace("الضريح", "المزار")
    if "ضريح" in text:
        text = text.replace("ضريح", "مزار")
    if "كاسكيد" in text:
        text = text.replace("كاسكيد", "شلال")
    if "كاليدوسكوب" in text:
        text = text.replace("كاليدوسكوب", "المشكال")
    if "ماوريتو" in text:
        text = text.replace("ماوريتو", "موريتو")
    return text


def apply_tree_gender(key, text, ctx_info):
    if not ctx_info:
        return text, []
    rules = []
    spk = ctx_info.get("speaker", "")
    sg = ctx_info.get("speaker_gender", "")
    ag = ctx_info.get("addressee_gender", "")
    en = ctx_info.get("en", "") or ""
    en_l = en.lower()

    # 1. 1st-person feminine (Herschel or female NPC speaker)
    if spk == "herschel" or sg == "أنثى":
        if re.search(r"\b(i|i'm|i've|i'd|i'll)\b", en_l):
            new = P1_ADJ_RE.sub(
                lambda m: f"{m.group(1)}{m.group(2)} {ADJ_DICT[m.group(3)]}{m.group(4) or ''}",
                text,
            )
            if EN_1P_WAS_RE.search(en_l) and not EN_2P_WERE_RE.search(en_l):
                new = P1_AMBIG_RE.sub(
                    lambda m: f"{m.group(1)}{m.group(2)} {ADJ_DICT[m.group(3)]}{m.group(4) or ''}",
                    new,
                )
            if new != text:
                text = new
                rules.append("gender_1p_fem")

    # 2. 2nd-person feminine (speaking to Herschel or female NPC)
    if ag == "أنثى":
        has_you = bool(re.search(r"\byou(?:r|rs|rself|'re|'ve|'ll|'d)?\b", en_l))
        has_3p = bool(re.search(r"\b(she|her|hers|he|him|his|they|them|their|this|that)\b", en_l))
        # Safe kasra additions & 2p adjectives
        if has_you or spk != "herschel":
            is_2p_cond = bool(EN_2P_WERE_RE.search(en_l) and not EN_1P_COND_RE.search(en_l))
            def _p2_adj_repl(m):
                w = m.group(2)
                if w in ("كنت", "كنتَ", "لست", "لستَ") and not is_2p_cond and w not in ("كنتَ", "لستَ"):
                    return m.group(0)
                w_fem = "كنتِ" if w in ("كنت", "كنتَ") else ("لستِ" if w in ("لست", "لستَ") else P2_KASRA_MAP.get(w, w))
                return f"{m.group(1)}{w_fem} {ADJ_DICT[m.group(3)]}{m.group(4) or ''}"

            new = P2_ADJ_RE.sub(_p2_adj_repl, text)
            if has_you:
                if not has_3p:
                    new = P2_VERB_IND_RE.sub(
                        lambda m: f"{m.group(1)}{P2_KASRA_MAP.get(m.group(2), m.group(2))} {P2_VERB_IND[m.group(3)]}",
                        new,
                    )
                    new = P2_PURP_RE.sub(
                        lambda m: f"{m.group(1)}{P2_PURP[m.group(2)]}",
                        new,
                    )
                new = P2_SUBJ_RE.sub(
                    lambda m: f"{m.group(1)}{P2_KASRA_MAP.get(m.group(2), m.group(2))} أن {P2_SUBJ[m.group(3)]}",
                    new,
                )
            # Negative imperatives
            if re.search(r"\b(don't|do not|never|stop)\b", en_l):
                new = P2_NEG_IMP_RE.sub(
                    lambda m: f"{m.group(1)}لا {P2_NEG_IMP[m.group(2)]}",
                    new,
                )
            # Unambiguous imperatives (avoiding 3p masc past homographs like ابتسم)
            if spk != "herschel" and ("(" in text or "[" in text or en.startswith('"') or en[0:1].isupper()):
                new = P2_SAFE_IMP_RE.sub(
                    lambda m: (
                        f"{m.group(1)}{P2_SAFE_IMP[m.group(2)]}"
                        if (m.group(2) != "ابتسم" or re.search(r"\bsmile\b", en_l) and not re.search(r"\bhe smiles\b|\bsmiled\b", en_l))
                        else m.group(0)
                    ),
                    new,
                )
            # Kasra on 2p pronouns (excluding 'كنت'/'لست' ambiguously)
            if has_you and not re.search(r"\byou all\b|\byou guys\b|\byou two\b", en_l):
                def _kasra_repl(m):
                    w = m.group(1)
                    if w in ("أنت", "أنك", "كنت", "لست"):
                        if w in ("أنت", "أنك"):
                            return P2_KASRA_MAP[w]
                        return m.group(0)
                    return P2_KASRA_MAP.get(w, w)
                new = P2_KASRA_RE.sub(_kasra_repl, new)
                new = re.sub(r"(?<![\u0621-\u064A])أنتَ(?![\u0621-\u064A])", "أنتِ", new)
                new = re.sub(r"(?<![\u0621-\u064A])أنكَ(?![\u0621-\u064A])", "أنكِ", new)
                new = re.sub(r"(?<![\u0621-\u064A])كنتَ(?![\u0621-\u064A])", "كنتِ", new)
                new = re.sub(r"(?<![\u0621-\u064A])لستَ(?![\u0621-\u064A])", "لستِ", new)
            if new != text:
                text = new
                rules.append("gender_2p_fem")

    return text, rules


def apply_style_and_punct(text, ctx_info):
    rules = []
    en = (ctx_info.get("en", "") if ctx_info else "") or ""
    en_l = en.lower()

    # Remove redundant clause-initial 'أنا' before 1st-person imperfect verb
    if not any(w in en_l for w in ("*i*", "*me*", "personally", "am i", "not me", "as for me")):
        def _pro_repl(m):
            ctx_win = text[max(0, m.start() - 15):min(len(text), m.end() + 30)]
            if re.search(r"(?:^|\s)(?:لكن|أما|بينما|بل|نفسي|وحدي|وأنت|وأنا)(?:\s|$)", ctx_win):
                return m.group(0)
            return f"{m.group(1)}{m.group(2)}"
        new = PRO_REDUNDANT_RE.sub(_pro_repl, text)
        if new != text:
            text = new
            rules.append("drop_redundant_ana")

    # Clean 'عبارة عن' calque where safe (not after كان/يكون/ليس...)
    if "عبارة عن" in text:
        def _clean_ibara(s):
            parts = []
            last = 0
            for m in re.finditer(r"(?:\s*(?:هو|هي)\s+)?\bعبارة عن\s+", s):
                prefix = s[max(0, m.start() - 35):m.start()]
                if re.search(r"\b(?:كان|كانت|يكون|تكون|كون|سيكون|ستكون|أصبح|أصبحت|صار|صارت|ليس|ليست|تُعد|يُعد)\b", prefix):
                    continue
                parts.append(s[last:m.start()])
                parts.append(" " if m.start() > 0 and s[m.start() - 1] not in (" ", "\n", "—", "-") else "")
                last = m.end()
            parts.append(s[last:])
            return "".join(parts)
        new = _clean_ibara(text)
        new = re.sub(r" {2,}", " ", new)
        if new != text:
            text = new
            rules.append("clean_ibara_an")

    if "بشكل أو بآخر" in text:
        text = text.replace("بشكل أو بآخر", "بطريقة أو بأخرى")
        rules.append("clean_cliche")

    # Doubled quotes cleanup (outside code/tags)
    if text.startswith('""') and text.endswith('""') and len(text) > 4:
        text = '"' + text[2:-2] + '"'
        rules.append("fix_double_quotes")

    # Western digits (unconditional) & Arabic question mark
    new_d = text.translate(EASTERN_DIGITS)
    if new_d != text:
        text = new_d
        rules.append("western_digits")
    if AR_LETTER_RE.search(text):
        if "?" in text and "<" not in text and "http" not in text:
            text = text.replace("?", "؟")
            rules.append("arabic_qmark")

    # Never leave stray <i> tags
    if "<i>" in text or "</i>" in text:
        text = text.replace("<i>", "").replace("</i>", "")
        rules.append("strip_i_tag")

    return text, rules


def read_all_sheets_fast(path):
    """Read workbook sheets with data_only=False so strings starting with '=' are never lost."""
    wb_ro = openpyxl.load_workbook(path, read_only=True, data_only=False)
    sheet_names = list(wb_ro.sheetnames)
    sheets_data = {}
    for sname in sheet_names:
        ws = wb_ro[sname]
        sheets_data[sname] = [list(r) for r in ws.iter_rows(values_only=True)]
    wb_ro.close()
    return sheet_names, sheets_data


def safe_row(ws, row_vals):
    """Prevent openpyxl write_only mode from turning '='-prefixed text into Excel formulas."""
    if not any(isinstance(v, str) and v.startswith("=") for v in row_vals):
        return row_vals
    out = []
    for v in row_vals:
        if isinstance(v, str) and v.startswith("="):
            c = WriteOnlyCell(ws, value=v)
            c.data_type = "s"
            out.append(c)
        else:
            out.append(v)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Report counts without writing xlsx")
    ap.add_argument("--source", default=os.path.join(os.path.dirname(HERE), "ZeroParades_Translation.xlsx"))
    ap.add_argument("--game", default=r"D:\ZeroParades")
    args = ap.parse_args()

    t0 = time.time()
    ctx_path = os.path.join(args.game, "Translation", "dialogue_tree_context.json")
    missing_path = os.path.join(HERE, "missing_1267_translations.json")

    with open(ctx_path, "r", encoding="utf-8") as f:
        ctx = json.load(f)
    with open(missing_path, "r", encoding="utf-8") as f:
        missing_map = json.load(f)

    print(f"Loading workbook: {args.source}")
    sheet_names, sheets_data = read_all_sheets_fast(args.source)
    merged = sheets_data["Merged"]
    hdr = merged[0]
    col_ar = 8
    col_rule = 9
    col_key = 10
    col_en = 1
    col_spk = 6

    stats = {
        "total_rows": len(merged) - 1,
        "missing_filled": 0,
        "exact_fixes": 0,
        "glossary_fixes": 0,
        "gender_1p_fem": 0,
        "gender_2p_fem": 0,
        "style_punct_fixes": 0,
        "tag_guard_skipped": 0,
        "meta_en_filled": 0,
    }
    changelog = [["Row", "Key", "Rule", "Before", "After", "Speaker", "Addressee_Gender"]]

    for idx in range(1, len(merged)):
        row = list(merged[idx])
        while len(row) < 14:
            row.append(None)
        key = row[col_key]
        if not key:
            merged[idx] = row
            continue
        key = str(key)
        cinfo = ctx.get(key, {})

        # Fill blank English/Speaker metadata from bundle/tree if available
        if (not row[col_en]) and cinfo.get("en"):
            row[col_en] = cinfo["en"]
            stats["meta_en_filled"] += 1
        if (not row[col_spk]) and cinfo.get("speaker"):
            row[col_spk] = cinfo["speaker"]

        orig_ar = row[col_ar] if row[col_ar] is not None else ""
        ar = str(orig_ar)
        row_rules = []

        # 1. Fill missing 1267 rows
        if (not ar.strip()) and key in missing_map:
            ar = missing_map[key]
            row_rules.append("v7.3_fill_missing")
            stats["missing_filled"] += 1

        # 2. Exact manual key fixes
        if key in EXACT_KEY_FIXES and ar != EXACT_KEY_FIXES[key]:
            ar = EXACT_KEY_FIXES[key]
            row_rules.append("v7.3_exact_fix")
            stats["exact_fixes"] += 1
        elif ar.strip():
            # 3. Glossary unification
            ar_g = apply_glossary(key, ar)
            if ar_g != ar:
                ar = ar_g
                row_rules.append("v7.3_glossary")
                stats["glossary_fixes"] += 1

            # 4. Tree-aware gender rules
            ar_t, grules = apply_tree_gender(key, ar, cinfo)
            if grules:
                ar = ar_t
                row_rules.extend(grules)
                if "gender_1p_fem" in grules:
                    stats["gender_1p_fem"] += 1
                if "gender_2p_fem" in grules:
                    stats["gender_2p_fem"] += 1

            # 5. Style, pronouns, calques, punctuation
            ar_s, srules = apply_style_and_punct(ar, cinfo)
            if srules:
                ar = ar_s
                row_rules.extend(srules)
                stats["style_punct_fixes"] += 1

        # Safety guard: check placeholder / tag preservation vs source
        ref_src = str(row[col_en] or cinfo.get("de") or cinfo.get("es") or "")
        if row_rules and orig_ar and tags_signature(str(orig_ar)) != tags_signature(ar):
            if key not in EXACT_KEY_FIXES:
                ar = str(orig_ar)
                row_rules = []
                stats["tag_guard_skipped"] += 1

        if row_rules and ar != str(orig_ar):
            row[col_ar] = ar
            prev_rule = str(row[col_rule] or "").strip()
            tag = "|".join(dict.fromkeys(row_rules))
            row[col_rule] = f"{prev_rule}; {tag}".lstrip("; ") if prev_rule else tag
            changelog.append([
                idx + 1,
                key,
                tag,
                str(orig_ar)[:300],
                ar[:300],
                cinfo.get("speaker", ""),
                cinfo.get("addressee_gender", ""),
            ])

        merged[idx] = row

    print("Stats:", json.dumps(stats, ensure_ascii=False, indent=2))
    print(f"Total changed rows: {len(changelog) - 1}")

    if args.dry_run:
        print("Dry-run mode: no files written.")
        for sample in changelog[1:25]:
            print("  SAMPLE:", sample[1], sample[2], "| BEFORE:", sample[3][:55], "| AFTER:", sample[4][:55])
        return

    out_tk = os.path.join(os.path.dirname(HERE), "ZeroParades_Translation.xlsx")
    out_tr = os.path.join(args.game, "Translation", "ZeroParades_Translation.xlsx")
    os.makedirs(os.path.dirname(out_tr), exist_ok=True)

    wb_out = openpyxl.Workbook(write_only=True)
    for sname in sheet_names:
        if sname == "Change_Log_4_Tree":
            continue
        ws = wb_out.create_sheet(sname)
        for r in sheets_data[sname]:
            ws.append(safe_row(ws, r))
    ws_c4 = wb_out.create_sheet("Change_Log_4_Tree")
    for r in changelog:
        ws_c4.append(safe_row(ws_c4, r))

    tmp_out = out_tk + ".tmp.xlsx"
    wb_out.save(tmp_out)
    wb_out.close()
    os.replace(tmp_out, out_tk)
    shutil.copy2(out_tk, out_tr)

    rep_path = os.path.join(args.game, "Translation", "improvement_report.txt")
    with open(rep_path, "w", encoding="utf-8") as f:
        f.write("Zero Parades Arabic Improvement Report (v7.3)\n")
        f.write("=" * 55 + "\n")
        f.write(f"Elapsed seconds      : {time.time() - t0:.1f}\n")
        for k, v in stats.items():
            f.write(f"{k:22s}: {v}\n")
        f.write(f"total_changed_rows   : {len(changelog) - 1}\n")
        f.write(f"toolkit_xlsx         : {out_tk}\n")
        f.write(f"translation_xlsx     : {out_tr}\n")
    print(f"Wrote {out_tk}, {out_tr}, and {rep_path} in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
