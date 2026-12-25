#!/usr/bin/env python3
"""
patch_catalog_crc.py - zero the CRC of one bundle inside the Addressables BINARY catalog
(catalog.bin, magic 0x0de38942, version 2) and record the bundle's new size.

In the AssetBundleRequestOptions records the layout is  [... crc:u32][bundleSize:u32] ...
Unity skips the integrity check when crc == 0.

As a module:   patch_catalog(bytearray_catalog, [size_to_try_1, size_to_try_2], new_size)
               (edits the bytearray in place; tries the candidate OLD sizes in order and uses the first one that
                identifies exactly one record; raises CatalogError otherwise, leaving the catalog untouched)
As a script:   python tools/patch_catalog_crc.py --catalog catalog.bin --bundle <.bundle> [--old-size N] [--out catalog_patched.bin]
  --old-size : size currently recorded in the catalog (default: size of --bundle).
"""
import argparse, os, struct, sys

MAGIC = 0x0de38942
ZERO4 = b'\0\0\0\0'


class CatalogError(Exception):
    pass


def _hits(d, pat):
    out, i = [], d.find(pat, 4)
    while i != -1:
        out.append(i)
        i = d.find(pat, i + 1)
    return out


def patch_catalog(d, old_sizes, new_size):
    """d: bytearray (modified in place). Returns (offset_of_size_field, old_crc)."""
    if len(d) < 8 or struct.unpack_from('<I', d, 0)[0] != MAGIC:
        raise CatalogError('not a binary Addressables catalog (magic mismatch)')
    tried = []
    for old in dict.fromkeys(old_sizes):
        hits = _hits(d, struct.pack('<I', old))
        cands = [i for i in hits if d[i - 4:i] != ZERO4] or hits   # records that still carry a CRC first; already-patched records (crc 0) as fallback
        if len(cands) > 1:                                          # tie-break: u32 fields are normally 4-byte aligned
            cands = [i for i in cands if i % 4 == 0] or cands
        if len(cands) == 1:
            i = cands[0]
            old_crc = struct.unpack_from('<I', d, i - 4)[0]
            d[i - 4:i] = ZERO4
            struct.pack_into('<I', d, i, new_size)
            return i, old_crc
        tried.append(f'size {old}: {len(hits)} match(es), {len(cands)} candidate(s)')
    raise CatalogError('could not identify exactly one catalog record (' + '; '.join(tried) + ')')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--catalog', required=True)
    ap.add_argument('--bundle', required=True)
    ap.add_argument('--old-size', type=int)
    ap.add_argument('--out', default='catalog_patched.bin')
    a = ap.parse_args()
    d = bytearray(open(a.catalog, 'rb').read())
    new = os.path.getsize(a.bundle)
    try:
        i, crc = patch_catalog(d, [a.old_size or new], new)
    except CatalogError as e:
        print('ERROR:', e); sys.exit(1)
    print('old crc', hex(crc), 'at', i - 4, '| size field at', i)
    open(a.out, 'wb').write(d)
    print('written', a.out)


if __name__ == '__main__':
    main()
