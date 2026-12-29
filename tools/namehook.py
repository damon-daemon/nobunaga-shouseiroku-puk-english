"""English names at the game's name getters (tables: tools/names.py; notes/phase5_names.md).

The records in RAM and in the save files keep their Japanese. The getters return English instead:
  family 0x800166c0, given 0x800166f0, full 0x80016688 (person record: family +0, given +7, full +0xe)
  princess 0x80016720 (only its given name), castle 0x80057bfc and "castle + type word" 0x80057c34,
  treasure 0x800372fc, office 0x8002e73c; the clan getter 0x8002b3c0 is built on the family getter.
Callers that build, compare or save records get the untouched getter (RAW). Lookup: the Japanese string is searched in a
sorted table; a string without an entry is shown as it is. Two readings of one family name are told apart by the full name
(xsur / xgiv). Generated officers (one kanji + ending) are put together from two small tables.
Composed names live in a ring of 8 buffers, like the game's own "%s Clan" pool.
List cells hold 19 characters; the game leaves a cell empty when the text is longer, here it is cut ("Utsunomiya Hirots.").
"""
import os, struct, sys

sys.path.insert(0, os.path.dirname(__file__))
import asm, pixfont
from asm import hi, lo
from vwf import EXE_BASE, OVL_BASE, jal, put, word

SUR, GIV, FULL, CASTLE = 0x800166c0, 0x800166f0, 0x80016688, 0x80057bfc
SUR_END, GIV_END, FULL_END, CASTLE_END = 0x800166f0, 0x80016720, 0x800166c0, 0x80057c34
IDENT = 0x800372f4                                 # jr ra; move v0, a0
TREASURE, OFFICE = 0x800372fc, 0x8002e73c
CASTLE_NAME_CALL = 0x80057c1c                      # jal 0x8005780c (returns a0) in the castle getter
STRCAT, LONG_CASTLE = 0x8008d650, 16            # names of 16 characters or more go without the type word
TYPE_WORD = (0x80057c8c, 0x80057cac, 0x80057cbc)  # jal strcat (a0 = castle's name, a1 = " Castle" ...) after it
CASTLE_COPY = 0x80057c6c                           # jal strcpy (a1 = castle) in the castle + type word getter
PRINCESS_FMT = 0x8001675c                          # jal sprintf (a2 = given name of s1) in the princess getter
VALID, STRCPY, SPRINTF = 0x80016598, 0x8008d618, 0x8008fe30
EMPTY = -0x7ea3                                    # gp offset of the getters' "" for an invalid person
RAW = {                                            # callers that need the Japanese
    SUR: [('prog', 0x80016790), ('prog', 0x800167ec),      # full name of a record from its parts
          ('prog', 0x8001d184),                            # save
          ('prog', 0x8001ecd8),                            # copy of a record
          ('prog', 0x80072634)],                           # new princess: is the name taken?
    GIV: [('prog', 0x8001679c), ('prog', 0x800167f8), ('prog', 0x8001d198), ('prog', 0x800724d0)],
    FULL: [('prog', 0x80072588), ('ETC', 0x801aa190)],     # comparisons
    CASTLE: [('prog', 0x8005b8f8)],                        # save
    TREASURE: [('prog', 0x80038550)],                      # save
    OFFICE: [('prog', 0x80038928)],                        # save
}
# list cells: "sb zero, (dst)" for a text that is too long -> (address, dst, limit register, return); s0 = text
CELLS = [(0x8001c1d0, 's1', 's3', 0x8001c1e4), (0x8002e70c, 's1', 's2', 0x8002e720), (0x80037f58, 's1', 's2', 0x80037f6c),
         (0x8005af54, 's1', 's2', 0x8005af68), (0x8007906c, 's2', 's3', 0x80079080)]
RING_N, RING_SIZE = 8, 40


def lines(tab, ring):
    """tab = {table: address}; ring = address of u32 index + RING_N buffers."""
    def load(reg, a):
        return [('lui', reg, hi(a)), ('addiu', reg, reg, lo(a))]

    def frame(*regs):
        return [('addiu', 'sp', 'sp', -0x30), ('sw', 'ra', 0x2c, 'sp')] + [
            ('sw', r, 0x18 + 4 * i, 'sp') for i, r in enumerate(regs)]

    def leave(*regs):
        return [('lw', r, 0x18 + 4 * i, 'sp') for i, r in enumerate(regs)] + [
            ('lw', 'ra', 0x2c, 'sp'), ('addiu', 'sp', 'sp', 0x30), ('jr', 'ra'), ('nop',)]

    def look(table, off, found):                   # v0 = entry of s0 + off, to `found` if there is one
        return load('a1', tab[table]) + [
            ('jal', 'find'), ('addiu', 'a0', 's0', off), ('bnez', 'v0', found), ('nop',)]

    def same(label, table):                        # getter of a plain field: English or a0 itself
        return [label + ':'] + load('a1', tab[table]) + [
            ('addiu', 'sp', 'sp', -0x18), ('sw', 'ra', 0x14, 'sp'), ('jal', 'find'), ('sw', 'a0', 0x10, 'sp'),
            ('bnez', 'v0', label + '1'), ('lw', 'a0', 0x10, 'sp'), ('nop',), ('addu', 'v0', 'a0', 'zero'),
            label + '1:', ('lw', 'ra', 0x14, 'sp'), ('addiu', 'sp', 'sp', 0x18), ('jr', 'ra'), ('nop',)]

    return [
        # find(a0 = key, a1 = table) -> v0 English / 0. Uses at, t0-t7. Table: u32 n, n x u16 offset of "key\0English\0"
        'find:',
        ('lw', 't1', 0, 'a1'),                     # hi
        ('addu', 't0', 'zero', 'zero'),            # lo
        'half:',
        ('addu', 't7', 't1', 'zero'),
        ('sltu', 'at', 't0', 't1'),
        ('beqz', 'at', 'none'),
        ('addu', 't2', 't0', 't1'),
        ('srl', 't2', 't2', 1),
        ('sll', 't3', 't2', 1),
        ('addu', 't3', 't3', 'a1'),
        ('lhu', 't3', 4, 't3'),
        ('addu', 't4', 'a0', 'zero'),
        ('addu', 't3', 't3', 'a1'),
        'cmp:',
        ('lbu', 't5', 0, 't4'),
        ('lbu', 't6', 0, 't3'),
        ('addiu', 't4', 't4', 1),
        ('bne', 't5', 't6', 'differ'),
        ('addiu', 't3', 't3', 1),
        ('bnez', 't5', 'cmp'),
        ('nop',),
        ('jr', 'ra'),
        ('addu', 'v0', 't3', 'zero'),
        'differ:',
        ('sltu', 'at', 't5', 't6'),
        ('bnez', 'at', 'half'),
        ('addu', 't1', 't2', 'zero'),              # key smaller: hi = mid
        ('addiu', 't0', 't2', 1),                  # key larger: lo = mid + 1, hi back from t7
        ('b', 'half'),
        ('addu', 't1', 't7', 'zero'),
        'none:',
        ('jr', 'ra'),
        ('addu', 'v0', 'zero', 'zero'),
    ] + [
        # ringbuf() -> v0 next buffer (uses at, t0, t1)
        'ringbuf:',
        *load('t0', ring),
        ('lw', 't1', 0, 't0'),
        ('nop',),
        ('addiu', 't1', 't1', 1),
        ('andi', 't1', 't1', RING_N - 1),
        ('sw', 't1', 0, 't0'),
        ('sll', 'at', 't1', 5),                    # x 40
        ('sll', 't1', 't1', 3),
        ('addu', 't1', 't1', 'at'),
        ('addu', 'v0', 't0', 't1'),
        ('jr', 'ra'),
        ('addiu', 'v0', 'v0', 4),
        # append(a0 = end of text, a1 = more) -> a0 new end (uses t0)
        'append:',
        ('lbu', 't0', 0, 'a1'),
        ('addiu', 'a1', 'a1', 1),
        ('sb', 't0', 0, 'a0'),
        ('bnez', 't0', 'append'),
        ('addiu', 'a0', 'a0', 1),
        ('jr', 'ra'),
        ('addiu', 'a0', 'a0', -1),

        # family(a0 = record) -> v0
        'family:', *frame('s0'),
        ('addu', 's0', 'a0', 'zero'),
        *look('xsur', 0xe, 'family1'), *look('sur', 0, 'family1'),
        ('addu', 'v0', 's0', 'zero'),
        'family1:', *leave('s0'),

        # given(a0 = record) -> v0
        'given:', *frame('s0', 's1', 's2'),
        ('addu', 's0', 'a0', 'zero'),
        *look('xgiv', 0xe, 'given1'), *look('giv', 7, 'given1'),
        ('lbu', 't0', 7, 's0'),                    # generated: first character + ending
        ('lbu', 't1', 8, 's0'),
        ('sb', 't0', 0x10, 'sp'),
        ('sb', 't1', 0x11, 'sp'),
        ('sb', 'zero', 0x12, 'sp'),
        *load('s2', tab['first']), *look('end', 9, 'gen'),
        *load('s2', tab['first2']), *look('end2', 9, 'gen'),
        'gen0:',
        ('b', 'given1'),
        ('addiu', 'v0', 's0', 7),
        'gen:',
        ('addu', 's1', 'v0', 'zero'),
        ('addu', 'a1', 's2', 'zero'),
        ('jal', 'find'),
        ('addiu', 'a0', 'sp', 0x10),
        ('beqz', 'v0', 'gen0'),
        ('addu', 'a1', 'v0', 'zero'),
        ('jal', 'ringbuf'),
        ('nop',),
        ('addu', 's2', 'v0', 'zero'),
        ('jal', 'append'),
        ('addu', 'a0', 'v0', 'zero'),
        ('jal', 'append'),
        ('addu', 'a1', 's1', 'zero'),
        ('addu', 'v0', 's2', 'zero'),
        'given1:', *leave('s0', 's1', 's2'),

        # the getters: "" for an invalid person
        'sur:', *frame('s0'),
        ('jal', VALID),
        ('addu', 's0', 'a0', 'zero'),
        ('beqz', 'v0', 'sur1'),
        ('addiu', 'v0', 'gp', EMPTY),
        ('jal', 'family'),
        ('addu', 'a0', 's0', 'zero'),
        'sur1:', *leave('s0'),
        'giv:', *frame('s0'),
        ('jal', VALID),
        ('addu', 's0', 'a0', 'zero'),
        ('beqz', 'v0', 'giv1'),
        ('addiu', 'v0', 'gp', EMPTY),
        ('jal', 'given'),
        ('addu', 'a0', 's0', 'zero'),
        'giv1:', *leave('s0'),
        'full:', *frame('s0', 's1', 's2'),
        ('jal', VALID),
        ('addu', 's0', 'a0', 'zero'),
        ('beqz', 'v0', 'full1'),
        ('addiu', 'v0', 'gp', EMPTY),
        ('jal', 'family'),
        ('addu', 'a0', 's0', 'zero'),
        ('addu', 's1', 'v0', 'zero'),
        ('jal', 'given'),
        ('addu', 'a0', 's0', 'zero'),
        ('addu', 's2', 'v0', 'zero'),
        ('bne', 's1', 's0', 'join'),               # both parts unknown: the Japanese full name
        ('addiu', 'at', 's0', 7),
        ('bne', 's2', 'at', 'join'),
        ('nop',),
        ('b', 'full1'),
        ('addiu', 'v0', 's0', 0xe),
        'join:',
        ('jal', 'ringbuf'),
        ('nop',),
        ('addu', 's0', 'v0', 'zero'),
        ('addu', 'a0', 'v0', 'zero'),
        ('jal', 'append'),
        ('addu', 'a1', 's1', 'zero'),
        ('lbu', 't0', 0, 's2'),
        ('lbu', 't1', 0, 's1'),
        ('beqz', 't0', 'joined'),
        ('addiu', 't0', 'zero', 0x20),
        ('beqz', 't1', 'nospace'),
        ('nop',),
        ('sb', 't0', 0, 'a0'),
        ('addiu', 'a0', 'a0', 1),
        'nospace:',
        ('jal', 'append'),
        ('addu', 'a1', 's2', 'zero'),
        'joined:',
        ('addu', 'v0', 's0', 'zero'),
        'full1:', *leave('s0', 's1', 's2'),

        # sprintf(a0, a1, a2 = given name) of the princess getter (s1 = record)
        'princess:',
        ('addiu', 'sp', 'sp', -0x20),
        ('sw', 'ra', 0x1c, 'sp'),
        ('sw', 'a0', 0x10, 'sp'),
        ('sw', 'a1', 0x14, 'sp'),
        ('jal', 'given'),
        ('addu', 'a0', 's1', 'zero'),
        ('lw', 'a0', 0x10, 'sp'),
        ('lw', 'a1', 0x14, 'sp'),
        ('lw', 'ra', 0x1c, 'sp'),
        ('addiu', 'sp', 'sp', 0x20),
        ('j', SPRINTF),
        ('addu', 'a2', 'v0', 'zero'),

        *same('castle', 'castle'), *same('treasure', 'treasure'), *same('office', 'office'),
        # strcpy(a0, a1 = castle)
        'castlecopy:',
        ('addiu', 'sp', 'sp', -0x18),
        ('sw', 'ra', 0x14, 'sp'),
        ('sw', 'a0', 0x10, 'sp'),
        ('jal', 'castle'),
        ('addu', 'a0', 'a1', 'zero'),
        ('lw', 'a0', 0x10, 'sp'),
        ('lw', 'ra', 0x14, 'sp'),
        ('addiu', 'sp', 'sp', 0x18),
        ('j', STRCPY),
        ('addu', 'a1', 'v0', 'zero'),
        # strcat(a0 = castle, a1 = type word) unless the name is too long for the panels (Yoshida-Koriyama)
        'typeword:',
        ('addu', 't0', 'a0', 'zero'),
        'typenext:',
        ('lbu', 't1', 0, 't0'),
        ('nop',),
        ('bnez', 't1', 'typenext'),
        ('addiu', 't0', 't0', 1),
        ('subu', 't0', 't0', 'a0'),                # length + 1
        ('slti', 't0', 't0', LONG_CASTLE + 1),
        ('beqz', 't0', 'typeend'),
        ('nop',),
        ('j', STRCAT),
        ('nop',),
        'typeend:',
        ('jr', 'ra'),
        ('nop',),
    ] + [x for i, (_, dst, limit, back) in enumerate(CELLS) for x in [
        'cell%d:' % i,                             # limit - 2 characters, ".", NUL
        ('addu', 't0', 's0', 'zero'),
        ('addu', 't1', dst, 'zero'),
        ('addiu', 't2', limit, -2),
        'cell%dc:' % i,
        ('blez', 't2', 'cell%de' % i),
        ('lbu', 't3', 0, 't0'),
        ('addiu', 't0', 't0', 1),
        ('addiu', 't2', 't2', -1),
        ('sb', 't3', 0, 't1'),
        ('b', 'cell%dc' % i),
        ('addiu', 't1', 't1', 1),
        'cell%de:' % i,
        ('addiu', 't4', 'zero', 0x2e),
        ('sb', 't4', 0, 't1'),
        ('sb', 'zero', 1, 't1'),
        ('j', back),
        ('addu', 'v0', dst, 'zero'),
    ]]


def pack(heap, table):
    """Put {key: English} into the heap; returns its address."""
    blob, at = bytearray(), []
    for k in sorted(table):
        at.append(4 + 2 * len(table) + len(blob))
        blob += k + b'\0' + pixfont.encode(table[k]) + b'\0'
    return heap.put(struct.pack('<I%dH' % len(at), len(at), *at) + blob, 4)


def apply(exe, overlays, heap, tables):
    """tables = names.load(); patches the program and the overlays in place."""
    img = lambda n: (exe, EXE_BASE) if n == 'prog' else (overlays[n], OVL_BASE)

    def want(name, va, *words):
        data, base = img(name)
        have = tuple(word(data, va + 4 * i, base) for i in range(len(words)))
        if have != words:
            raise ValueError('unexpected code at %s %x: %s' % (name, va, ' '.join('%08x' % w for w in have)))

    for a in (IDENT, 0x8005780c, 0x80031af4):
        want('prog', a, 0x03e00008, 0x00801021)    # they return a0
    raw = {TREASURE: IDENT, OFFICE: IDENT}
    for a, b in ((SUR, SUR_END), (GIV, GIV_END), (FULL, FULL_END), (CASTLE, CASTLE_END)):
        raw[a] = heap.put(exe[a - EXE_BASE:b - EXE_BASE])      # position independent (relative branches, jal)
    tab = {k: pack(heap, t) for k, t in tables.items()}
    ring = heap.alloc(4 + RING_N * RING_SIZE)
    ls = lines(tab, ring)
    size = 4 * sum(not isinstance(x, str) for x in ls)
    at = heap.put(bytes(size))
    heap.written.pop()
    code = asm.assemble(at, ls)
    put(exe, at, code)
    heap.written.append((at, code))
    lab = asm.labels(at, ls)

    for fn, sites in RAW.items():
        for name, va in sites:
            want(name, va, jal(fn))
            data, base = img(name)
            put(data, va, struct.pack('<I', jal(raw[fn])), base)
    for va, name, first in ((SUR, 'sur', 0x27bdffe8), (GIV, 'giv', 0x27bdffe8), (FULL, 'full', 0x27bdffe8),
                            (TREASURE, 'treasure', 0x08000000 | IDENT >> 2 & 0x3FFFFFF),
                            (OFFICE, 'office', 0x08000000 | 0x80031af4 >> 2 & 0x3FFFFFF)):
        want('prog', va, first)
        put(exe, va, asm.assemble(va, [('j', lab[name]), ('nop',)]))
    for va, old, name in ((CASTLE_NAME_CALL, 0x8005780c, 'castle'), (CASTLE_COPY, STRCPY, 'castlecopy'),
                          (PRINCESS_FMT, SPRINTF, 'princess')):
        want('prog', va, jal(old))
        put(exe, va, struct.pack('<I', jal(lab[name])))
    for va in TYPE_WORD:
        want('prog', va, jal(STRCAT))
        put(exe, va, struct.pack('<I', jal(lab['typeword'])))
    for i, (va, dst, _, back) in enumerate(CELLS):
        want('prog', va, 0xa0000000 | asm.R[dst] << 21, 0x10000000 | (back - va - 8) >> 2)
        put(exe, va, asm.assemble(va, [('j', lab['cell%d' % i]), ('nop',)]))
    return lab
