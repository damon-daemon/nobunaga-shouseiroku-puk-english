"""English name headers (the even entries of message blocks 2-13, 30-34) from tl/names, so that they always match
the names drawn in the game: "Kakizaki Suehiro 1507-1595", "Saga Castle", "Niji Temmoku".

Blocks 2-13 = the 600 officers in id order, 30 = the 40 castles + their later names, 31-34 = the 200 treasures
(the long "full" name: the header has room for it). Writes tl/msg/BB.txt; re-run after changing tl/names.

usage: .venv/bin/python tools/heads.py
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import names, setup, text, tl

WOMEN = range(584, 600)                 # headed by the given name only


def officers():
    sn = [open(os.path.join(setup.ROOT, 'extract', n), 'rb').read() for n in names.SN]
    fam, giv = names.table(sn, names.PEOPLE), names.table(sn, (names.PEOPLE[0] + 8,) + names.PEOPLE[1:])
    out = {}
    for r in names.rows('officers'):
        o = r['id']
        b, i = 2 + o // 50, o % 50 * 2
        jp, _, years = text.seg_str(tl.jp_block(b)[(b * 1000 + i, 0)]).split(' ')
        en = r['en']
        for n in range(len(sn)):        # a header may carry a later name (Uesugi Kenshin)
            if names.jp(fam[o][n] + giv[o][n]) == jp:
                en = r.get('s%d' % (n + 1), r['en'])
                break
        born, died = ('?' if '?' in y else y for y in years.split('～'))
        out[(b * 1000 + i, 0)] = '%s %s-%s' % (en[1] if o in WOMEN else ' '.join(en), born, died)
    return out


def castles():
    rows = names.rows('castles')
    later = [r['alt'] for r in rows if 'alt' in r]
    return {(30000 + 2 * i, 0): n + ' Castle' for i, n in enumerate([r['en'] for r in rows] + later)}


def treasures():
    return {(31000 + r['id'] // 50 * 1000 + r['id'] % 50 * 2, 0): r.get('full', r['en'])
            for r in names.rows('treasures')}


def main():
    recs = officers() | castles() | treasures()
    for b in sorted({k[0] // 1000 for k in recs}):
        old, jp = tl.parse_tl(tl.tl_path(b)), tl.jp_block(b)
        new = {k: v for k, v in recs.items() if k[0] // 1000 == b}
        bad = [(k, e) for k, v in new.items() for e in (text.check(jp[k], v) if k in jp else ['no such segment'])]
        if bad:
            sys.exit(bad)
        tl.write_tl(b, old | new)
        print('%02d: %d headers' % (b, len(new)))


if __name__ == '__main__':
    main()
