#!/usr/bin/env python3
"""
build_friend_package.py (v2, in-place design) - builds the no-Python, SMALL installer for a friend FROM YOUR OWN, ALREADY FIXED game folder.
Run (after FIX_ALL.bat finished and you checked the game):   python tools/build_friend_package.py     (or MAKE_FRIEND_INSTALLER.bat)

Why v2: the first design redirected the game to a second folder through a edited catalog.bin. That was never proven in the game.
v2 rebuilds EXACTLY the state of YOUR working game: the patched bundles + your patched catalog.bin, in the normal folders.
  * each bundle: a small .delta (only the blocks that really differ) that the installer applies to the friend's own stock file, or a whole file
  * catalog.bin: your installed (patched) catalog, plus the stock catalog (to repair / uninstall)
  * the installer checks every stock file by SHA-256 first and refuses (changes nothing) if the friend's game is another build
  * replaced originals are MOVED (not copied) to ArabicPatch_Backup\friend_orig, so uninstall is instant
Result:  <game folder>\\FriendInstaller\\   and   <game folder>\\ZeroParades_Arabic_Installer.zip   (+ .sha256.txt)
The stock originals needed as reference are the ones the patch already saved in ArabicPatch_Backup.
"""
import argparse, hashlib, json, os, shutil, struct, sys, time, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import delta_tools as dt

SMALL = ['g5ibkj7vdwf2g67g_assets_all_9eb206f8e0ca7a9202649e6666b53149.bundle', '997bd53a567ef5d457721758bc6bcd16.bundle',
         '42b0e343f2cf20a88ed268c45326b99e.bundle', 'df35f51bd79be446abfacef19d6794a3.bundle', 'b4eaac691daffe7383c27cded60a02bc.bundle',
         'ff109a53fc7ba40b5238fc7c63d0c4b7.bundle', '7c1b62aa1547cf298fd1304c258061af.bundle']
BIG = ['47ab2a53d75460116058cb6d4f4cdd4c.bundle', '5bcde2c1e3f8e4b3908b5453239f8e12.bundle', '71628995d4eb9e2268e73a7b2cd65876.bundle']
STD = 'StandaloneWindows64'
MB = 1048576


def die(m):
    print('\nERROR:', m)
    sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', default='.')
    ap.add_argument('--out', default='FriendInstaller')
    ap.add_argument('--no-zip', action='store_true')
    ap.add_argument('--small', nargs='*', help='testing only')
    ap.add_argument('--big', nargs='*', help='testing only')
    a = ap.parse_args()
    small_set = set(a.small if a.small is not None else SMALL)
    names = (a.small if a.small is not None else SMALL) + (a.big if a.big is not None else BIG)
    game = os.path.abspath(a.game)
    aa = os.path.join(game, 'ZeroParades_Data', 'StreamingAssets', 'aa'); bd = os.path.join(aa, STD); bk = os.path.join(game, 'ArabicPatch_Backup')
    if not os.path.exists(os.path.join(game, 'ZeroParades.exe')):
        die('run this from the game folder (next to ZeroParades.exe)')
    if not os.path.exists(os.path.join(bk, 'catalog.bin')):
        die('missing the original catalog.bin in ArabicPatch_Backup.\nRun install.bat once on the clean game first (it saves the originals).')
    out = os.path.join(game, a.out)
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(os.path.join(out, 'payload'))
    if not os.path.isdir(bd):
        die('missing folder: ' + bd)
    t0 = time.time()
    entries, total = [], 0
    for i, name in enumerate(names, 1):
        stock, final = os.path.join(bk, name), os.path.join(bd, name)
        print(f'[{i}/{len(names)}] {name}')
        if not os.path.exists(final):
            die(f'missing in the game folder: {final}')
        fsha = dt.sha256_file(final)
        e = {'name': name, 'final_size': os.path.getsize(final), 'final_sha256': fsha}
        have_stock = os.path.exists(stock)
        if have_stock:
            ssha = dt.sha256_file(stock)
            if ssha == fsha:
                if name in small_set:
                    die(f'{name} is IDENTICAL to the original game file, so it does not contain the Arabic fonts/patch.\n'
                        'The Arabic patch is not (fully) installed in this game folder: run  tools\\check_arabic_files.py  (or FIX_ALL.bat) first.')
                print('   identical to the original: not part of the mod, skipped')
                continue
            e.update(stock_size=os.path.getsize(stock), stock_sha256=ssha)
        use_delta = False
        if have_stock:
            dpath = os.path.join(out, 'payload', name + '.delta')
            try:
                ops = dt.make_delta(stock, final, dpath)
                h, sz = dt.apply_delta_hash(stock, dpath, ops)               # reference check of what the installer will do
                if h != fsha or sz != e['final_size']:
                    die(f'{name}: internal check failed (rebuilt file differs)')
                if os.path.getsize(dpath) < 0.85 * e['final_size']:
                    use_delta = True
                    e.update(mode='delta', ops=ops, payload=name + '.delta')
                    print(f"   delta {os.path.getsize(dpath) // 1024} KB of {e['final_size'] // 1024} KB, {len(ops)} operations, rebuild check OK")
                else:
                    os.remove(dpath)
            except ValueError as ex:
                print(f'   delta not possible ({ex})')
                if os.path.exists(dpath):
                    os.remove(dpath)
        if not use_delta:
            shutil.copyfile(final, os.path.join(out, 'payload', name))
            e.update(mode='copy', payload=name)
            print(f"   whole file ({e['final_size'] // MB} MB; no usable delta - the zip compresses it)")
        total += os.path.getsize(os.path.join(out, 'payload', e['payload']))
        entries.append(e)
    # ---- catalog: your installed (patched) one, and the stock one
    cat_installed = open(os.path.join(aa, 'catalog.bin'), 'rb').read()
    stock_cat = open(os.path.join(bk, 'catalog.bin'), 'rb').read()
    if hashlib.sha256(cat_installed).digest() == hashlib.sha256(stock_cat).digest():
        die('the catalog.bin in the game folder is the ORIGINAL one, so the patch is not (fully) installed here.\nRun FIX_ALL.bat first.')
    for e in entries:
        if struct.pack('<I', e['final_size']) not in cat_installed:
            print(f"   WARNING: the size of {e['name']} ({e['final_size']}) is not recorded in catalog.bin - run FIX_ALL.bat again and test the game before sending the installer")
    open(os.path.join(out, 'payload', 'catalog.bin'), 'wb').write(cat_installed)
    open(os.path.join(out, 'payload', 'catalog_stock.bin'), 'wb').write(stock_cat)
    catalog = {'stock_size': len(stock_cat), 'stock_sha256': hashlib.sha256(stock_cat).hexdigest(),
               'final_size': len(cat_installed), 'final_sha256': hashlib.sha256(cat_installed).hexdigest(),
               'payload': 'catalog.bin', 'stock_payload': 'catalog_stock.bin'}
    print(f"catalog.bin: patched ({len(cat_installed)} bytes) + stock copy stored")
    ch = ''
    p = os.path.join(aa, 'catalog.hash')
    if os.path.exists(p):
        ch = open(p, encoding='utf8', errors='replace').read().strip()
    bv = ''
    p = os.path.join(game, 'buildversion')
    if os.path.exists(p):
        bv = open(p, encoding='utf8', errors='replace').read().strip()
    manifest = {'format': 2, 'layout': 'inplace', 'version': time.strftime('%Y.%m.%d') + '-' + catalog['final_sha256'][:8], 'catalog_hash': ch, 'buildversion': bv,
                'catalog': catalog, 'bundles': entries}
    json.dump(manifest, open(os.path.join(out, 'manifest.json'), 'w', encoding='ascii'), ensure_ascii=True, indent=1)
    tpl = os.path.join(HERE, 'friend_template')
    if not os.path.isdir(tpl):
        die('tools\\friend_template is missing')
    for dp, dn, fn in os.walk(tpl):
        rel = os.path.relpath(dp, tpl)
        os.makedirs(os.path.join(out, rel), exist_ok=True)
        for f in fn:
            shutil.copyfile(os.path.join(dp, f), os.path.join(out, rel, f))
    print(f'\nPackage folder: {out}   (payload before zipping: {total // MB} MB)')
    if not a.no_zip:
        zp = os.path.join(game, 'ZeroParades_Arabic_Installer.zip')
        print('Creating the zip (a few minutes) ...')
        with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for dp, dn, fn in os.walk(out):
                for f in fn:
                    full = os.path.join(dp, f)
                    z.write(full, os.path.join('ZeroParades_Arabic_Installer', os.path.relpath(full, out)))
        print(f'ZIP: {zp}  ({os.path.getsize(zp) / MB:.1f} MB)')
        zh = dt.sha256_file(zp)
        open(zp + '.sha256.txt', 'w', encoding='ascii').write(zh + ' *' + os.path.basename(zp) + '\n')
        print(f'SHA-256 of the zip: {zh}   (written next to it; send it to your friend so he can compare)')
    print(f'Done in {int(time.time() - t0)} s. Send the zip; your friend unzips it anywhere and double-clicks INSTALL.bat.')


if __name__ == '__main__':
    main()
