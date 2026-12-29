"""Rebuild track 1 of the disc with the translation and produce a patch.

Output: build/nobunaga_shouseiroku_puk_en_track01.bin, a .cue pairing it with the clean
track 2, and build/nobunaga_shouseiroku_puk_en.xdelta (clean track 1 -> English track 1).

usage: .venv/bin/python tools/build.py [--no-patches] [clean_track01.bin] [out_track01.bin]
  --no-patches: messages only, no program patches or pictures (with an empty tl/ the output is the clean disc)
"""
import os, subprocess, sys

sys.path.insert(0, os.path.dirname(__file__))
import gfx, iso, msgfile, namehook, names, progstr, setup, tl, vwf

OUT = os.path.join(setup.ROOT, 'build', 'nobunaga_shouseiroku_puk_en_track01.bin')
OVERLAYS = progstr.OVERLAYS


def english():
    """Message blocks with the English of tl/."""
    blocks, done, errs = tl.english_blocks()
    if errs:
        sys.exit('\n'.join(errs) + '\n%d errors in tl/msg' % len(errs))
    print('messages: %d segments in English' % done)
    return blocks


def build_files(disc, recs, blocks, patches=True):
    """{iso path: bytes} of every rebuilt file."""
    clean_exe = disc.file(iso.EXE_NAME, recs)
    exe = bytearray(clean_exe)
    clean = [disc.file(n, recs) for n in msgfile.NAMES]
    files, tabs = msgfile.build(blocks, clean, clean_exe)
    msgfile.set_tables(exe, tabs)
    out = dict(zip(msgfile.NAMES, files))
    if patches:
        ovl = {n: bytearray(disc.file('BIN/%s.BIN' % n, recs)) for n in OVERLAYS}
        heap = vwf.apply(exe, ovl)
        namehook.apply(exe, ovl, heap, names.load(clean_exe, [disc.file(n, recs) for n in names.SN]))
        print('names: %d bytes of the freed font used' % (heap.top - heap.lo))
        try:
            n, moved = progstr.apply({'PROG': exe, **ovl}, progstr.disc_files(disc, recs), heap)
        except ValueError as e:
            sys.exit(str(e))
        print('program strings: %d in English (%d moved)' % (n, moved))
        heap.verify()
        print('program: %d of %d bytes of the freed font used' % (heap.top - heap.lo, heap.hi - heap.lo))
        out.update({'BIN/%s.BIN' % n: bytes(d) for n, d in ovl.items()})
        pics = gfx.apply(lambda n: disc.file(n, recs))
        print('pictures: %d files redrawn' % len(pics))
        out.update(pics)
    return {iso.EXE_NAME: bytes(exe), **out}


def write(clean, out, files, patch=True):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    moved = iso.write_image(clean, out, files)
    print('rebuilt %s%s' % (out, ' (moved: %s)' % ', '.join(moved) if moved else ''))
    if iso.EXE_NAME in moved:
        sys.exit('%s moved on the disc' % iso.EXE_NAME)
    iso.verify(out, files)
    with open(out.replace('_track01.bin', '.cue'), 'w', newline='\r\n') as f:
        f.write('FILE "%s" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n' % os.path.basename(out))
        f.write('FILE "%s" BINARY\n  TRACK 02 AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 00:02:00\n'
                % os.path.relpath(setup.CLEAN_TRACK2, os.path.dirname(out)))
    if not patch:
        return
    patch = out.replace('_track01.bin', '.xdelta')
    subprocess.run(['xdelta3', '-e', '-f', '-9', '-S', 'djw', '-B', str(1 << 28), '-s', clean, out, patch], check=True)
    print('patch %s (%d bytes)' % (patch, os.path.getsize(patch)))


def main():
    args = [a for a in sys.argv[1:] if a != '--no-patches']
    clean = args[0] if args else setup.CLEAN
    out = args[1] if len(args) > 1 else OUT
    disc = iso.Disc(clean)
    write(clean, out, build_files(disc, disc.records(), english(), '--no-patches' not in sys.argv))


if __name__ == '__main__':
    main()
