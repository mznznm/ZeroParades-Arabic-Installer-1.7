import struct, io

def _lz4_py(src, usize):
    dst = bytearray(); i = 0; n = len(src)
    while i < n:
        t = src[i]; i += 1
        l = t >> 4
        if l == 15:
            while True:
                b = src[i]; i += 1; l += b
                if b != 255: break
        dst += src[i:i+l]; i += l
        if i >= n: break
        off = src[i] | (src[i+1] << 8); i += 2
        m = t & 15
        if m == 15:
            while True:
                b = src[i]; i += 1; m += b
                if b != 255: break
        m += 4
        s = len(dst) - off
        if off >= m: dst += dst[s:s+m]
        else:
            chunk = dst[s:]
            q, r = divmod(m, off)
            dst += chunk * q + chunk[:r]
    return bytes(dst)

try:
    import lz4.block as _lz4b          # optional: pip install lz4  (10-50x faster)
except Exception:
    _lz4b = None
NATIVE_LZ4 = _lz4b is not None

def lz4_block(src, usize):
    if _lz4b is not None:
        try:
            return _lz4b.decompress(bytes(src), uncompressed_size=usize)
        except Exception:
            pass                        # fall back to the pure-python decoder
    return _lz4_py(src, usize)

class R:
    def __init__(s, b, be=False): s.b = b; s.p = 0; s.e = '>' if be else '<'
    def u(s, f, n):
        v = struct.unpack_from(s.e + f, s.b, s.p)[0]; s.p += n; return v
    def u8(s): return s.u('B', 1)
    def i16(s): return s.u('h', 2)
    def u16(s): return s.u('H', 2)
    def i32(s): return s.u('i', 4)
    def u32(s): return s.u('I', 4)
    def i64(s): return s.u('q', 8)
    def u64(s): return s.u('Q', 8)
    def cstr(s):
        e = s.b.index(b'\0', s.p); v = s.b[s.p:e].decode('utf8'); s.p = e + 1; return v
    def align(s, n=4): s.p = (s.p + n - 1) // n * n
    def raw(s, n): v = s.b[s.p:s.p+n]; s.p += n; return v

def load_bundle(path):
    d = open(path, 'rb').read()
    r = R(d, True)
    assert r.cstr() == 'UnityFS'
    ver = r.u32(); r.cstr(); r.cstr()
    size = r.i64(); csz = r.u32(); usz = r.u32(); flags = r.u32()
    if ver >= 7: r.align(16)
    if flags & 0x80: bi = d[len(d)-csz:]
    else: bi = r.raw(csz)
    comp = flags & 0x3f
    assert comp in (0, 2, 3), comp
    bi = bi if comp == 0 else lz4_block(bi, usz)
    br = R(bi, True); br.raw(16)
    blocks = [(br.u32(), br.u32(), br.u16()) for _ in range(br.u32())]
    nodes = [(br.i64(), br.i64(), br.u32(), br.cstr()) for _ in range(br.u32())]
    if flags & 0x200: r.align(16)
    out = bytearray()
    for us, cs, fl in blocks:
        c = r.raw(cs); t = fl & 0x3f
        out += c if t == 0 else lz4_block(c, us)
    out = bytes(out)
    return {n[3]: out[n[0]:n[0]+n[1]] for n in nodes}, nodes, blocks, flags, ver

class Node:
    __slots__ = ('level', 'type', 'name', 'meta', 'size')

def parse_types(r, v, tt):
    types = []
    n = r.i32()
    for _ in range(n):
        cid = r.i32(); r.u8(); si = r.i16()
        if cid == 114: r.raw(16)
        r.raw(16)
        nodes = []
        if tt:
            nc = r.u32(); sb = r.u32()
            raw = []
            for _ in range(nc):
                ver = r.u16(); lvl = r.u8(); fl = r.u8(); to = r.u32(); no = r.u32()
                bs = r.i32(); idx = r.i32(); mf = r.i32(); r.u64()
                raw.append((lvl, to, no, bs, mf))
            strs = r.raw(sb)
            def gs(o):
                if o & 0x80000000: return COMMON.get(o & 0x7fffffff, '?%d' % (o & 0x7fffffff))
                return strs[o:strs.index(b'\0', o)].decode()
            for lvl, to, no, bs, mf in raw:
                nd = Node(); nd.level = lvl; nd.type = gs(to); nd.name = gs(no); nd.size = bs; nd.meta = mf
                nodes.append(nd)
            if v >= 21:
                k = r.i32(); r.raw(4 * k)
        types.append((cid, nodes))
    return types

COMMON = {}
OBJ_POS = []   # (offset of byte_start field, offset of byte_size field) in the SerializedFile metadata, per object (set by parse_serialized)
_cs = "AABB AnimationClip AnimationCurve AnimationState Array Base BitField bitset bool char ColorRGBA Component data deque double dynamic_array FastPropertyName first float Font GameObject Generic Mono GradientNEW GUID GUIStyle int list long long map Matrix4x4f MdFour MonoBehaviour MonoScript m_ByteSize m_Curve m_EditorClassIdentifier m_EditorHideFlags m_Enabled m_ExtensionPtr m_GameObject m_Index m_IsArray m_IsStatic m_MetaFlag m_Name m_ObjectHideFlags m_PrefabInternal m_PrefabParentObject m_Script m_StaticEditorFlags m_Type m_Version Object pair PPtr<Component> PPtr<GameObject> PPtr<Material> PPtr<MonoBehaviour> PPtr<MonoScript> PPtr<Object> PPtr<Prefab> PPtr<Sprite> PPtr<TextAsset> PPtr<Texture> PPtr<Texture2D> PPtr<Transform> Prefab Quaternionf Rectf RectInt RectOffset second set short size SInt16 SInt32 SInt64 SInt8 staticvector string TextAsset TextMesh Texture Texture2D Transform TypelessData UInt16 UInt32 UInt64 UInt8 unsigned int unsigned long long unsigned short vector Vector2f Vector3f Vector4f m_ScriptingClassIdentifier Gradient Type 2D Type 3D Type 4D ".split(' ')
# real table is offset-based (byte offsets in common string blob); build from known offsets
_COMMON_BLOB = b"AABB\0AnimationClip\0AnimationCurve\0AnimationState\0Array\0Base\0BitField\0bitset\0bool\0char\0ColorRGBA\0Component\0data\0deque\0double\0dynamic_array\0FastPropertyName\0first\0float\0Font\0GameObject\0Generic Mono\0GradientNEW\0GUID\0GUIStyle\0int\0list\0long long\0map\0Matrix4x4f\0MdFour\0MonoBehaviour\0MonoScript\0m_ByteSize\0m_Curve\0m_EditorClassIdentifier\0m_EditorHideFlags\0m_Enabled\0m_ExtensionPtr\0m_GameObject\0m_Index\0m_IsArray\0m_IsStatic\0m_MetaFlag\0m_Name\0m_ObjectHideFlags\0m_PrefabInternal\0m_PrefabParentObject\0m_Script\0m_StaticEditorFlags\0m_Type\0m_Version\0Object\0pair\0PPtr<Component>\0PPtr<GameObject>\0PPtr<Material>\0PPtr<MonoBehaviour>\0PPtr<MonoScript>\0PPtr<Object>\0PPtr<Prefab>\0PPtr<Sprite>\0PPtr<TextAsset>\0PPtr<Texture>\0PPtr<Texture2D>\0PPtr<Transform>\0Prefab\0Quaternionf\0Rectf\0RectInt\0RectOffset\0second\0set\0short\0size\0SInt16\0SInt32\0SInt64\0SInt8\0staticvector\0string\0TextAsset\0TextMesh\0Texture\0Texture2D\0Transform\0TypelessData\0UInt16\0UInt32\0UInt64\0UInt8\0unsigned int\0unsigned long long\0unsigned short\0vector\0Vector2f\0Vector3f\0Vector4f\0m_ScriptingClassIdentifier\0Gradient\0Type*\0int2_storage\0int3_storage\0BoundsInt\0m_CorrespondingSourceObject\0m_PrefabInstance\0m_PrefabAsset\0FileSize\0Hash128\0RenderingLayerMask\0"
_o = 0
for _s in _COMMON_BLOB.split(b'\0')[:-1]:
    COMMON[_o] = _s.decode(); _o += len(_s) + 1

PRIM = {'int': 'i', 'SInt32': 'i', 'unsigned int': 'I', 'UInt32': 'I', 'SInt16': 'h', 'short': 'h', 'UInt16': 'H', 'unsigned short': 'H',
        'SInt64': 'q', 'long long': 'q', 'UInt64': 'Q', 'unsigned long long': 'Q', 'float': 'f', 'double': 'd',
        'SInt8': 'b', 'UInt8': 'B', 'char': 'B', 'bool': '?', 'FileSize': 'Q'}

def read_val(r, nodes, i):
    nd = nodes[i]
    # find end of subtree
    j = i + 1
    while j < len(nodes) and nodes[j].level > nd.level: j += 1
    t = nd.type
    if t in PRIM:
        f = PRIM[t]; sz = struct.calcsize(f)
        v = struct.unpack_from(r.e + f, r.b, r.p)[0]; r.p += sz
        if nd.meta & 0x4000: r.align(4)
        return v, j
    if t == 'string':
        n = r.u32(); v = r.raw(n).decode('utf8', 'replace'); r.align(4); return v, j
    if nd.type == 'TypelessData':
        n = r.u32(); v = r.raw(n); r.align(4); return v, j
    if i + 1 < len(nodes) and nodes[i+1].type == 'Array' and nodes[i+1].level == nd.level + 1 and False: pass
    if t == 'Array' or (nd.meta & 0x4000 and i + 1 < len(nodes) and nodes[i+1].name == 'Array') or (len(nodes) > i+1 and nodes[i+1].type == 'Array' and nodes[i+1].level == nd.level+1 and t in ('vector',) ):
        # vector wrapper -> its child is Array
        pass
    if t == 'Array':
        n = r.i32(); el = i + 2
        out = []
        for _ in range(n):
            v, _e = read_val(r, nodes, el); out.append(v)
        if nd.meta & 0x4000: r.align(4)
        return out, j
    d = {}
    k = i + 1
    while k < j:
        if nodes[k].type == 'ReferencedObjectData':
            v = read_ref(r, d.get('type')); e = k + 1
            while e < j and nodes[e].level > nodes[k].level: e += 1
        else:
            v, e = read_val(r, nodes, k)
        d[nodes[k].name] = v; k = e
    if nd.meta & 0x4000: r.align(4)
    return d, j

def parse_serialized(data):
    r = R(data, True)
    r.u32(); r.u32(); v = r.u32(); r.u32()
    if v >= 9:
        endian = r.u8(); r.raw(3)
    if v >= 22:
        r.u32(); r.i64(); data_off = r.i64(); r.i64()
    else: data_off = None
    r.e = '>' if endian == 1 else '<'
    uv = r.cstr(); r.u32(); tt = bool(r.u8())
    types = parse_types(r, v, tt)
    objs = []
    OBJ_POS.clear()
    n = r.i32()
    for _ in range(n):
        r.align(4)
        pid = r.i64(); p_bs = r.p; bs = r.i64() if v >= 22 else r.u32(); p_sz = r.p; sz = r.u32(); ti = r.i32()
        objs.append((pid, bs + data_off, sz, ti))
        OBJ_POS.append((p_bs, p_sz))
    reftypes = []
    try:
        if v >= 11:
            for _ in range(r.i32()):
                r.i32(); r.align(4); r.i64()
        for _ in range(r.i32()):
            r.cstr(); r.raw(16); r.i32(); r.cstr()
        if v >= 20:
            reftypes = parse_reftypes(r, v, tt)
    except Exception as ex:
        print('reftype parse fail', ex)
    return v, types, objs, reftypes


def parse_reftypes(r, v, tt):
    out = []
    n = r.i32()
    for _ in range(n):
        cid = r.i32(); r.u8(); si = r.i16()
        if si >= 0: r.raw(16)
        r.raw(16)
        nodes = []
        if tt:
            nc = r.u32(); sb = r.u32()
            raw = []
            for _ in range(nc):
                r.u16(); lvl = r.u8(); r.u8(); to = r.u32(); no = r.u32()
                bs = r.i32(); r.i32(); mf = r.i32(); r.u64()
                raw.append((lvl, to, no, bs, mf))
            strs = r.raw(sb)
            def gs(o):
                if o & 0x80000000: return COMMON.get(o & 0x7fffffff, '?%d' % (o & 0x7fffffff))
                return strs[o:strs.index(b'\0', o)].decode()
            for lvl, to, no, bs, mf in raw:
                nd = Node(); nd.level = lvl; nd.type = gs(to); nd.name = gs(no); nd.size = bs; nd.meta = mf
                nodes.append(nd)
            if v >= 21:
                cn = r.cstr(); ns = r.cstr(); asm = r.cstr()
        out.append((cid, cn, ns, asm, nodes))
    return out


REFMAP = {}
SKIPREG = True

def read_ref(r, ty):
    key = (ty['class'], ty['ns'], ty['asm'])
    nodes = REFMAP.get(key)
    if nodes is None:
        return None
    if SKIPREG:
        # drop trailing registry subtree if present
        cut = len(nodes)
        for q, nd in enumerate(nodes):
            if nd.type == 'ManagedReferencesRegistry': cut = q; break
        nodes = nodes[:cut]
    v, _ = read_val(r, nodes, 0)
    return v
