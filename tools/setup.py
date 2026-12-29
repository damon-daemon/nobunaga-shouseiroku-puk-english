"""Create the working folder script/ from your own disc image.

script/ holds the Japanese text extracted from the disc, so it is generated on each machine
and never distributed. Run this once after cloning, then tools/build.py.

usage: .venv/bin/python tools/setup.py [track01.bin]
"""
import hashlib, json, os, sys

sys.path.insert(0, os.path.dirname(__file__))
import iso, msgfile, progstr

STEM = 'nobunaga_shouseiroku_puk'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'script')
TL = os.path.join(ROOT, 'tl')
CLEAN = os.path.join(ROOT, 'nobunaga_shouseiroku_puk_track01.bin')
CLEAN_TRACK2 = os.path.join(ROOT, 'nobunaga_shouseiroku_puk_track02.bin')
CLEAN_SHA1 = '789dc6121e0a3b970a68c68b0bbf8c3ba4d44510'
TRACK2_SHA1 = '7c8508996d34d2a39fd75a8fab58e2c9b766b09b'


def sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        while chunk := f.read(1 << 24):
            h.update(chunk)
    return h.hexdigest()


def check_clean(path, want=CLEAN_SHA1):
    digest = sha1(path)
    if digest != want:
        sys.exit('%s: SHA-1 %s does not match the clean dump (%s)' % (path, digest, want))


def export_messages(blocks):
    """script/msg/BB.json = [{'id', 'seg', 'jp'}], one per translation segment (block 50 = block 0)."""
    import text
    os.makedirs(os.path.join(SCRIPT, 'msg'), exist_ok=True)
    total = 0
    for b, ents in blocks.items():
        if b == 50:
            continue
        rows = [{'id': b * 1000 + i, 'seg': n, 'jp': text.seg_str(t)}
                for i, e in enumerate(ents) for n, t in enumerate(text.segments(e))]
        total += len(rows)
        with open(os.path.join(SCRIPT, 'msg', '%02d.json' % b), 'w', encoding='utf-8') as f:
            json.dump(rows, f, ensure_ascii=False, indent=0)
    return total


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else CLEAN
    check_clean(path)
    if os.path.exists(CLEAN_TRACK2):
        check_clean(CLEAN_TRACK2, TRACK2_SHA1)
    disc = iso.Disc(path)
    recs = disc.records()
    blocks = msgfile.parse([disc.file(n, recs) for n in msgfile.NAMES], disc.file(iso.EXE_NAME, recs))
    print('messages: %d blocks, %d entries, %d segments' % (
        len(blocks), sum(map(len, blocks.values())), export_messages(blocks)))
    print('program strings: %d to translate' % sum(r['ui'] for r in progstr.export()))
    print('script/ ready; now run tools/build.py')


if __name__ == '__main__':
    main()
