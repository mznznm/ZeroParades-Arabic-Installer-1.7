#!/usr/bin/env python3
"""
inject_arabic.py - write the Arabic translation into the localization bundle (replaces one language slot).

Usage:
  python tools/inject_arabic.py --bundle <orig .bundle> --xlsx ZeroParades_English.xlsx --keys ZeroParades_keys.json
         [--slot de] [--column C] [--mode visual|logical|raw] [--out-dir patch_out] [--catalog catalog.bin]

What it does
  1. reads the translated column (default C = Arabic of raw English; D = Arabic of clean English) row by row,
     row N of the sheet <-> key in ZeroParades_keys.json
  2. repairs strings that lost {0}/{1} placeholders (REPAIRS below), then shapes + reorders Arabic (arabic_text.py)
  3. re-serializes <slot>LocalizationTable.m_values (keys untouched; keys with no translation keep the original text)
  4. fixes the object table / SerializedFile header, writes a valid UnityFS bundle with UNCOMPRESSED blocks
  5. (optional) writes a patched catalog.bin: CRC=0 and the new bundle size
Everything is verified by re-reading the output with ufs.py (other objects must be byte-identical).
"""
import argparse, json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ufs
import arabic_text

# Excel row -> corrected Arabic (translator replaced the {n} placeholder by a number in these rows)
REPAIRS = {
    629: 'نقاط المهارة المكتسبة: +{0}{1}',
    724: 'زيادة بنسبة {0}% على مكافآت نقاط الخبرة',
    727: 'زيادة سرعة الحركة بنسبة {0}%',
    1366: 'اليسار: {0}% اليمين: {1}%',
    1513: 'يخفض الضغط بنسبة {0}%',
}
# same repairs by KEY (used with the multi-sheet workbook)
REPAIRS_BY_KEY = {
    'dialogue/gained_skill_point': REPAIRS[629],
    'effects/thought_effect_equippedXp': REPAIRS[724],
    'effects/thought_effect_movementSpeed': REPAIRS[727],
    'menu/settings_panning_format': REPAIRS[1366],
    'statuses/dossier_restful_sleep': REPAIRS[1513],
}


def pad(n, a): return (n + a - 1) // a * a


def ser_strings(vals):
    out = bytearray(struct.pack('<i', len(vals)))
    for s in vals:
        b = s.encode('utf-8')
        out += struct.pack('<I', len(b)) + b + b'\0' * (pad(len(b), 4) - len(b))
    return bytes(out)


def read_header(path):
    d = open(path, 'rb').read(512)
    r = ufs.R(d, True)
    r.cstr(); ver = r.u32(); v1 = r.cstr(); v2 = r.cstr()
    r.i64(); r.u32(); r.u32(); flags = r.u32()
    return ver, v1, v2, flags


def blockinfo_hash(path):
    d = open(path, 'rb').read()
    r = ufs.R(d, True)
    r.cstr(); r.u32(); r.cstr(); r.cstr(); r.i64(); csz = r.u32(); usz = r.u32(); fl = r.u32()
    r.align(16)
    bi = r.raw(csz)
    bi = bi if (fl & 0x3f) == 0 else ufs.lz4_block(bi, usz)
    return bi[:16]


def write_bundle(path, cab_name, data, ver, v1, v2, flags, bhash):
    total = len(data)
    nodes = struct.pack('>qqI', 0, total, 4) + cab_name.encode() + b'\0'
    bi = bhash + struct.pack('>I', 1) + struct.pack('>IIH', total, total, 0) + struct.pack('>I', 1) + nodes
    nf = (flags & ~0x3f) | 0                      # block info stored uncompressed
    head = b'UnityFS\0' + struct.pack('>I', ver) + v1.encode() + b'\0' + v2.encode() + b'\0'
    fixed = 8 + 4 + 4 + 4                        # size(i64) + csz + usz + flags
    pos = len(head) + fixed
    p1 = pad(pos, 16) - pos
    pos2 = pos + p1 + len(bi)
    p2 = (pad(pos2, 16) - pos2) if (nf & 0x200) else 0
    size = pos2 + p2 + total
    out = bytearray(head)
    out += struct.pack('>qIII', size, len(bi), len(bi), nf)
    out += b'\0' * p1 + bi + b'\0' * p2 + data
    assert len(out) == size
    open(path, 'wb').write(out)
    return size


def find_values_span(types, ti, obj):
    """byte range of m_data.m_values inside the object, using the type tree"""
    nodes = types[ti][1]
    r = ufs.R(obj)
    k = 1
    start = end = None
    while k < len(nodes):
        nd = nodes[k]
        if nd.level != 1:
            k += 1
            continue
        if nd.name == 'm_data':
            j = k + 1
            while j < len(nodes) and nodes[j].level > 1:
                if nodes[j].level == 2:
                    if nodes[j].name == 'm_values':
                        start = r.p
                    v, e = ufs.read_val(r, nodes, j)
                    if nodes[j].name == 'm_values':
                        end = r.p
                    j = e
                else:
                    j += 1
            k = j
            if nd.meta & 0x4000: r.align(4)
        else:
            v, k = ufs.read_val(r, nodes, k)
    return start, end


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', required=True); ap.add_argument('--xlsx', default=None); ap.add_argument('--keys', required=True)
    ap.add_argument('--slot', default='de'); ap.add_argument('--column', default='C', choices=['C', 'D'])
    ap.add_argument('--mode', default='visual', choices=['visual', 'logical', 'raw'])
    ap.add_argument('--out-dir', default='patch_out'); ap.add_argument('--catalog')
    ap.add_argument('--wrap-config', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wrap_config.json'),
                    help='line-wrapping widths per section (visual mode); use --no-wrap to disable')
    ap.add_argument('--no-wrap', action='store_true')
    ap.add_argument('--translations-json', help='JSON {key: Arabic}; bypasses --xlsx (e.g. when the final text lives in a merged workbook)')
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)

    wbk = None
    if not a.translations_json:
        import openpyxl
        wbk = openpyxl.load_workbook(a.xlsx, read_only=True)
    col = 2 if a.column == 'C' else 3
    kmap = json.load(open(a.keys, encoding='utf8'))['rows']
    sheets = {}
    tr = {}
    key_sheet = {}
    key_speaker = {}
    if a.translations_json:
        tj = json.load(open(a.translations_json, encoding='utf8'))
        for m in kmap:
            t = (tj.get(m['key']) or '').strip()
            if t: tr[m['key']] = t
            key_sheet[m['key']] = m.get('sheet', 'Texts')
            key_speaker[m['key']] = m.get('speaker', '')
        kmap = []
    for m in kmap:
        sh = m.get('sheet', 'Texts')                      # single-sheet workbook: sheet 'Texts'; sections workbook: per-sheet
        if sh not in sheets: sheets[sh] = list(wbk[sh].iter_rows(values_only=True))
        rows = sheets[sh]
        r = m['row']
        t = (rows[r - 1][col] or '').strip() if r - 1 < len(rows) and len(rows[r - 1]) > col else ''
        if 'sheet' not in m and r in REPAIRS: t = REPAIRS[r]
        if m['key'] in REPAIRS_BY_KEY: t = REPAIRS_BY_KEY[m['key']]
        if t: tr[m['key']] = t
        key_sheet[m['key']] = sh
        key_speaker[m['key']] = m.get('speaker', '')
    print('translations read:', len(tr))

    files, nodes, blocks, flags_b, ver_b = ufs.load_bundle(a.bundle)
    cab = list(files)[0]
    data = files[cab]
    sv, types, objs, reft = ufs.parse_serialized(data)
    pos = list(ufs.OBJ_POS)
    target = None
    for i, (pid, off, sz, ti) in enumerate(objs):
        cid, tn = types[ti]
        if cid != 114 or not tn: continue
        if 'm_languageCode' not in {n.name for n in tn}: continue
        r = ufs.R(data[off:off + sz])
        v, _ = ufs.read_val(r, tn, 0)
        if v['m_Name'] == f'{a.slot}LocalizationTable':
            target = (i, v)
    assert target, 'slot not found'
    i, v = target
    pid, off, sz, ti = objs[i]
    keys = v['m_data']['m_keys']['Array']
    old_vals = v['m_data']['m_values']['Array']
    wcfg = json.load(open(a.wrap_config, encoding='utf8')) if (a.mode == 'visual' and not a.no_wrap) else None
    def prep(t, sheet, speaker='', key=''):
        if wcfg is not None: return arabic_text.prepare_entry(t, wcfg, sheet, speaker, key)
        return arabic_text.prepare(t, a.mode)
    LNAMES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'language_names.json'), encoding='utf8'))
    LANGKEY = 'menu/settings_option_language_german'
    lang_over = {LANGKEY: LNAMES['arabic_name']}
    if LNAMES.get('keep_native_names'):
        lang_over['menu/settings_option_language_english'] = 'English'
        lang_over['menu/settings_option_language_spanish'] = 'Español (latino)'
    TEXT_OVR = {}
    if os.path.exists(a.wrap_config):
        TEXT_OVR = {k: v for k, v in json.load(open(a.wrap_config, encoding='utf8')).get('text_overrides', {}).items() if not k.startswith('_')}
    new_vals, used = [], 0
    for k, ov in zip(keys, old_vals):
        t = lang_over.get(k) or TEXT_OVR.get(k) or tr.get(k)
        if k in lang_over and not any(arabic_text._is_arabic(c) for c in t):
            new_vals.append(t); used += 1                    # Latin language names stay raw (no bidi)
        elif t:
            new_vals.append(prep(t, key_sheet.get(k, 'Texts'), key_speaker.get(k, ''), k)); used += 1
        else:
            new_vals.append(ov)
    print(f'slot {a.slot}: {used} Arabic strings, {len(keys) - used} kept original')

    obj = data[off:off + sz]
    s0, s1 = find_values_span(types, ti, obj)
    assert ser_strings(old_vals) == obj[s0:s1], 'span/serialization mismatch'
    new_obj = obj[:s0] + ser_strings(new_vals) + obj[s1:]
    old_end = off + pad(sz, 8)
    delta = pad(len(new_obj), 8) - pad(sz, 8)
    new = bytearray(data[:off]) + new_obj + b'\0' * (pad(len(new_obj), 8) - len(new_obj)) + data[old_end:]
    le = '<' if data[16] == 0 else '>'                   # byte order of the metadata body (header fields stay big-endian)
    hdr = ufs.R(bytes(data[:64]), True)
    hdr.u32(); hdr.u32(); hdr.u32(); hdr.u32(); hdr.u8(); hdr.raw(3); hdr.u32(); hdr.i64(); data_off = hdr.i64()
    struct.pack_into(le + 'I', new, pos[i][1], len(new_obj))
    for j, (pj, offj, szj, tij) in enumerate(objs):
        if j != i and offj >= old_end:
            struct.pack_into(le + 'q', new, pos[j][0], offj - data_off + delta)
    struct.pack_into('>q', new, 24, len(new))            # SerializedFile fileSize (v22 header, big-endian)
    new = bytes(new)

    # ---- language list: other tables + the English text stored in the dialogue database ----
    import bundle_edit as be
    changed = {i}
    ar_vis = arabic_text.prepare(LNAMES['arabic_name'], 'visual') if any(arabic_text._is_arabic(c) for c in LNAMES['arabic_name']) else LNAMES['arabic_name']
    for slot in ('es_mx', 'ru', 'zh_cn'):
        sv_, t_, o_, _r = ufs.parse_serialized(new)
        for j, (pid_, off_, sz_, ti_) in enumerate(o_):
            cid_, tn_ = t_[ti_]
            if cid_ == 114 and tn_ and any(n.name == 'm_languageCode' for n in tn_):
                v_, _x = ufs.read_val(ufs.R(new[off_:off_ + sz_]), tn_, 0)
                if v_['m_Name'] == f'{slot}LocalizationTable':
                    ks_ = v_['m_data']['m_keys']['Array']; vs_ = v_['m_data']['m_values']['Array']
                    if LANGKEY in ks_:
                        vs_[ks_.index(LANGKEY)] = ar_vis
                        o2 = new[off_:off_ + sz_]; q0, q1 = find_values_span(t_, ti_, o2)
                        new = be.replace_object(new, j, o2[:q0] + ser_strings(vs_) + o2[q1:]); changed.add(j)
                    break
    sv_, t_, o_, _r = ufs.parse_serialized(new)
    for j, (pid_, off_, sz_, ti_) in enumerate(o_):
        cid_, tn_ = t_[ti_]
        if cid_ == 114 and tn_ and any(n.name == 'm_flows' for n in tn_):
            ob = new[off_:off_ + sz_]
            rec = lambda txt: struct.pack('<I', len(txt.encode())) + txt.encode() + b'\0' * (pad(len(txt.encode()), 4) - len(txt.encode()))
            old_rec = rec('Deutsch')
            assert ob.count(old_rec) == 1, 'DB string Deutsch not unique'
            new = be.replace_object(new, j, ob.replace(old_rec, rec(ar_vis))); changed.add(j)
            print('language option renamed in menu table + database text')
            break

    ver, v1, v2, flags = read_header(a.bundle)
    out_bundle = os.path.join(a.out_dir, os.path.basename(a.bundle))
    size = write_bundle(out_bundle, cab, new, ver, v1, v2, flags, blockinfo_hash(a.bundle))
    print('bundle written:', out_bundle, size, 'bytes')

    # ---- verification: re-read and compare ----
    f2, *_ = ufs.load_bundle(out_bundle)
    d2 = f2[cab]
    sv2, types2, objs2, _r = ufs.parse_serialized(d2)
    assert len(objs2) == len(objs)
    for j, ((p1, o1, s1_, t1), (p2, o2, s2_, t2)) in enumerate(zip(objs, objs2)):
        assert p1 == p2 and t1 == t2
        if j == i:
            assert d2[o2:o2 + s2_] == new_obj
        elif j in changed:
            pass
        else:
            assert data[o1:o1 + s1_] == d2[o2:o2 + s2_], f'object {j} differs'
    r = ufs.R(d2[objs2[i][1]:objs2[i][1] + objs2[i][2]])
    v2_, _ = ufs.read_val(r, types2[objs2[i][3]][1], 0)
    assert v2_['m_data']['m_keys']['Array'] == keys and v2_['m_data']['m_values']['Array'] == new_vals
    print('verification OK: all other objects byte-identical, table re-read matches')

    if a.catalog:
        import subprocess
        outc = os.path.join(a.out_dir, 'catalog.bin')
        subprocess.check_call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'patch_catalog_crc.py'),
                               '--catalog', a.catalog, '--bundle', out_bundle, '--old-size', str(os.path.getsize(a.bundle)), '--out', outc])
    json.dump({'slot': a.slot, 'mode': a.mode, 'column': a.column, 'arabic_strings': used, 'kept_original': len(keys) - used, 'bundle_size': size},
              open(os.path.join(a.out_dir, 'inject_report.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
