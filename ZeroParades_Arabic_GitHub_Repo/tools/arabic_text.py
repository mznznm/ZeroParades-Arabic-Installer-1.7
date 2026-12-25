"""
arabic_text.py - dependency-free Arabic shaping + simplified bidi (visual order) for TextMeshPro.

TextMeshPro does NOT join Arabic letters and draws left-to-right, so the text must be:
  1. shaped: letters replaced by Arabic Presentation Forms (U+FB50..FDFF, U+FE70..FEFF)
  2. reordered to visual order (right-to-left text reversed; Latin/digits/protected tokens kept LTR)
Forms are built from the Unicode database (unicodedata), no external libraries.

Public API:  prepare(text, mode='visual') -> str
  mode 'visual'  : shaped + reordered (use when the game does no RTL handling)
  mode 'logical' : shaped only (use if the game/plugin reverses by itself)
  mode 'raw'     : unchanged
Protected tokens ({0}, <color=..>, </color>) are kept intact and left-to-right.
Diacritics (harakat) are removed: reversed zero-width marks would land on the wrong letter in TMP.
"""
import re
import unicodedata

PROTECT = re.compile(r'\{\d+\}|</?color[^>]*>|</?(?:b|i|u|size|sprite|link)[^>]*>')
DIACRITICS = re.compile('[\u064b-\u065f\u0670\u06d6-\u06ed\u0610-\u061a]')
# Arabic-Indic (U+0660..0669) and Persian (U+06F0..06F9) digits -> plain 0-9 (+ their separators), so numbers are always Western digits
_DIGITS = {**{0x0660 + i: 0x30 + i for i in range(10)}, **{0x06F0 + i: 0x30 + i for i in range(10)},
           0x066B: ord('.'), 0x066C: ord(','), 0x066A: ord('%')}


def normalize_digits(text):
    return text.translate(_DIGITS)


def _clean(text):
    """remove diacritics and unify digits (idempotent)"""
    return normalize_digits(DIACRITICS.sub('', text))


MIRROR = {'(': ')', ')': '(', '[': ']', ']': '[', '{': '}', '}': '{', '<': '>', '>': '<', '\u00ab': '\u00bb', '\u00bb': '\u00ab', '\u2039': '\u203a', '\u203a': '\u2039'}

FORMS = {}      # base char -> {'isolated':, 'initial':, 'medial':, 'final':}
LIGS = {}       # (0644, alef-variant) -> {'isolated':, 'final':}
for cp in list(range(0xFB50, 0xFDFF)) + list(range(0xFE70, 0xFEFF)):
    d = unicodedata.decomposition(chr(cp))
    m = re.match(r'<(isolated|initial|medial|final)> ([0-9A-F ]+)$', d)
    if not m:
        continue
    base = [int(x, 16) for x in m.group(2).split()]
    if len(base) == 1:
        FORMS.setdefault(chr(base[0]), {})[m.group(1)] = chr(cp)
    elif len(base) == 2 and base[0] == 0x0644 and base[1] in (0x0622, 0x0623, 0x0625, 0x0627):
        LIGS.setdefault((chr(base[0]), chr(base[1])), {})[m.group(1)] = chr(cp)
FORMS['\u0640'] = {k: '\u0640' for k in ('isolated', 'initial', 'medial', 'final')}   # tatweel joins both sides

DUAL = {c for c, f in FORMS.items() if 'initial' in f and 'medial' in f}      # joins to previous and next
JOINS_PREV = {c for c, f in FORMS.items() if 'final' in f}                    # can connect to a preceding letter


def _is_arabic(ch):
    o = ord(ch)
    return 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0xFB50 <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFF


def _shape_run(s):
    """Shape a string that contains no protected tokens."""
    out = []
    n = len(s)
    i = 0
    prev_dual = False        # previous output letter connects forward
    while i < n:
        c = s[i]
        if c not in FORMS:
            out.append(c)
            prev_dual = False
            i += 1
            continue
        # lam + alef ligature
        if c == '\u0644' and i + 1 < n and (c, s[i + 1]) in LIGS:
            lig = LIGS[(c, s[i + 1])]
            if prev_dual and 'final' in lig:
                out.append(lig['final'])
            else:
                out.append(lig.get('isolated', lig.get('final')))
            prev_dual = False
            i += 2
            continue
        f = FORMS[c]
        nxt = s[i + 1] if i + 1 < n else ''
        next_joins = c in DUAL and nxt in JOINS_PREV and nxt in FORMS
        prev_joins = prev_dual and c in JOINS_PREV
        if prev_joins and next_joins:
            form = f.get('medial', f.get('final', f['isolated']))
        elif prev_joins:
            form = f.get('final', f['isolated'])
        elif next_joins:
            form = f.get('initial', f['isolated'])
        else:
            form = f.get('isolated', c)
        out.append(form)
        prev_dual = next_joins
        i += 1
    return ''.join(out)


def shape(text):
    text = _clean(text)
    parts, pos = [], 0
    for m in PROTECT.finditer(text):
        parts.append(('t', text[pos:m.start()]))
        parts.append(('p', m.group(0)))
        pos = m.end()
    parts.append(('t', text[pos:]))
    return [(k, _shape_run(v) if k == 't' else v) for k, v in parts if v]


def _visual(parts):
    # classify characters
    chars = []   # (char, type)
    for k, v in parts:
        if k == 'p':
            chars.extend((ch, 'L') for ch in v)       # protected token: atomic LTR (kept as one run via marker below)
            continue
        for ch in v:
            if _is_arabic(ch):
                chars.append((ch, 'R'))
            elif ch.isalnum() or ch == '_':
                chars.append((ch, 'L'))
            else:
                chars.append((ch, 'N'))
    n = len(chars)
    res = [t for _, t in chars]
    # a bracket pair that encloses ONLY left-to-right content (e.g. "[{0}]" or "(John)") is part of that LTR run:
    # otherwise the opening bracket after an Arabic word was resolved as right-to-left and landed on the wrong side
    PAIRS = {'(': ')', '[': ']', '{': '}'}
    for i in range(n):
        ch = chars[i][0]
        if res[i] == 'N' and ch in PAIRS and i + 1 < n and res[i + 1] == 'L' and chars[i][1] == 'N':
            depth, j = 0, i
            while j < n:
                cj = chars[j][0] if chars[j][1] == 'N' else ''
                if cj == ch: depth += 1
                elif cj == PAIRS[ch]:
                    depth -= 1
                    if depth == 0: break
                j += 1
            if j < n and res[j - 1] == 'L' and all(res[q] != 'R' for q in range(i, j + 1)):
                res[i] = 'L'; res[j] = 'L'
    # resolve neutrals
    i = 0
    while i < n:
        if res[i] == 'N':
            j = i
            while j < n and res[j] == 'N':
                j += 1
            left = res[i - 1] if i > 0 else 'R'
            right = res[j] if j < n else 'R'
            t = 'L' if (left == 'L' and right == 'L') else 'R'
            for q in range(i, j):
                res[q] = t
            i = j
        else:
            i += 1
    runs = []
    for (ch, _), t in zip(chars, res):
        if runs and runs[-1][0] == t:
            runs[-1][1].append(ch)
        else:
            runs.append([t, [ch]])
    out = []
    for t, cs in reversed(runs):
        if t == 'R':
            out.extend(MIRROR.get(c, c) for c in reversed(cs))
        else:
            out.extend(cs)
    return ''.join(out)


def prepare(text, mode='visual'):
    if mode == 'raw':
        return text
    lines = text.split('\n')
    res = []
    for line in lines:
        parts = shape(line)
        if mode == 'logical':
            res.append(''.join(v for _, v in parts))
        else:
            res.append(_visual(parts))
    return '\n'.join(res)


if __name__ == '__main__':
    import sys
    for s in sys.argv[1:] or ['مرحبا بالعالم', 'قميص رسمي أساسي', 'نقاط الخبرة: +{0}%', 'اضغط E للتفاعل']:
        print(s, '->', prepare(s), '|', prepare(s, 'logical'))


# ---------------------------------------------------------------------------------------------
# Line wrapping (data-side replacement for runtime line reordering)
# TMP wraps a pre-reversed (visual) string from its START, so the first screen line would hold the END of
# the sentence (reading order of lines becomes bottom-to-top). Libraries such as ArabicTextSupport ("Auto Line
# Wrap") or XUnityArabicTranslator ("LineReorderer"/AutoLineWidth) fix this by measuring and wrapping themselves.
# We do the same OFFLINE: cut the LOGICAL text into lines that fit a conservative width W (in em), convert each
# line to visual order separately and join with explicit '\n' (top line = start of the sentence).
# ---------------------------------------------------------------------------------------------
import json as _json
import os as _os

_METRICS = None


def _adv():
    global _METRICS
    if _METRICS is None:
        p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'font_metrics.json')
        d = _json.load(open(p))
        _METRICS = (d['adv'], d['default'])
    return _METRICS


def em_width(shaped):
    adv, dflt = _adv()
    return sum(adv.get(str(ord(c)), dflt) for c in shaped)


def _word_em(word):
    if PROTECT.fullmatch(word):
        return 2.0 if word.startswith('{') else 0.0
    return em_width(_shape_run(word)) if not PROTECT.search(word) else sum(
        (2.0 if p.startswith('{') else (0.0 if p.startswith('<') else em_width(_shape_run(p)))) for p in re.split('(' + PROTECT.pattern + ')', word) if p)


def wrap_logical(text, width_em):
    """greedy word wrap of LOGICAL text; returns list of logical lines"""
    text = _clean(text)
    out = []
    space = em_width(' ')
    for para in text.split('\n'):
        words = para.split(' ')
        line, w = [], 0.0
        for wd in words:
            if wd == '':
                continue
            ww = _word_em(wd)
            if line and w + space + ww > width_em:
                out.append(' '.join(line)); line, w = [wd], ww
            else:
                w = w + (space if line else 0) + ww
                line.append(wd)
        out.append(' '.join(line))
    return out


def line_em(text):
    """accurate width (em) of a logical line: sum of per-word widths + spaces (same measure as wrap_logical)"""
    words = [w for w in _clean(text).split(' ') if w]
    if not words:
        return 0.0
    return sum(_word_em(w) for w in words) + em_width(' ') * (len(words) - 1)


def prepare_wrapped(text, cfg):
    """cfg: {'bands': [[upto_em, width_em_or_None], ...]}  -> visual string with explicit line breaks"""
    total = line_em(text.replace('\n', ' '))
    width = None
    for upto, w in cfg['bands']:
        if total <= upto:
            width = w
            break
    if width is None and '\n' not in text:
        return prepare(text, 'visual')
    lines = wrap_logical(text, width or 1e9)
    return '\n'.join(prepare(l, 'visual') for l in lines)


# ---------------------------------------------------------------------------------------------
# Per-entry preparation (sheet / speaker / key aware): width bands per speaker, optional right alignment
# ---------------------------------------------------------------------------------------------
def load_wrap_config(path):
    return _json.load(open(path, encoding='utf8'))


def cfg_for(wcfg, sheet, speaker='', key=''):
    """width bands for one entry: a key-suffix override wins (boxes with their own width, e.g. the skill popup), then a speaker override,
    then the longest matching sheet prefix, then the default"""
    tail = (key or '').rsplit('/', 1)[-1].rsplit('.', 1)[-1]
    ko = (wcfg.get('key_suffix_bands') or {}).get(tail)
    if ko and 'bands' in ko:
        return ko
    sp = (wcfg.get('speakers') or {}).get(speaker or '')
    if sp and 'bands' in sp:
        return sp
    best = None
    for pref in wcfg['sheets']:
        if (sheet or '').startswith(pref) and (best is None or len(pref) > len(best)):
            best = pref
    return wcfg['sheets'][best] if best else wcfg['default']


def align_wanted(wcfg, key, speaker=''):
    ra = wcfg.get('right_align') or {}
    if not ra.get('enabled'):
        return False
    if (speaker or '') in set(ra.get('exclude_speakers', [])):
        return False
    tail = (key or '').rsplit('/', 1)[-1].rsplit('.', 1)[-1]
    return tail in set(ra.get('key_suffixes', []))


def prepare_entry(text, wcfg, sheet='Texts', speaker='', key=''):
    """LOGICAL Arabic -> string for the game: shaped, visual order, wrapped at the width for this entry, optionally right-aligned.
    TextMeshPro draws the pre-reversed lines left-aligned, so for Arabic we wrap the text in <align=right> (the tags are rich text, the same
    mechanism the game already uses for <color>)."""
    out = prepare_wrapped(text, cfg_for(wcfg, sheet, speaker, key))
    if align_wanted(wcfg, key, speaker):
        ra = wcfg['right_align']
        out = ra.get('open', '<align=right>') + out + ra.get('close', '</align>')
    return out
