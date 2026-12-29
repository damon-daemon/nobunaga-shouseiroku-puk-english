"""Redraw the Japanese lettering of the pictures (standard TIMs) in English at build time.

Pictures keep size, depth, palette and file position: only pixel indexes change. Nothing of the
original is stored here: backgrounds are repaired from the picture's own pixels, letters are
original drawings (NARROW below, tinyfont.py, pixfont.py). Words: tl/gfx.txt.
The title logo (GRP/AREA) stays Japanese; HEX/MAPMARK has lettering but no program loads it.

usage: gfx.py out.png     # before / after sheet of every redrawn picture
"""
import os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pixfont, setup, tinyfont

TL = os.path.join(setup.TL, 'gfx.txt')
FILES = {'ATKGRP': 'ATK/ATKGRP.NB7', 'HEXMARK1': 'HEX/HEXMARK1.BIN', 'HEXMARK2': 'HEX/HEXMARK2.BIN',
         'MAINMARK': 'GRP/MAINMARK.NB7', 'HEXBG': 'HEX/HEXBG.BIN'}

# Narrow letters for the 28-px button plates: 9 rows from the cap top to the baseline
NARROW = {k: v.split() for k, v in (l.split(' ', 1) for l in """
A .##. #..# #..# #..# #### #..# #..# #..# #..#
B ###. #..# #..# #..# ###. #..# #..# #..# ###.
D ###. #..# #..# #..# #..# #..# #..# #..# ###.
F #### #... #... #... ###. #... #... #... #...
I ### .#. .#. .#. .#. .#. .#. .#. ###
M #...# ##.## ##.## #.#.# #.#.# #...# #...# #...# #...#
R ###. #..# #..# #..# ###. #.#. #..# #..# #..#
S .### #... #... #... .##. ...# ...# ...# ###.
T ##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#.. ..#.. ..#..
W #...# #...# #...# #...# #.#.# #.#.# #.#.# #.#.# .#.#.
Y #...# #...# #...# .#.#. .#.#. ..#.. ..#.. ..#.. ..#..
a ... ... ... ##. ..# .## #.# #.# .##
c ... ... ... .## #.. #.. #.. #.. .##
d ..# ..# ..# .## #.# #.# #.# #.# .##
e ... ... ... .#. #.# #.# ### #.. .##
i # . . # # # # # #
k #.. #.. #.. #.# #.# ##. ##. #.# #.#
l # # # # # # # # #
m ..... ..... ..... ####. #.#.# #.#.# #.#.# #.#.# #.#.#
n ... ... ... ##. #.# #.# #.# #.# #.#
o ... ... ... .#. #.# #.# #.# #.# .#.
p ... ... ... ##. #.# #.# #.# #.# ##. #.. #..
r ... ... ... #.# ##. #.. #.. #.. #..
s ... ... ... .## #.. #.. .#. ..# ##.
t .#. .#. .#. ### .#. .#. .#. .#. .##
u ... ... ... #.# #.# #.# #.# #.# .##
v ... ... ... #.# #.# #.# #.# .#. .#.
""".strip().split('\n'))}
TALL = {c: [r[i] for i in (0, 1, 1, 2, 3, 3, 4)] for c, r in tinyfont.SMALL.items() if len(r) == 5}
TALL['|'] = ['#'] * 7
TALL['R'] = '###. #..# #..# ###. #.#. #..# #..#'.split()   # 3 px wide it looks like an A or a B


def ink(text, font):
    """(width, {(x, y)}) of a word, y 0 = cap top."""
    if font == 'pix':
        g, out, x = pixfont.glyphs(), set(), 0
        for c in text:
            rows, adv = g[c]
            out |= {(x + b, y - pixfont.TOP) for y, r in enumerate(rows) for b in range(8) if r & 0x80 >> b}
            x += adv
        return x - pixfont.SPACING, out
    w, _, pts = tinyfont.render(text, font)
    return w, pts


class Tim:
    """Pixels of TIM number n of a file."""
    def __init__(self, data, n):
        for i, (o, pal, bpp, w, h) in enumerate(tims(data)):
            if i == n:
                break
        else:
            raise ValueError('no TIM %d' % n)
        self.o, self.bpp, self.w, self.h = o, bpp, w, h
        self.rgb = [((c & 31) << 3, (c >> 5 & 31) << 3, (c >> 10 & 31) << 3) for c in pal]
        raw = data[o:o + w * h * bpp // 8]
        self.px = bytearray(raw if bpp == 8 else (v for b in raw for v in (b & 15, b >> 4)))

    def get(self, x, y):
        return self.px[y * self.w + x]

    def put(self, x, y, v):
        assert 0 <= x < self.w and 0 <= y < self.h and v < len(self.rgb), (x, y, v)
        self.px[y * self.w + x] = v

    def index(self, rgb):
        r, g, b = rgb >> 16, rgb >> 8 & 255, rgb & 255
        return min(range(len(self.rgb)), key=lambda i: sum((p - q) ** 2 for p, q in zip(self.rgb[i], (r, g, b))))

    def store(self, buf):
        p = self.px
        raw = bytes(p) if self.bpp == 8 else bytes(p[i] | p[i + 1] << 4 for i in range(0, len(p), 2))
        buf[self.o:self.o + len(raw)] = raw


def tims(d):
    """(pixel offset, palette, bits, w, h) of every TIM with a palette."""
    o = 0
    while o + 20 <= len(d):
        if d[o:o + 4] == b'\x10\0\0\0' and struct.unpack_from('<I', d, o + 4)[0] in (8, 9):
            bpp = 8 if d[o + 4] & 1 else 4
            n, _, _, w, h = struct.unpack_from('<IHHHH', d, o + 8)
            p = o + 8 + n
            if n == 12 + w * h * 2 and p + 12 <= len(d):
                pal = struct.unpack_from('<%dH' % (w * h), d, o + 20)
                n, _, _, w, h = struct.unpack_from('<IHHHH', d, p)
                if n == 12 + w * h * 2 and w:
                    yield p + 12, pal, bpp, w * 16 // bpp, h
                    o = p + n
                    continue
        o += 4


def noise(x, y):
    return (x * 7919 ^ y * 104729 ^ x * y * 31) % 97


def letters(t, pts, x0, y0, fill, shadow=None, around=False):
    pts = {(x + x0, y + y0) for x, y in pts}
    if shadow is not None:
        near = [(1, 1), (1, 0), (0, 1)] + ([(-1, 0), (0, -1), (-1, 1), (1, -1), (-1, -1)] if around else [])
        for x, y in {(x + a, y + b) for x, y in pts for a, b in (near if around else near[:1])} - pts:
            t.put(x, y, shadow)
    for x, y in pts:
        t.put(x, y, fill)
    return pts


def button(t, text):
    """32x48 command button: the plate under the picture is rows 31-44, columns 1-28."""
    base, spot = t.index(0x606060), t.index(0x989090)
    w, pts = ink(text, NARROW)
    if w > 27:
        raise ValueError('%s: %d px, room for 27' % (text, w))
    for y in range(31, 45):
        for x in range(1, 29):
            t.put(x, y, spot if noise(x, y) < 9 else base)
    x0 = 1 + (28 - w) // 2
    pts = letters(t, pts, x0, 33, t.index(0xd8d0d8), t.index(0x383030))
    for x, y in pts:                                    # gold where a stroke begins, like the original
        if (x - 1, y) not in pts and (x, y - 1) not in pts and (x - 1, y - 1) not in pts:
            t.put(x, y, t.index(0xe8d050))


def mark(t, text):
    """16x16 mark: a bevelled plate with a colour per row (ATKGRP) or a flat one (MAINMARK)."""
    w, pts = ink(text.replace('I', '|') if text != 'DIP' else text, TALL)
    x0 = 2 + (12 - w) // 2
    if x0 < 2:
        raise ValueError('%s: %d px, room for 12' % (text, w))
    if len({t.get(14, y) for y in range(3, 14)}) > 2:   # shaded plate
        rows = {}
        for y in range(2, 14):                          # the plate colour is the commonest one that is no lettering
            seen = [t.get(x, y) for x in range(2, 14)]
            light, dark = t.get(14, y), t.get(15, y)
            seen = [v for v in seen if v not in (light, dark)] or seen
            rows[y] = max(sorted(set(seen)), key=seen.count)
        edge = {y: (t.get(14, y), t.get(15, y)) for y in rows}
        for y in rows:
            for x in range(2, 14):
                t.put(x, y, rows[y])
        for x, y in pts:                                # no shadow inside a letter: it clogs the 1-px gaps
            if x + x0 + 1 < 14 and not ((x, y + 1) in pts and (x + 2, y + 1) in pts):
                t.put(x + x0 + 1, y + 6, edge[y + 6][1])
        for x, y in pts:
            t.put(x + x0, y + 5, edge[y + 5][0])
        return
    pressed = t.get(1, 0) == t.index(0x181818)
    lit = t.index(0xc0d8c0) if pressed else next(v for v in (1, 9) if v in t.px)
    for y in range(1, 15):
        for x in range(1, 15):
            t.put(x, y, t.index(0x808080))
    open_ = {(x, y) for x, y in pts if not ((x, y + 1) in pts and (x + 2, y + 1) in pts)}
    letters(t, open_, x0, 4, lit, t.index(0x181818))
    letters(t, pts, x0, 4, lit)


def weather(t, text, n):
    """80x16 bar: the kanji sits at columns 32-47; its ground is copied from both sides of it."""
    old = bytes(t.px)
    for y in range(1, 15):
        for x in range(32, 48):
            src = x - 8 if x < 40 else x + 8
            if n == 21:                                 # clear sky: level streaks
                src = 31 if x < 40 else 48
            t.put(x, y, old[y * 80 + src])
    fill, line = {20: (0x50e8f0, 0x081870), 21: (0xf0f098, 0x081870),
                  22: (0xf8f8f8, 0x081870), 23: (0x404040, 0xf8f8f8)}[n]
    w, pts = ink(text, 'pix')
    letters(t, pts, 40 - w // 2, 4 if 'y' not in text else 3, t.index(fill), t.index(line), around=True)


def battle(t, text):
    """Field battle screen: the heading and the two labels (32x16 plates at 144, 34 / 52)."""
    head, *labels = text.split('|')
    old = bytes(t.px)
    kanji = {i for i, c in enumerate(t.rgb) if min(c) >= 0xc8}
    hit = {(x, y) for y in range(14, 32) for x in range(148, 170) if old[y * t.w + x] in kanji or t.rgb[old[y * t.w + x]] == (0, 0, 0)}
    for x, y in {(x + a, y + b) for x, y in hit for a in (-1, 0, 1) for b in (-1, 0, 1)}:
        t.put(x, y, old[y * t.w + x - 24])
    w, pts = ink(head, 'pix')
    letters(t, pts, 160 - w // 2, 19, t.index(0xd0d0d0), t.index(0x000008), around=True)
    for label, top in zip(labels, (34, 52)):
        for y in range(top + 2, top + 14):
            for x in range(147, 173):                   # plate texture from its clean first and last rows
                k = noise(x, y)
                t.put(x, y, old[(top + (1 if k % 2 else 14)) * t.w + x + k % 3 - 1])
        w, pts = ink(label, NARROW)
        letters(t, pts, 160 - w // 2, top + 4, t.index(0xc89820), t.index(0x101010), around=True)


def load():
    out = {}
    for l in open(TL, encoding='utf-8'):
        if l.strip() and not l.startswith('#'):
            key, text = l.rstrip('\n').split('\t')
            name, n = key.split(':')
            out.setdefault(name, []).append((int(n), text))
    return out


def redraw(name, t, n, text):
    if name == 'HEXBG':
        battle(t, text)
    elif name == 'HEXMARK2':
        weather(t, text, n)
    elif (t.w, t.h) == (32, 48):
        button(t, text)
    else:
        mark(t, text)


def apply(read):
    """{iso path: bytes} of the redrawn files; read(path) -> clean bytes."""
    out = {}
    for name, items in load().items():
        clean = read(FILES[name])
        buf = bytearray(clean)
        for n, text in items:
            t = Tim(clean, n)
            redraw(name, t, n, text)
            t.store(buf)
        out[FILES[name]] = bytes(buf)
    return out


def sheet(path):
    import iso
    from PIL import Image
    disc = iso.Disc(setup.CLEAN)
    recs = disc.records()
    read = lambda p: disc.file(p, recs)
    new = apply(read)
    out, x, y, rh = Image.new('RGB', (1400, 1500), (0, 60, 0)), 0, 0, 0
    for name, items in load().items():
        s = 2 if name == 'HEXBG' else 5
        for n, _ in items:
            for d in (read(FILES[name]), new[FILES[name]]):
                t = Tim(d, n)
                im = Image.new('RGB', (t.w, t.h))
                im.putdata([t.rgb[v] for v in t.px])
                if name == 'HEXBG':
                    im = im.crop((100, 0, 220, 80))
                    im = im.resize((im.width * 2, im.height * 2), 0)
                im = im.resize((im.width * s, im.height * s), 0)
                if x + im.width > out.width:
                    x, y, rh = 0, y + rh + 4, 0
                out.paste(im, (x, y))
                x, rh = x + im.width + 4, max(rh, im.height)
    out.crop((0, 0, out.width, y + rh)).save(path)


if __name__ == '__main__':
    sheet(sys.argv[1])
