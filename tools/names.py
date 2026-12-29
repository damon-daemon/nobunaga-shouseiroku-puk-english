"""Names: the game data keeps its Japanese; tools/namehook.py makes the game's name getters return English.

DATA/SNDATA01-11.NB7 hold plain SJIS fields (nearly the same in all 11): 600 officers + 26 generic people, 40 castles,
200 treasures, 7 offices. tl/names holds our English only, keyed by id:
  officers.json   {"id", "en": [family, given], "sN": [family, given] where SNDATA N has another name}
  castles.json    {"id", "en", "alt" for the later name (Azuchi, Gifu)}
  treasures.json  {"id", "en" (<= 19 characters), "full"}     offices.json  {"id", "en"}
  extras.json     {"va", "as", "en"}: name strings of the program (event people, princess pool, generated officers),
                  as = sur / giv / castle, first + end / end2 (generated names; "en2" = first before an end2)
Spelling: Hepburn with macrons, from the game's own readings (headers of message blocks 2-13, 30-34).

  names.py check         validate against the disc
  names.py find TEXT...  rows whose Japanese or English contains TEXT
"""
import collections, json, os, sys

sys.path.insert(0, os.path.dirname(__file__))
import iso, pixfont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TL = os.path.join(ROOT, 'tl', 'names')
SN = ['DATA/SNDATA%02d.NB7' % n for n in range(1, 12)]
# offset, stride, size of the field, count
PEOPLE, CASTLES = (0x2580, 0x5c, 8, 626), (0x1d96 - 0x34, 0x34, 8, 40)
TREASURES, OFFICES = (0x10732, 0x20, 14, 200), (0x12032, 0x14, 12, 7)
CELL = 19                                          # characters of a list cell (longer ones are cut by namehook)
NUMBERS = 'One Two Three Four Five Six Seven Eight Nine Ten'.split()
EXE_BASE = 0x80010000 - 0x800


def jp(b):
    return b.decode('cp932', 'backslashreplace')


def field(d, o, n):
    return d[o:o + n].split(b'\0')[0]


def rows(name):
    with open(os.path.join(TL, name + '.json'), encoding='utf-8') as f:
        return json.load(f)


def table(sn, spec):
    """[[bytes per SNDATA file] per id]"""
    o, stride, size, n = spec
    return [[field(d, o + stride * i, size) for d in sn] for i in range(n)]


def load(exe, sn):
    """{table: {key bytes: English}} with the tables of tools/namehook.py; sn = the 11 SNDATA files."""
    people = []                                    # (family, given, English family, English given)
    fam, giv = table(sn, PEOPLE), table(sn, (PEOPLE[0] + 8,) + PEOPLE[1:])
    for r in rows('officers'):
        i = r['id']
        for n in range(len(sn)):
            people.append((fam[i][n], giv[i][n], *r.get('s%d' % (n + 1), r['en'])))
    for i in range(616, 626):                      # 農民 一 - 十
        people.append((fam[i][0], giv[i][0], 'Peasant', NUMBERS[i - 616]))
    people = list(dict.fromkeys(people))
    out = {k: {} for k in ('sur', 'giv', 'xsur', 'xgiv', 'castle', 'treasure', 'office', 'end', 'end2', 'first', 'first2')}

    def add(t, key, en):
        if out[t].setdefault(key, en) != en:
            raise ValueError('%s: %s is both %s and %s' % (t, jp(key), out[t][key], en))

    for part, t in ((0, 'sur'), (1, 'giv')):
        votes = collections.defaultdict(collections.Counter)
        for p in people:
            votes[p[part]][p[part + 2]] += 1
        for k, c in votes.items():
            out[t][k] = c.most_common(1)[0][0]
        for p in people:                           # the same kanji read in another way: by the whole name
            if out[t][p[part]] != p[part + 2]:
                add('x' + t, p[0] + p[1], p[part + 2])
    for t, spec in (('castle', CASTLES), ('treasure', TREASURES), ('office', OFFICES)):
        jpn = table(sn, spec)
        for r in rows({'castle': 'castles', 'treasure': 'treasures', 'office': 'offices'}[t]):
            v = list(dict.fromkeys(jpn[r['id']]))
            for k, en in zip(v, [r[k] for k in ('en', 'alt') if k in r], strict=True):
                add(t, k, en)
    for r in rows('extras'):
        o = int(r['va'], 16) - EXE_BASE
        key = exe[o:exe.index(b'\0', o)]
        if not key:
            raise ValueError('no string at %s' % r['va'])
        if r['as'] in ('sur', 'giv') and key in out[r['as']]:
            continue                               # an officer's name part: same reading or his wins
        add(r['as'], key, r['en'])
        if 'en2' in r:
            add('first2', key, r['en2'])
    return out


def disc_tables(disc, recs=None):
    recs = recs or disc.records()
    return load(disc.file(iso.EXE_NAME, recs), [disc.file(n, recs) for n in SN])


def main():
    import setup
    disc = iso.Disc(setup.CLEAN)
    t = disc_tables(disc)
    if sys.argv[1:2] == ['find']:
        for k, d in t.items():
            for j, e in d.items():
                if any(x in jp(j) or x.lower() in e.lower() for x in sys.argv[2:]):
                    print(k, jp(j), e)
        return
    for k, d in t.items():
        for j, e in d.items():
            pixfont.encode(e)
            if len(e) > CELL or '?' in e:
                print('%s %s: %s' % (k, jp(j), e))
        print(k, len(d))
    print('by whole name:', [(jp(k), v) for x in ('xsur', 'xgiv') for k, v in t[x].items()])
    long = [r['en'] for r in rows('officers') if len(' '.join(r['en'])) > CELL]
    print('longer than a list cell:', ', '.join(map(' '.join, long)))


if __name__ == '__main__':
    main()
