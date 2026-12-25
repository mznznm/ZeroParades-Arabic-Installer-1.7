#!/usr/bin/env python3
"""
delta_tools.py - tiny "splice" deltas for UnityFS bundles.
The spacing-fixed big bundles differ from the stock ones only in a few 128 KB blocks, so instead of shipping 350 MB we ship
  * a list of operations  ["0:offset:length" = copy from the stock file, "1:offset:length" = take from the .delta data file]
  * the .delta data file (new header + the few changed blocks)
and the installer (PowerShell, no Python needed) rebuilds the patched bundle from the player's own stock file and checks its SHA-256.
"""
import hashlib, mmap, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import patch_tmp_spacing as pts

MB = 1048576


def sha256_file(path, bufsize=8 * MB):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(bufsize)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def make_delta(stock_path, final_path, data_out):
    """returns the ops list; writes the data file.
    Blocks of the final bundle are matched BY CONTENT against the stock bundle, so it works even when blocks were added/moved/changed."""
    with open(stock_path, 'rb') as fs, open(final_path, 'rb') as ff:
        ms = mmap.mmap(fs.fileno(), 0, access=mmap.ACCESS_READ)
        mf = mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            Ls, Lf = pts.read_layout(ms), pts.read_layout(mf)
            idx = {}
            sp = Ls['data_pos']
            for sus, scs, sfl in Ls['blocks']:
                key = (scs, hashlib.blake2b(ms[sp:sp + scs], digest_size=16).digest())
                idx.setdefault(key, sp)
                sp += scs
            ops = []
            state = {'dpos': 0}
            with open(data_out, 'wb') as dat:
                def add_dat(b):
                    if not len(b):
                        return
                    dat.write(b)
                    if ops and ops[-1][0] == 1 and ops[-1][1] + ops[-1][2] == state['dpos']:
                        ops[-1][2] += len(b)
                    else:
                        ops.append([1, state['dpos'], len(b)])
                    state['dpos'] += len(b)

                def add_copy(off, ln):
                    if ops and ops[-1][0] == 0 and ops[-1][1] + ops[-1][2] == off:
                        ops[-1][2] += ln
                    else:
                        ops.append([0, off, ln])

                add_dat(mf[:Lf['data_pos']])                       # new header + block table
                fp = Lf['data_pos']
                for fus, fcs, ffl in Lf['blocks']:
                    blk = mf[fp:fp + fcs]
                    off = None
                    if ops and ops[-1][0] == 0:                      # prefer the block that follows the previous copy: keeps the operation list short
                        nxt = ops[-1][1] + ops[-1][2]
                        if nxt + fcs <= len(ms) and ms[nxt:nxt + fcs] == blk:
                            off = nxt
                    if off is None:
                        off = idx.get((fcs, hashlib.blake2b(blk, digest_size=16).digest()))
                    if off is not None and ms[off:off + fcs] == blk:
                        add_copy(off, fcs)
                    else:
                        add_dat(blk)
                    fp += fcs
                add_dat(mf[fp:])                                    # trailing bytes (normally none)
            return [f'{k}:{o}:{l}' for k, o, l in ops]
        finally:
            ms.close()
            mf.close()


def apply_delta_hash(stock_path, delta_path, ops, out_path=None):
    """reference implementation of what Install.ps1 does; returns (sha256, size) of the rebuilt file"""
    h = hashlib.sha256()
    size = 0
    fo = open(out_path, 'wb') if out_path else None
    try:
        with open(stock_path, 'rb') as fs, open(delta_path, 'rb') as fd:
            for s in ops:
                k, off, ln = (int(x) for x in s.split(':'))
                src = fs if k == 0 else fd
                src.seek(off)
                while ln > 0:
                    b = src.read(min(8 * MB, ln))
                    if not b:
                        raise ValueError('unexpected end of data')
                    h.update(b)
                    size += len(b)
                    ln -= len(b)
                    if fo:
                        fo.write(b)
    finally:
        if fo:
            fo.close()
    return h.hexdigest(), size
