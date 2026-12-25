"""
bundle_edit.py - generic helpers to modify ONE object inside a UnityFS bundle and write a valid bundle back.

  b = read_bundle(path)                      -> dict(ver, v1, v2, flags, bhash, nodes=[(name, node_flags, bytes)])
  new_data = replace_object(data, i, new_obj) -> SerializedFile bytes with object i replaced (object table + header fixed)
  write_bundle(path, b, nodes)               -> writes UnityFS with UNCOMPRESSED blocks (no LZ4 compressor needed)
  find_field_span(types, ti, obj, name)      -> (start, end) byte span of a top-level field of an object (via type tree)
Used by patch_font.py. (inject_arabic.py contains an equivalent single-node implementation.)
"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ufs


def pad(n, a): return (n + a - 1) // a * a


def read_bundle(path):
    raw = open(path, 'rb').read()
    r = ufs.R(raw, True)
    r.cstr(); ver = r.u32(); v1 = r.cstr(); v2 = r.cstr()
    r.i64(); csz = r.u32(); usz = r.u32(); flags = r.u32()
    r.align(16)
    bi = r.raw(csz)
    bi = bi if (flags & 0x3f) == 0 else ufs.lz4_block(bi, usz)
    files, nodes, blocks, fl, v = ufs.load_bundle(path)
    return {'ver': ver, 'v1': v1, 'v2': v2, 'flags': flags, 'bhash': bi[:16],
            'nodes': [(n[3], n[2], files[n[3]]) for n in nodes]}


def write_bundle(path, b, nodes):
    """nodes: list of (name, node_flags, bytes) in order"""
    total = sum(len(d) for _, _, d in nodes)
    entries = b''
    off = 0
    for name, nf, d in nodes:
        entries += struct.pack('>qqI', off, len(d), nf) + name.encode() + b'\0'
        off += len(d)
    bi = b['bhash'] + struct.pack('>I', 1) + struct.pack('>IIH', total, total, 0) + struct.pack('>I', len(nodes)) + entries
    flags = (b['flags'] & ~0x3f) | 0
    head = b'UnityFS\0' + struct.pack('>I', b['ver']) + b['v1'].encode() + b'\0' + b['v2'].encode() + b'\0'
    pos = len(head) + 20
    p1 = pad(pos, 16) - pos
    pos2 = pos + p1 + len(bi)
    p2 = (pad(pos2, 16) - pos2) if (flags & 0x200) else 0
    size = pos2 + p2 + total
    out = bytearray(head)
    out += struct.pack('>qIII', size, len(bi), len(bi), flags)
    out += b'\0' * p1 + bi + b'\0' * p2
    for _, _, d in nodes:
        out += d
    assert len(out) == size
    open(path, 'wb').write(out)
    return size


def replace_object(data, i, new_obj):
    """data: SerializedFile bytes (v22). Returns new bytes with object index i replaced by new_obj."""
    sv, types, objs, reft = ufs.parse_serialized(data)
    pos = list(ufs.OBJ_POS)
    pid, off, sz, ti = objs[i]
    old_end = off + pad(sz, 8)
    delta = pad(len(new_obj), 8) - pad(sz, 8)
    new = bytearray(data[:off]) + new_obj + b'\0' * (pad(len(new_obj), 8) - len(new_obj)) + data[old_end:]
    le = '<' if data[16] == 0 else '>'
    hdr = ufs.R(bytes(data[:64]), True)
    hdr.u32(); hdr.u32(); hdr.u32(); hdr.u32(); hdr.u8(); hdr.raw(3); hdr.u32(); hdr.i64(); data_off = hdr.i64()
    struct.pack_into(le + 'I', new, pos[i][1], len(new_obj))
    for j, (pj, offj, szj, tij) in enumerate(objs):
        if j != i and offj >= old_end:
            struct.pack_into(le + 'q', new, pos[j][0], offj - data_off + delta)
    struct.pack_into('>q', new, 24, len(new))
    return bytes(new)


def find_field_span(types, ti, obj, name):
    nodes = types[ti][1]
    r = ufs.R(obj)
    k = 1
    start = end = None
    while k < len(nodes):
        nd = nodes[k]
        if nd.level != 1:
            k += 1
            continue
        if nd.name == name:
            start = r.p
        v, k = ufs.read_val(r, nodes, k)
        if nd.name == name:
            end = r.p
            break
    return start, end
