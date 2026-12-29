"""One-off: first version of tl/names/*.json (English only, keyed by id). Uses the readings in this game's message
headers and the earlier projects' names (Tenshouki's names.py with its macron romaji, Ranseiki, Soutenroku).
Writes only files that do not exist yet; notes on doubtful rows go to notes/names_init.txt."""
import collections, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TEN = os.path.expanduser('~/Projects/nobunaga_tenshouki_puk_ps1_translation')
sys.path.insert(0, os.path.join(TEN, 'tools'))
import names as T                                              # Tenshouki's

data = open(os.path.join(ROOT, 'extract/DATA/SNDATA%02d.NB7' % 1), 'rb').read()
SN = {n: open(os.path.join(ROOT, 'extract/DATA/SNDATA%02d.NB7' % n), 'rb').read() for n in range(1, 12)}


def g(d, o, k):
    return T.jp(d[o:o + k].split(b'\0')[0])


def heads(blocks):
    out = []
    for b in blocks:
        rows = json.load(open(os.path.join(ROOT, 'script/msg/%02d.json' % b), encoding='utf-8'))
        out += [r['jp'] for r in rows if r['id'] % 2 == 0 and r['seg'] == 0]
    return out


def save(name, rows):
    p = os.path.join(ROOT, 'tl/names/%s.json' % name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.exists(p):
        print('kept', p)
        return
    open(p, 'w', encoding='utf-8').write('[\n' + ',\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n]\n')
    print('wrote', p, len(rows))


def earlier(table):
    out = {}
    for proj in ('nobunaga_ranseiki_puk_translation', 'nobunaga_soutenroku_puk_translation'):
        base = os.path.join(T.PROJECTS, proj)
        try:
            en = {r['id']: r for r in json.load(open(base + '/tl/names/%s.json' % table, encoding='utf-8'))}
            src = json.load(open(base + '/script/names/%s.json' % table, encoding='utf-8'))
        except FileNotFoundError:
            continue
        for r in src:
            e = en.get(r['id'])
            if e:
                out.setdefault(r['jp'][0], e)
    return out


notes = []
hd = heads(range(2, 14))
pr = T.Proposer()
ten = {}
tj = json.load(open(TEN + '/script/names/officers.json', encoding='utf-8'))
te = {r['id']: r for r in json.load(open(TEN + '/tl/names/officers.json', encoding='utf-8'))}
for r in tj:
    if te.get(r['id']):
        ten.setdefault(tuple(r['jp']), te[r['id']]['en'])
people = {}
for i in range(600):
    v = collections.OrderedDict()
    for n, d in SN.items():
        v.setdefault((g(d, 0x2580 + 0x5c * i, 8), g(d, 0x2588 + 0x5c * i, 8)), []).append(n)
    people[i] = v
others = collections.defaultdict(collections.Counter)
for i, v in people.items():
    n = next(iter(v))
    sp = pr.split(n, hd[i].split()[1], {})
    if sp:
        others[n[0]][sp[0]] += 1
rows = []
for i, v in people.items():
    kanji, read = hd[i].split()[:2]
    row = {'id': i}
    for k, n in enumerate(v):
        full = n[0] + n[1]
        usable = kanji == full or not any(full2 == kanji for full2 in (a + b for a, b in v)) and len(v) == 1
        if i >= 584:                                           # women: the reading is the given name only
            fam = others[n[0]].most_common(1)
            en = [T.romaji(fam[0][0]) if fam else '?', T.romaji(read, True)]
            note = '' if fam else 'family?'
        else:
            en, note = pr.propose(n, read if usable else None, others)
        t = ten.get(n)
        if t and list(t) != en:
            note += ' | Tenshouki: %s %s' % tuple(t)
            if not usable or T.squash(''.join(t)) == T.squash(''.join(en)):
                en = list(t)
        if k == 0:
            row['en'] = en
        else:
            for s in v[n]:
                row['s%d' % s] = en
        if note:
            notes.append('officer %d %s%s %s -> %s: %s' % (i, n[0], n[1], read, ' '.join(en), note))
    rows.append(row)
save('officers', rows)

src = earlier('castles')
rows = []
ch = heads([30])
for i in range(-1, 39):
    v = []
    for d in SN.values():
        x = g(d, 0x1d96 + 0x34 * i, 8)
        if x not in v:
            v.append(x)
    row = {'id': i + 1}
    for k, x in enumerate(v):
        rd = next((h.split('\u3000')[1] for h in ch if h.split('\u3000')[0] in (x + '城', x + '御坊', x + '御所')), '')
        e = src.get(x)
        r2 = rd.replace('じょう', '') if rd.endswith('じょう') else rd
        en = T.macronize(e['en'], r2) if e else T.romaji(r2)
        if not e or not rd or T.squash(en) != T.squash(T.romaji(r2)):
            notes.append('castle %d %s %s -> %s' % (i + 1, x, rd, en))
        row['en' if not k else 'alt'] = en
    rows.append(row)
save('castles', rows)

src = earlier('treasures')
th = heads([31, 32, 33, 34])
tt = {}
try:
    ttj = json.load(open(TEN + '/script/names/treasures.json', encoding='utf-8'))
except FileNotFoundError:
    ttj = []
rows = []
for i in range(200):
    x = g(data, 0x10732 + 0x20 * i, 14)
    k, rd = th[i].split('\u3000')[:2]
    e = src.get(x) or src.get(k)
    row = {'id': i}
    if e:
        row['en'] = T.macronize(e.get('short', e['en']), rd)
        if e.get('short'):
            row['full'] = T.macronize(e['en'], rd)
    else:
        row['en'] = '?' + T.romaji(rd)
    notes.append('treasure %d %s%s %s -> %s%s' % (i, x, '' if x == k else ' (header %s)' % k, rd, row['en'],
                                                 ' / ' + row['full'] if 'full' in row else ''))
    rows.append(row)
save('treasures', rows)
src = earlier('offices')
rows = []
for i in range(7):
    x = g(data, 0x12032 + 0x14 * i, 12)
    e = src.get(x)
    rows.append({'id': i, **{k: v for k, v in (e or {'en': '?'}).items() if k in ('en', 'full', 'short')}})
    notes.append('office %d %s -> %s' % (i, x, rows[-1]))
save('offices', rows)
open(os.path.join(ROOT, 'notes/names_init.txt'), 'w', encoding='utf-8').write('\n'.join(notes) + '\n')
