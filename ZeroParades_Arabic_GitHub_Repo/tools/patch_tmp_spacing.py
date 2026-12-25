#!/usr/bin/env python3
"""
patch_tmp_spacing.py - remove letter spacing that breaks Arabic joining in Unity/TextMeshPro bundles.

What is patched (every edit is SAME-SIZE, in place, so no object offsets change):
  1) every positive TMP m_characterSpacing float                    -> 0.0
  2) every positive 'CharacterSpacing' float of the game's FONT STYLE presets (Name/Headline/Title/Detail ... Font Style, every language
     and the dyslexic lists): the game copies these into TMP at run time, so zeroing TMP alone is not enough          -> 0.0
  3) every positive  <cspace=N>  rich-text tag inside any string      -> digits replaced by 0 (<cspace=2> -> <cspace=0>)
(m_applySpacingFromFontSizeType is NOT touched any more: it belongs to LayoutGroup spacing, not to letter spacing.)
Negative spacing (-1) is left alone (harmless overlap).  <mspace=..> tags are only counted and reported, never edited.

Big bundles use block mode: only the 128 KB blocks that contain an edit are rewritten (stored uncompressed), all other
blocks keep their original LZ4 bytes, so the file stays close to its original size.  The source file is memory-mapped, never fully loaded.

Usage: python tools/patch_tmp_spacing.py --bundles A.bundle B.bundle ... [--out-dir spacing_out] [--catalog catalog.bin] [--blocks] [--dry-run]
  --catalog : also zero the CRC and update the recorded size of every patched bundle (written to <out-dir>/catalog.bin)
  --blocks  : block mode (for big bundles)        --dry-run : only report, write nothing
"""
import argparse, bisect, mmap, os, re, struct, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ufs, bundle_edit as be

MB = 1048576
PATCH_LAYOUT_SWITCH = False      # m_applySpacingFromFontSizeType lives on LayoutGroup components (gap between UI items) - leave it alone


class BundleError(Exception):
    pass


def _pad16(n):
    return (n + 15) // 16 * 16


def free_ram_mb():
    """free physical RAM in MB, or None if it cannot be determined"""
    try:
        if os.name == 'nt':
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong), ('ullTotalPhys', ctypes.c_ulonglong),
                            ('ullAvailPhys', ctypes.c_ulonglong), ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                            ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
            m = MS(); m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return int(m.ullAvailPhys // MB)
        return int(os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') // MB)
    except Exception:
        return None


def new_stats():
    return {'count': 0, 'floats': 0, 'flags': 0, 'cspace': 0, 'mspace': 0, 'serialized': 0, 'non_serialized': 0,
            'failed': [], 'blocks': 0, 'touched': 0, 'size_in': 0, 'size_out': 0, 'seconds': 0.0}


def describe(st):
    s = (f"{st['floats']} spacing floats (TMP + font styles), {st['flags']} layout switches, {st['cspace']} <cspace> tags; "
         f"{st['serialized']} serialized files scanned, {st['non_serialized']} non-serialized skipped, {len(st['failed'])} FAILED; "
         f"{st['touched']}/{st['blocks']} blocks rewritten")
    if st['mspace']:
        s += f"; NOTE {st['mspace']} <mspace> tags found (not edited)"
    return s


# ---------------------------------------------------------------------------------------------- finding edits
def style_spacing_offsets(types, ti, obj):
    """object-relative offsets of every positive float named CharacterSpacing anywhere inside one MonoBehaviour (nested arrays included)"""
    hits = []
    orig = ufs.read_val

    def w(r, nodes, i):
        nd = nodes[i]; p0 = r.p
        v, j = orig(r, nodes, i)
        if nd.name == 'CharacterSpacing' and nd.type == 'float' and isinstance(v, float) and v > 0:
            hits.append(p0)
        return v, j
    nodes = types[ti][1]
    ufs.read_val = w
    try:
        r = ufs.R(obj); k = 1
        while k < len(nodes):
            if nodes[k].level != 1:
                k += 1; continue
            v, k = ufs.read_val(r, nodes, k)
    finally:
        ufs.read_val = orig
    return hits


def find_patches(data):
    """list of (node-relative offset, new bytes) inside one SerializedFile:
       1) every positive TMP m_characterSpacing float -> 0.0      2) every positive font-style CharacterSpacing float -> 0.0
       (3) optional, off by default: m_applySpacingFromFontSizeType == 1 -> 0)"""
    sv, types, objs, reft = ufs.parse_serialized(data)
    names = {i: {n.name for n in nodes} for i, (cid, nodes) in enumerate(types) if cid == 114 and nodes}
    tmp = {i for i, nm in names.items() if {'m_characterSpacing', 'm_text'} <= nm}
    flg = {i for i, nm in names.items() if 'm_applySpacingFromFontSizeType' in nm} if PATCH_LAYOUT_SWITCH else set()
    sty = {i for i, (cid, nodes) in enumerate(types) if cid == 114 and nodes and any(n.name == 'CharacterSpacing' and n.type == 'float' for n in nodes)}
    out = []
    for pid, off, sz, ti in objs:
        if ti in tmp:
            obj = data[off:off + sz]
            s0, s1 = be.find_field_span(types, ti, obj, 'm_characterSpacing')
            if s0 is not None and s1 - s0 == 4 and struct.unpack_from('<f', obj, s0)[0] > 0:
                out.append((off + s0, struct.pack('<f', 0.0)))
        if ti in sty:
            for p in style_spacing_offsets(types, ti, data[off:off + sz]):
                out.append((off + p, struct.pack('<f', 0.0)))
        if ti in flg:
            obj = data[off:off + sz]
            s0, s1 = be.find_field_span(types, ti, obj, 'm_applySpacingFromFontSizeType')
            if s0 is not None and obj[s0] == 1:
                out.append((off + s0, b'\x00'))
    return out


_CSPACE = re.compile(rb'(<cspace\s*=\s*["\']?\+?)(\d+\.?\d*|\.\d+)', re.I)


def find_text_patches(data):
    """positive <cspace=N> rich-text tags in ANY string of the node (works even where the type tree cannot be parsed):
       the digits 1-9 of N become 0, so the byte length never changes"""
    if b'cspace' not in data and b'CSPACE' not in data:
        return []
    out = []
    for m in _CSPACE.finditer(data):
        num = m.group(2)
        new = re.sub(rb'[1-9]', b'0', num)
        if new != num:
            out.append((m.start(2), new))
    return out


def _scan_node(stream, node, st):
    """edits for one bundle node as (stream-absolute offset, new bytes) list; updates stats st"""
    no, ns, nf, name = node
    if name.endswith(('.resS', '.resource')) or ns < 64:
        return []
    if no < 0 or no + ns > len(stream):
        st['failed'].append((name, 'node lies outside the decompressed data'))
        return []
    if ns > 16 * MB:
        print(f'  scanning {name} ({ns // MB} MB) ...')
    with memoryview(stream) as mv:
        data = bytes(mv[no:no + ns])
    if data[:4] == b'Unit':
        st['non_serialized'] += 1
        return []
    offs = []
    try:
        offs = find_patches(data)
        st['serialized'] += 1
    except Exception as ex:
        if 'endian' in str(ex):
            st['non_serialized'] += 1
        else:
            st['failed'].append((name, repr(ex)[:200]))
    txt = find_text_patches(data)
    if b'mspace' in data:
        st['mspace'] += len(re.findall(rb'<mspace', data, re.I))
    st['floats'] += sum(1 for o, b in offs if len(b) == 4)
    st['flags'] += sum(1 for o, b in offs if len(b) == 1)
    st['cspace'] += len(txt)
    return [(no + o, b) for o, b in offs + txt]


# ---------------------------------------------------------------------------------------------- UnityFS container
def read_layout(mm):
    """parse a UnityFS header + block table from a bytes-like (mmap) object"""
    r = ufs.R(bytes(mm[:512]), True)
    if r.cstr() != 'UnityFS':
        raise BundleError('not a UnityFS bundle')
    ver = r.u32(); v1 = r.cstr(); v2 = r.cstr()
    size = r.i64(); csz = r.u32(); usz = r.u32(); flags = r.u32()
    pos = _pad16(r.p) if ver >= 7 else r.p
    if (flags & 0x3f) not in (0, 2, 3):
        raise BundleError(f'unsupported block-info compression type {flags & 0x3f} (only none / LZ4 / LZ4HC are supported)')
    if flags & 0x80:                                   # block info stored at the END of the file
        bi = bytes(mm[len(mm) - csz:]); data_pos = pos
    else:
        bi = bytes(mm[pos:pos + csz]); data_pos = pos + csz
    if flags & 0x3f:
        bi = ufs.lz4_block(bi, usz)
    br = ufs.R(bi, True); bhash = br.raw(16)
    blocks = [(br.u32(), br.u32(), br.u16()) for _ in range(br.u32())]
    nodes = [(br.i64(), br.i64(), br.u32(), br.cstr()) for _ in range(br.u32())]
    if flags & 0x200:
        data_pos = _pad16(data_pos)
    return {'ver': ver, 'v1': v1, 'v2': v2, 'size': size, 'flags': flags, 'bhash': bhash, 'blocks': blocks,
            'nodes': nodes, 'data_pos': data_pos, 'total': sum(b[0] for b in blocks)}


def _decompress(mm, L, progress):
    blocks = L['blocks']
    stream = bytearray(L['total'])
    pos, p0, spans, starts = L['data_pos'], 0, [], []
    step, t0 = max(1, len(blocks) // 10), time.time()
    for i, (us, cs, fl) in enumerate(blocks):
        t = fl & 0x3f
        if t not in (0, 2, 3):
            raise BundleError(f'block {i}: unsupported compression type {t} (LZMA bundles are not supported)')
        if pos + cs > len(mm):
            raise BundleError(f'block {i} runs past the end of the file (truncated bundle?)')
        c = mm[pos:pos + cs]
        d = c if t == 0 else ufs.lz4_block(c, us)
        if len(d) != us:
            raise BundleError(f'block {i}: decompressed to {len(d)} bytes, expected {us}')
        stream[p0:p0 + us] = d
        spans.append((pos, cs)); starts.append(p0); pos += cs; p0 += us
        if i and i % step == 0:
            progress(f'  decompressed {i * 100 // len(blocks)}% ({int(time.time() - t0)}s)')
    return stream, spans, starts


def patch_bundle_blocks(src, dst, progress=print):
    """Block-level patch of bundle `src`. Writes `dst` (only if something was patched and dst is not None; dst=None is a dry run)
    and re-reads it for a structural check. Returns the stats dict (see new_stats / describe)."""
    t0 = time.time()
    st = new_stats(); st['size_in'] = os.path.getsize(src)
    with open(src, 'rb') as f:
        mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            _patch(mm, dst, progress, st)
        finally:
            mm.close()
    st['seconds'] = time.time() - t0
    return st


def _patch(mm, dst, progress, st):
    L = read_layout(mm)
    blocks, nodes, flags, ver = L['blocks'], L['nodes'], L['flags'], L['ver']
    st['blocks'] = len(blocks)
    est = (L['total'] + max((n[1] for n in nodes), default=0)) // MB
    free = free_ram_mb()
    progress(f"  {len(blocks)} blocks, {L['total'] // MB} MB uncompressed, needs about {est} MB RAM"
             f"{'' if ufs.NATIVE_LZ4 else ' (pure-python LZ4: slow - pip install lz4 makes it much faster)'}")
    if free is not None and est * 1.15 > free:
        raise BundleError(f'needs about {est} MB of free RAM but only {free} MB is free - close other programs and try again')
    stream, spans, starts = _decompress(mm, L, progress)
    touched = set()
    for node in nodes:
        offs = _scan_node(stream, node, st)
        for a, nb_ in offs:
            stream[a:a + len(nb_)] = nb_
            touched.add(bisect.bisect_right(starts, a) - 1); touched.add(bisect.bisect_right(starts, a + len(nb_) - 1) - 1)
        st['count'] += len(offs)
    st['touched'] = len(touched)
    for name, why in st['failed']:
        progress(f'  WARNING: could not scan {name}: {why}')
    progress('  ' + describe(st))
    if st['count'] == 0 or dst is None:
        return
    # ---- build the new block table / header
    new_blocks = [(us, us, fl & ~0x3f) if i in touched else (us, cs, fl) for i, (us, cs, fl) in enumerate(blocks)]
    nb = bytearray(L['bhash']) + struct.pack('>I', len(new_blocks))
    for us, cs, fl in new_blocks:
        nb += struct.pack('>IIH', us, cs, fl)
    nb += struct.pack('>I', len(nodes))
    for no, ns, nf, name in nodes:
        nb += struct.pack('>qqI', no, ns, nf) + name.encode() + b'\0'
    nflags = flags & ~0x3f & ~0x80                    # block info is written uncompressed and at the start
    head = b'UnityFS\0' + struct.pack('>I', ver) + L['v1'].encode() + b'\0' + L['v2'].encode() + b'\0'
    p = len(head) + 20
    p1 = (_pad16(p) - p) if ver >= 7 else 0
    p2e = p + p1 + len(nb)
    p2 = (_pad16(p2e) - p2e) if (nflags & 0x200) else 0
    size = p2e + p2 + sum(cs for us, cs, fl in new_blocks)
    with open(dst, 'wb') as f:
        f.write(head + struct.pack('>qIII', size, len(nb), len(nb), nflags) + b'\0' * p1 + bytes(nb) + b'\0' * p2)
        for i, (us, cs, fl) in enumerate(blocks):
            if i in touched:
                f.write(bytes(stream[starts[i]:starts[i] + us]))
            else:
                f.write(mm[spans[i][0]:spans[i][0] + cs])
    st['size_out'] = os.path.getsize(dst)
    # ---- read the file back: header must parse to exactly what we meant, every block must match byte for byte
    with open(dst, 'rb') as f2:
        m2 = mmap.mmap(f2.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            L2 = read_layout(m2)
            if L2['size'] != len(m2) or L2['size'] != size or L2['blocks'] != new_blocks or L2['nodes'] != nodes or L2['bhash'] != L['bhash']:
                raise BundleError('the written bundle failed the structural re-read check')
            pos = L2['data_pos']
            for i, (us, cs, fl) in enumerate(new_blocks):
                want = stream[starts[i]:starts[i] + us] if i in touched else mm[spans[i][0]:spans[i][0] + cs]
                if m2[pos:pos + cs] != want:
                    raise BundleError(f'the written bundle differs from what was intended (block {i})')
                pos += cs
        finally:
            m2.close()


def verify_bundle(path, progress=print):
    """independent full check of a (patched) bundle: re-decompress everything and scan it again.
       Returns stats; st['count'] must be 0 (nothing left to patch) and st['failed'] empty."""
    st = new_stats(); st['size_in'] = os.path.getsize(path)
    with open(path, 'rb') as f:
        mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            L = read_layout(mm)
            if L['size'] != len(mm):
                raise BundleError('header size does not match the file size')
            st['blocks'] = len(L['blocks'])
            stream, _s, _t = _decompress(mm, L, progress)
        finally:
            mm.close()
    for node in L['nodes']:
        st['count'] += len(_scan_node(stream, node, st))
    return st


# ---------------------------------------------------------------------------------------------- small-bundle mode
def patch_node(data):
    buf = bytearray(data)
    pl = find_patches(data) + find_text_patches(data)
    for o, nb_ in pl:
        buf[o:o + len(nb_)] = nb_
    return bytes(buf), len(pl)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundles', nargs='+', required=True)
    ap.add_argument('--out-dir', default='spacing_out')
    ap.add_argument('--catalog')
    ap.add_argument('--blocks', action='store_true', help='block-level mode (for big bundles): only touched blocks are rewritten')
    ap.add_argument('--dry-run', action='store_true', help='only report what would be patched (block mode)')
    a = ap.parse_args()
    if not a.dry_run:
        os.makedirs(a.out_dir, exist_ok=True)
    cat = a.catalog
    for p in a.bundles:
        bn = os.path.basename(p)
        if a.blocks or a.dry_run:
            out = os.path.join(a.out_dir, bn)
            st = patch_bundle_blocks(p, None if a.dry_run else out)
            print(f"{bn}: {st['count']} patches" + ('' if a.dry_run else f" -> {st['size_out']} bytes"))
            if st['count'] and cat and not a.dry_run:
                nc = os.path.join(a.out_dir, 'catalog.bin')
                subprocess.check_call([sys.executable, os.path.join(HERE, 'patch_catalog_crc.py'), '--catalog', cat, '--bundle', out,
                                       '--old-size', str(os.path.getsize(p)), '--out', nc + '.tmp'])
                os.replace(nc + '.tmp', nc); cat = nc
            continue
        b = be.read_bundle(p)
        total = 0
        nodes = []
        for name, nf, data in b['nodes']:
            if len(data) > 64 and data[:4] != b'Unit' and not name.endswith(('.resS', '.resource')):
                try:
                    data, n = patch_node(data)
                    total += n
                except Exception as ex:
                    if 'endian' not in str(ex):
                        print('  warning', name, ex)
            nodes.append((name, nf, data))
        if total == 0:
            print(f'{bn}: nothing to patch')
            continue
        out = os.path.join(a.out_dir, bn)
        size = be.write_bundle(out, b, nodes)
        print(f'{bn}: {total} patches applied -> {size} bytes')
        if cat:
            nc = os.path.join(a.out_dir, 'catalog.bin')
            subprocess.check_call([sys.executable, os.path.join(HERE, 'patch_catalog_crc.py'), '--catalog', cat, '--bundle', out,
                                   '--old-size', str(os.path.getsize(p)), '--out', nc + '.tmp'])
            os.replace(nc + '.tmp', nc)
            cat = nc


if __name__ == '__main__':
    main()
