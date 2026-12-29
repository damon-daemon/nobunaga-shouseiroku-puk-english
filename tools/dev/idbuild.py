"""Test build whose messages show their own id: every segment becomes "<id>.<segment> <its tags>", so a
screen tells which message it prints. Segments with English in tl/ show that instead (--ids: ids everywhere).
Block 0 words stay as built. Output: build/ids_track01.bin + build/ids.cue.

usage: .venv/bin/python tools/dev/idbuild.py [--ids]
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import build, iso, setup, text, tl


def main():
    tls = {} if '--ids' in sys.argv else tl.load_tls()
    full = {0: tls.get(0, {})}
    for b in tl.blocks():
        if b:
            full[b] = {k: '%d.%d %s' % (*k, ' '.join(text.inline(t) + text.fmt_slots(t)))
                       for k, t in tl.jp_block(b).items()}
            full[b] = {k: v.strip() for k, v in full[b].items()} | tls.get(b, {})
    blocks, done, errs = tl.english_blocks(full, reuse=False)
    if errs:
        sys.exit('\n'.join(errs[:20]))
    disc = iso.Disc(setup.CLEAN)
    out = os.path.join(setup.ROOT, 'build', 'ids_track01.bin')
    build.write(setup.CLEAN, out, build.build_files(disc, disc.records(), blocks), patch=False)


if __name__ == '__main__':
    main()
