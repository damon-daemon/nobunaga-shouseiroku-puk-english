"""Proportional Latin font in the text renderer (notes/survey/survey.md "Renderer", notes/phase3_vwf.md).

The text layer is a 4bpp 320x240 page at VRAM (0x1e0, 0). draw_char 0x80032564 keeps a pixel cursor and
draws each glyph through 0x80032080 (fetch 1bpp glyph, colour expansion, opaque upload); the upload
0x800142e8 only takes x in steps of 4 pixels. Every string starts at a multiple of 4 (set_xy 0x80031d8c
rounds), so a letter at another x always continues the glyph drawn just before it. The patch:
  - frees the 12-px level-1 kanji font (65 KB, only read at 0x80014a9c) as Heap; small kanji come from the
    BIOS font squeezed to 12x11 instead (small_kanji), for Japanese that is still untranslated;
  - half_glyph: single-byte codes of tools/pixfont.py come from its glyphs, in both half-width fonts (the
    small one is the same drawing two rows higher); other codes keep the game's glyphs;
  - half_adv: the advance of a single byte is its width (+1 in the bold modes 1 and 4);
  - vblit: uploads only the 4-px cells the glyph's advance touches, shifted into place, with the first
    cell's left pixels taken from the glyph before (a copy in RAM: no VRAM readback);
  - space: spaces that pad a number (followed by a digit; at the start of the string, after a colour code
    or after another space) are as wide as a digit, so "%5d" columns stay aligned. The space right after a
    word keeps its width: write "Gold %5d", not "Gold%6d";
  - blank: a run of spaces that ends the string (or is all of it) keeps 8 px a space: the game wipes old text with it;
  - measure: the game centres text and sizes windows by counting bytes * 8; its measuring calls now return
    the pixel width in 8-px units, rounded up;
  - wrap_copy: the officer profile and the battle speeches are wrapped again by the game: now by words, in pixels;
  - cells: CELL_CODE + 2 bytes (progstr.py {@N}) continues at N pixels from the start of the line;
  - icons: the message window (paint 0x80046594) prints its text, then draws up to two button icons at a
    column / line set by the program for the Japanese text. The code ICON_CODE in our text takes 16 px and
    stores its own pixel position there instead; the program's columns and lines are kept as pixels too.
"""
import os, struct, sys

sys.path.insert(0, os.path.dirname(__file__))
import asm, pixfont

EXE_BASE, OVL_BASE = 0x80010000 - 0x800, 0x80190000
SMALL_L1, SMALL_L1_END = 0x800bc9ec, 0x800cc8bc    # 12-px level-1 kanji glyphs: freed
GP_X, GP_MODE, GP_OFFX, GP_OFFY = -0x5dc4, -0x5dc8, -0x5df8, -0x5df4
HALF16, HALF11, SMALL_KANJI = 0x80014284, 0x800141f0, 0x80014ad4     # glyph fetch (a0 code, a1 buffer)
BIOS_KANJI, UPLOAD, UPLOAD_CALL = 0x80090904, 0x800142e8, 0x80032018
LOAD_RECT = 0x800131b0                             # (VRAM x, y, w in halfwords, h, 0x10(sp) data) + DrawSync
HALF_ADV_AT = 0x80032754                           # lw v0, x; nop; addi v0, v0, 8; sw v0, x
DRAW_CHAR, SPACE_CALL = 0x80032564, 0x80032858     # print_string's call for plain single bytes
STRLEN, MEASURE = 0x8008f690, 0x8008d690
LAYER_X = 0x1e0
DIGIT_SPACE = 0xff                                 # internal code: a space as wide as a digit
WIDE_SPACE = 0x1f                                  # internal code: a space of 8 px
ICON_CODE = 0x7f                                   # place of a button icon (text.py {B})
GP_Y = -0x5dc0
CELL_CODE, GP_X0 = 0x1e, -0x5dbc                 # + 0x40 | N >> 6, 0x40 | N & 63; x at the start of the line
ICON_ID, ICON_X, ICON_Y = (-0x5d2c, -0x5d28), (-0x5d24, -0x5d1c), (-0x5d20, -0x5d18)     # first, second icon
ICON_SET = (0x800502d4, 0x800502e4)                # (a0 icon, a1 column, a2 line)
ICON_MUL = ((0x800466fc, 0x80046714), (0x80046770, 0x80046788))      # paint: column * 8; line * 20
WINDOW_PRINT, PRINT_STRING = 0x800465f8, 0x80032778
MARKS, DRAW_MARK = (0x80046804, 0x80046844), 0x8005435c    # message 51115: two map marks at x 0 / 0x80, line 1
WINDOW_SIZE, WINDOW_SIZE_END = 0x80045fe0, 0x80046044      # longest line in bytes, number of lines
THREE_BUTTONS = 0x800729f0                         # return address of the three-button window's call
# screen positions moved for longer English: overlay, address, old instruction, new immediate
LAYOUT = [('UNIT', 0x801958fc, 0x240500d8, 0xac), ('UNIT', 0x80196dd8, 0x240500d8, 0xac),    # officer details: castle, x
          ('UNIT', 0x801a8794, 0x24050084, 0x98), ('UNIT', 0x801a884c, 0x24050084, 0x98),      # unit window: work in progress, right of its icon
          ('prog', 0x8003f448, 0x24050060, 0x88),                                             # castle map: prompt after the castle, x
          ('ATTACK', 0x801b22f4, 0x2405006c, 0x7c),   # siege army panel: unit column, x
          ('ATTACK', 0x801b1c2c, 0x2406006c, 0x74), ('ATTACK', 0x801b1c6c, 0x2045006c, 0x74),      # its selection: touch area, box, x
          ('ATTACK', 0x801b1cf8, 0x20450064, 0x6c),                                           # its selection: hand, x
          ('ATTACK', 0x801a3104, 0x24050070, 0x68),                                           # siege confirmation: army leaders, x
          ('ATTACK', 0x801a1014, 0x24060020, 0x28),                                           # siege lesson: target mark inside its window, x
          ('COMMAND', 0x80192284, 0x24050070, 0x68),                                         # trade: castle name before the gold, x
          ('UNIT', 0x801909b4, 0x24020020, 0x26), ('UNIT', 0x80190a40, 0x24020020, 0x26),     # officer edit window: ten skill buttons, width
          ('UNIT', 0x80190a18, 0x22730024, 0x26), ('UNIT', 0x80190aa4, 0x22730024, 0x26),      # and distance
          ('UNIT', 0x801956d0, 0x24060020, 0x26), ('UNIT', 0x8019585c, 0x24060020, 0x26),     # officer details: the same ten, width
          ('UNIT', 0x801956e4, 0x26730020, 0x26), ('UNIT', 0x80195870, 0x26730020, 0x26),      # and distance
          ('UNIT', 0x80196948, 0x24060020, 0x26), ('UNIT', 0x80196ad4, 0x24060020, 0x26),     # its second version
          ('UNIT', 0x8019695c, 0x26730020, 0x26), ('UNIT', 0x80196ae8, 0x26730020, 0x26),
          ('UNIT', 0x801947c8, 0x240600d8, 0xac), ('UNIT', 0x801947b0, 0x24020050, 0x6c),     # tutorial: frame around the castle
          ('UNIT', 0x801948d0, 0x240200a0, 0xbe), ('UNIT', 0x801949cc, 0x240200a0, 0xbe)] + [     # tutorial: frames around the rows
          ('UNIT', va, 0x24020020, 0x26) for va in (0x801948f8, 0x8019491c, 0x80194944, 0x80194974, 0x8019499c,       # and each skill
                                                    0x801949f0, 0x80194a14, 0x80194a3c, 0x80194a64, 0x80194a8c)] + [
          ('UNIT', va, 0x24460000 | 0x20 * n, 0x26 * n) for row in ((0x80194934, 0x8019495c, 0x8019498c, 0x801949b4),
                                                                    (0x80194a2c, 0x80194a54, 0x80194a7c, 0x80194aa4))
          for n, va in enumerate(row, 1)]
CLAN, CLAN_CELL = 0x8002b3c0, 0x8005a890           # a0 -> "X Clan" (own buffer); its call for the castle list's column
# strlen calls whose result is multiplied into pixels
# centred to the pixel (strlen_exact): large buttons, list headers (jal strlen .. sll v0, 3), small buttons (own arithmetic)
BUTTON_XY, HEADER_XY = 0x8004bd2c, 0x80048160      # their set_xy calls
BUTTON_CENTRE, HEADER_CENTRE, SMALL_CENTRE = 0x8004bc54, 0x80048134, 0x8004bcac
STRLEN_PX = {'prog': (0x80046fa0,),
             'COMMAND': (0x801a79e8, 0x801a7f94, 0x801a8348), 'UNIT': (0x801a5618,)}
FLOW = (0x801a7f94, 0x801a8348)                    # of these: x of the next item, rounded up; the rest centre

WRAP_COPY = 0x8005705c                             # (text, buffer, bytes per line): officer / princess profile, battle speech
DOT = 2                                            # width of "."
# "%-Ns" on the castle map -> padding to pixels: (load of the format, old instruction, sprintf call, width)
SPRINTF = 0x8008fe30
PADDED = ((0x8003d908, 0x2785878c, 0x8003d90c, 120),   # castle under the cursor (x 8, prompt at 0x88)
          (0x8003d99c, 0x27858794, 0x8003d9a0, 104),   # clan under the cursor (x 0x18)
          (0x8003ec2c, 0x2785877c, 0x8003ec30, 104),   # officers to move: name
          (0x8003ec78, 0x24a5f440, 0x8003ec7c, 112))   # and castle
BLANK = (0x8003d9fc, 0x3c05800d, 0x8003da08, 0x24a5f504)     # ten spaces that wipe the name under the cursor
PANEL_CASTLE, CASTLE_TYPE, CASTLE = 0x8003eeec, 0x80057c34, 0x80057bfc     # castle map panel: name without " Castle", the clan is beside it
NUMBER_PRINT = 0x800229d0                          # number box: its cursor moves 8 px a digit
MESSAGE_END, PUT_BYTE, MESSAGE = 0x80045a84, 0x800445e8, 0x8014c118     # jal PUT_BYTE(0) at the end of an expanded message
CELL_CUT, CELL_TEXT = 0x80047f64, 0x286            # list cells: sb zero, 0x286(v0): the text ends at the column width


def word(img, va, base=EXE_BASE):
    return struct.unpack_from('<I', img, va - base)[0]


def put(img, va, data, base=EXE_BASE):
    img[va - base:va - base + len(data)] = data


def jal(target):
    return 0x0c000000 | target >> 2 & 0x3FFFFFF


class Heap:
    """Free RAM in the program image: put() and code() place data, verify() checks it at the end."""
    def __init__(self, exe, lo, hi):
        self.exe, self.lo, self.hi, self.top = exe, lo, hi, lo
        self.written = []
        put(exe, lo, bytes(hi - lo))

    def alloc(self, size, align=4):
        self.top += -self.top % align
        a = self.top
        self.top += size
        if self.top > self.hi:
            raise ValueError('free RAM exhausted (%d bytes over)' % (self.top - self.hi))
        return a

    def put(self, data, align=4):
        a = self.alloc(len(data), align)
        put(self.exe, a, data)
        self.written.append((a, bytes(data)))
        return a

    def code(self, fn, *args):
        """Place fn(address, *args) -> machine code (its length must not depend on the address)."""
        return self.put(fn(self.top + -self.top % 4, *args))

    def verify(self):
        bad = [hex(a) for a, d in self.written if self.exe[a - EXE_BASE:a - EXE_BASE + len(d)] != d]
        if bad:
            raise ValueError('free RAM overwritten after placement at %s' % ' '.join(bad[:10]))


def tables():
    """(index[256], width[256], glyphs): index 0 = the game's own glyph."""
    index, width, art = bytearray(256), bytearray([8] * 256), bytearray(16)
    g = pixfont.glyphs()
    chars = {(pixfont.EXTRA.get(c) or ord(c)): v for c, v in g.items()}
    chars[DIGIT_SPACE] = (bytes(16), g['0'][1])
    chars[WIDE_SPACE] = (bytes(16), 8)
    chars[ICON_CODE] = (bytes(16), 16)
    for code, (rows, adv) in sorted(chars.items()):
        index[code], width[code] = len(art) // 16, adv
        art += rows
    return bytes(index), bytes(width), bytes(art)


def _width(code, index, width):
    """Lines: v1 = advance of `code` (a register; >= 256: 8) in the current font mode. Uses at, t9."""
    hi, lo = asm.hi, asm.lo
    return [
        ('sltiu', 'at', code, 256),
        ('beqz', 'at', 'w_end'),
        ('addiu', 'v1', 'zero', 8),
        ('lui', 'at', hi(width)),
        ('addu', 'at', 'at', code),
        ('lbu', 'v1', lo(width), 'at'),
        ('lui', 'at', hi(index)),
        ('addu', 'at', 'at', code),
        ('lbu', 't9', lo(index), 'at'),
        ('nop',),
        ('beqz', 't9', 'w_end'),
        ('lw', 't9', GP_MODE, 'gp'),
        ('addiu', 'at', 'zero', 1),
        ('beq', 't9', 'at', 'w_bold'),
        ('addiu', 'at', 'zero', 4),
        ('bne', 't9', 'at', 'w_end'),
        ('nop',),
        'w_bold:',
        ('addiu', 'v1', 'v1', 1),
        'w_end:',
    ]


def half_adv(at, index, width):
    """v0 = x + advance of the character in s0 (draw_char's)."""
    return asm.assemble(at, _width('s0', index, width) + [
        ('lw', 'v0', GP_X, 'gp'),
        ('jr', 'ra'),
        ('addu', 'v0', 'v0', 'v1'),
    ])


def half_glyph(at, index, art, small, back):
    """Glyph fetch (a0 code, a1 16-byte buffer): ours, else on with the original at `back`."""
    hi, lo = asm.hi, asm.lo
    copy = [
        ('lbu', 't1', 1, 't0'),                    # a capital's macron (row 1) moves to row 0
        ('lbu', 't2', 2, 't0'),
        ('addiu', 't3', 'zero', 13),
        ('or', 't1', 't1', 't2'),
        ('sb', 't1', 0, 'a1'),
        'copy:',
        ('lbu', 't1', 3, 't0'),
        ('addiu', 't0', 't0', 1),
        ('addiu', 't3', 't3', -1),
        ('sb', 't1', 1, 'a1'),
        ('bnez', 't3', 'copy'),
        ('addiu', 'a1', 'a1', 1),
        ('sb', 'zero', 1, 'a1'),
        ('jr', 'ra'),
        ('sb', 'zero', 2, 'a1'),
    ] if small else [
        ('addiu', 't3', 'zero', 16),
        'copy:',
        ('lbu', 't1', 0, 't0'),
        ('addiu', 't0', 't0', 1),
        ('addiu', 't3', 't3', -1),
        ('sb', 't1', 0, 'a1'),
        ('bnez', 't3', 'copy'),
        ('addiu', 'a1', 'a1', 1),
        ('jr', 'ra'),
        ('nop',),
    ]
    return asm.assemble(at, [
        ('sltiu', 'at', 'a0', 256),
        ('beqz', 'at', 'orig'),
        ('lui', 'at', hi(index)),
        ('addu', 'at', 'at', 'a0'),
        ('lbu', 't0', lo(index), 'at'),
        ('nop',),
        ('beqz', 't0', 'orig'),
        ('sll', 't0', 't0', 4),
        ('lui', 'at', hi(art)),
        ('addiu', 'at', 'at', lo(art)),
        ('addu', 't0', 't0', 'at'),
    ] + copy + [
        'orig:',
        ('addiu', 'sp', 'sp', -0x18),
        ('j', back),
        ('sw', 'ra', 0x14, 'sp'),
    ])


def small_kanji(at, rows, squeeze, back):
    """12x11 glyph (a0 code, a1 32-byte buffer): level-1 kanji = the BIOS 16x15 glyph with 11 rows (pairs
    ORed, `rows` = 11 x 2 byte offsets) and each 4 columns made 3 (`squeeze`[16])."""
    hi, lo = asm.hi, asm.lo
    nib = lambda src, shift, up: [                 # t7 = t7 << 3 | squeeze[src >> shift & 15]
        ('srl', 't9', src, shift),
        ('andi', 't9', 't9', 15),
        ('addu', 't9', 't9', 't6'),
        ('lbu', 't9', 0, 't9'),
        ('sll', 't7', 't7', 3),
        ('or', 't7', 't7', 't9'),
    ]
    return asm.assemble(at, [
        ('ori', 'at', 'zero', 0x889f),
        ('sltu', 'at', 'a0', 'at'),
        ('bnez', 'at', 'orig'),
        ('ori', 'at', 'zero', 0x9873),
        ('sltu', 'at', 'a0', 'at'),
        ('beqz', 'at', 'orig'),
        ('nop',),
        ('addiu', 'sp', 'sp', -0x18),
        ('sw', 'ra', 0x14, 'sp'),
        ('jal', BIOS_KANJI),
        ('sw', 'a1', 0x10, 'sp'),
        ('lw', 'a1', 0x10, 'sp'),
        ('addiu', 't0', 'zero', 8),
        ('addu', 't1', 'a1', 'zero'),
        'clear:',
        ('sw', 'zero', 0, 't1'),
        ('addiu', 't0', 't0', -1),
        ('bnez', 't0', 'clear'),
        ('addiu', 't1', 't1', 4),
        ('addiu', 'at', 'zero', -1),
        ('beq', 'v0', 'at', 'out'),
        ('lui', 't0', hi(rows)),
        ('addiu', 't0', 't0', lo(rows)),
        ('lui', 't6', hi(squeeze)),
        ('addiu', 't6', 't6', lo(squeeze)),
        ('addiu', 't1', 'zero', 11),
        'row:',
        ('lbu', 't2', 0, 't0'),
        ('lbu', 't3', 1, 't0'),
        ('addu', 't2', 't2', 'v0'),
        ('addu', 't3', 't3', 'v0'),
        ('lbu', 't4', 0, 't2'),
        ('lbu', 't5', 0, 't3'),
        ('lbu', 't2', 1, 't2'),
        ('lbu', 't3', 1, 't3'),
        ('or', 't4', 't4', 't5'),
        ('or', 't2', 't2', 't3'),
        ('sll', 't4', 't4', 8),
        ('or', 't4', 't4', 't2'),
        ('addu', 't7', 'zero', 'zero'),
    ] + nib('t4', 12, 0) + nib('t4', 8, 0) + nib('t4', 4, 0) + nib('t4', 0, 0) + [
        ('sll', 't7', 't7', 4),
        ('srl', 't9', 't7', 8),
        ('sb', 't9', 0, 'a1'),
        ('sb', 't7', 1, 'a1'),
        ('addiu', 't0', 't0', 2),
        ('addiu', 't1', 't1', -1),
        ('bnez', 't1', 'row'),
        ('addiu', 'a1', 'a1', 2),
        'out:',
        ('lw', 'ra', 0x14, 'sp'),
        ('addiu', 'sp', 'sp', 0x18),
        ('jr', 'ra'),
        ('nop',),
        'orig:',
        ('addiu', 'sp', 'sp', -0x18),
        ('j', back),
        ('sw', 'ra', 0x14, 'sp'),
    ])


LAST_BUF = 176                                     # 16 rows x 5 halfwords + the last row's overrun


def vblit(at, index, width, last):
    """Glyph upload in place of 0x800142e8: a0 x, a1 y, a2 width 8 / 16, a3 height (16), 0x10(sp) 4bpp
    data (4 or 8 bytes a row); s3 = character code (glyph draw 0x80032080 keeps it there).
    last = u32 x cell, y, cells per row, buffer in use (0/1), then two pixel buffers."""
    hi, lo = asm.hi, asm.lo
    return asm.assemble(at, [
        ('lw', 't0', 0x10, 'sp'),                  # source
        ('addiu', 'sp', 'sp', -0x28),
        ('sw', 'ra', 0x20, 'sp'),
        ('lw', 't1', GP_OFFX, 'gp'),
        ('lw', 't2', GP_OFFY, 'gp'),
        ('addu', 'a0', 'a0', 't1'),
        ('addu', 'a1', 'a1', 't2'),
        ('andi', 't1', 'a0', 3),                   # t1 pixels into the cell
        ('sra', 'a0', 'a0', 2),                    # a0 cell
        ('addiu', 'at', 'zero', 16),
        ('beq', 'a2', 'at', 'wide'),
        ('addiu', 'v1', 'zero', 16),
    ] + _width('s3', index, width) + [
        'wide:',
        ('addu', 'v1', 'v1', 't1'),
        ('addiu', 'v1', 'v1', 3),
        ('srl', 'v1', 'v1', 2),                    # v1 cells to upload (1-5)
        ('lui', 't2', hi(last)),
        ('addiu', 't2', 't2', lo(last)),
        ('lw', 't3', 0, 't2'),
        ('lw', 't4', 4, 't2'),
        ('lw', 't5', 8, 't2'),
        ('lw', 't6', 12, 't2'),
        ('addiu', 't8', 't2', 16),                 # t8 = last glyph's pixels, t7 = new ones
        ('beqz', 't6', 'first'),
        ('addiu', 't7', 't2', 16 + LAST_BUF),
        ('addu', 't9', 't7', 'zero'),
        ('addu', 't7', 't8', 'zero'),
        ('addu', 't8', 't9', 'zero'),
        'first:',
        ('xori', 't6', 't6', 1),
        ('sw', 't6', 12, 't2'),
        ('sw', 'a0', 0, 't2'),
        ('sw', 'a1', 4, 't2'),
        ('sw', 'v1', 8, 't2'),
        ('sw', 't7', 0x10, 'sp'),
        ('subu', 't3', 'a0', 't3'),                # this cell in the last glyph's rows
        ('sll', 't1', 't1', 2),                    # shift in bits
        ('addiu', 't6', 'zero', 1),
        ('sllv', 't6', 't6', 't1'),
        ('addiu', 't6', 't6', -1),                 # mask of the pixels to keep
        ('bne', 't4', 'a1', 'fresh'),
        ('sltu', 'at', 't3', 't5'),
        ('bnez', 'at', 'cont'),
        ('sll', 't3', 't3', 1),
        'fresh:',
        ('addu', 't6', 'zero', 'zero'),
        ('addu', 't3', 'zero', 'zero'),
        'cont:',
        ('addu', 't8', 't8', 't3'),
        ('sll', 't5', 't5', 1),                    # bytes per row of the last glyph
        ('addiu', 't4', 'zero', 31),
        ('subu', 't4', 't4', 't1'),
        ('addiu', 't9', 'zero', 16),               # rows
        'row:',
        ('lw', 't2', 0, 't0'),
        ('addiu', 'at', 'zero', 8),
        ('beq', 'a2', 'at', 'half'),
        ('addu', 't3', 'zero', 'zero'),
        ('lw', 't3', 4, 't0'),
        ('addiu', 't0', 't0', 4),
        'half:',
        ('addiu', 't0', 't0', 4),
        ('lhu', 'v0', 0, 't8'),
        ('addu', 't8', 't8', 't5'),
        ('and', 'v0', 'v0', 't6'),
        ('sllv', 'at', 't2', 't1'),
        ('or', 'v0', 'v0', 'at'),
        ('sh', 'v0', 0, 't7'),
        ('srl', 'v0', 'v0', 16),
        ('sh', 'v0', 2, 't7'),
        ('srl', 't2', 't2', 1),
        ('srlv', 't2', 't2', 't4'),
        ('sllv', 'at', 't3', 't1'),
        ('or', 't2', 't2', 'at'),
        ('sh', 't2', 4, 't7'),
        ('srl', 't2', 't2', 16),
        ('sh', 't2', 6, 't7'),
        ('srl', 't3', 't3', 1),
        ('srlv', 't3', 't3', 't4'),
        ('sh', 't3', 8, 't7'),
        ('addiu', 't9', 't9', -1),
        ('sll', 'at', 'v1', 1),
        ('bnez', 't9', 'row'),
        ('addu', 't7', 't7', 'at'),
        ('addiu', 'a0', 'a0', LAYER_X),
        ('jal', LOAD_RECT),
        ('addu', 'a2', 'v1', 'zero'),
        ('lw', 'ra', 0x20, 'sp'),
        ('addiu', 'sp', 'sp', 0x28),
        ('jr', 'ra'),
        ('nop',),
    ])


def space(at, count):
    """print_string's draw call for a plain byte (a1; s0 -> it, s1 = 0 at the start of the string).
    count = u32 icons met in this window text."""
    hi, lo = asm.hi, asm.lo
    return asm.assemble(at, [
        ('addiu', 'at', 'zero', ICON_CODE),
        ('bne', 'a1', 'at', 'plain'),
        ('lw', 't0', GP_X, 'gp'),
        ('lw', 't1', GP_Y, 'gp'),
        ('addiu', 't2', 't0', 16),
        ('sw', 't2', GP_X, 'gp'),
        ('addiu', 't0', 't0', -8),                 # the text starts at 8, 8
        ('addiu', 't1', 't1', -8),
        ('lui', 't4', hi(count)),
        ('lw', 't3', lo(count), 't4'),
        ('nop',),
        ('addiu', 't2', 't3', 1),
        ('sw', 't2', lo(count), 't4'),
        ('beqz', 't3', 'first'),
        ('addiu', 'at', 'zero', 1),
        ('beq', 't3', 'at', 'second'),
        ('nop',),
        ('jr', 'ra'),                              # only room (text.py tail)
        ('nop',),
        'first:',
        ('sw', 't0', ICON_X[0], 'gp'),
        ('jr', 'ra'),
        ('sw', 't1', ICON_Y[0], 'gp'),
        'second:',
        ('sw', 't0', ICON_X[1], 'gp'),
        ('jr', 'ra'),
        ('sw', 't1', ICON_Y[1], 'gp'),
        'plain:',
        ('addiu', 'at', 'zero', CELL_CODE),
        ('bne', 'a1', 'at', 'text'),
        ('lw', 't2', GP_X0, 'gp'),
        ('lbu', 't0', 1, 's0'),
        ('lbu', 't1', 2, 's0'),
        ('addiu', 's0', 's0', 2),
        ('andi', 't0', 't0', 63),
        ('sll', 't0', 't0', 6),
        ('andi', 't1', 't1', 63),
        ('addu', 't0', 't0', 't1'),
        ('addu', 't0', 't0', 't2'),
        ('jr', 'ra'),
        ('sw', 't0', GP_X, 'gp'),
        'text:',
        ('addiu', 'at', 'zero', 0x20),
        ('bne', 'a1', 'at', 'draw'),
        ('addu', 't0', 's0', 'zero'),
        ('beqz', 's1', 'scan'),
        ('lbu', 't1', -1, 't0'),
        ('nop',),
        ('beq', 't1', 'at', 'scan'),
        ('lbu', 't1', -3, 't0'),
        ('addiu', 't2', 'zero', 0x1b),
        ('bne', 't1', 't2', 'draw'),
        ('nop',),
        'scan:',
        ('lbu', 't1', 1, 't0'),
        ('addiu', 't0', 't0', 1),
        ('beq', 't1', 'at', 'scan'),
        ('nop',),
        ('beqz', 't1', 'draw'),
        ('addiu', 'a1', 'zero', WIDE_SPACE),
        ('addiu', 'a1', 'zero', 0x20),
        ('addiu', 't1', 't1', -0x30),
        ('sltiu', 't1', 't1', 10),
        ('beqz', 't1', 'draw'),
        ('nop',),
        ('addiu', 'a1', 'zero', DIGIT_SPACE),
        'draw:',
        ('j', DRAW_CHAR),
        ('nop',),
    ])


def icon_set(at, n):
    """The game's icon setter n (a0 icon, a1 column, a2 line), position kept in pixels."""
    return asm.assemble(at, [
        ('sw', 'a0', ICON_ID[n], 'gp'),
        ('sll', 'a1', 'a1', 3),
        ('sw', 'a1', ICON_X[n], 'gp'),
        ('sll', 'v0', 'a2', 2),
        ('addu', 'v0', 'v0', 'a2'),
        ('sll', 'v0', 'v0', 2),
        ('jr', 'ra'),
        ('sw', 'v0', ICON_Y[n], 'gp'),
    ])


def window_print(at, count):
    """The message window's print_string call: no icon met yet."""
    return asm.assemble(at, [
        ('lui', 'at', asm.hi(count)),
        ('j', PRINT_STRING),
        ('sw', 'zero', asm.lo(count), 'at'),
    ])


def mark(at, n):
    """Map mark n (a1 x, a2 y at the Japanese place) moved to the text's icon n."""
    return asm.assemble(at, [
        ('lw', 't0', ICON_X[n], 'gp'),
        ('lw', 't1', ICON_Y[n], 'gp'),
        ('addu', 'a1', 'a1', 't0'),
        ('addu', 'a2', 'a2', 't1'),
        ('addiu', 'a1', 'a1', -0x80 * n),
        ('j', DRAW_MARK),
        ('addiu', 'a2', 'a2', -20),
    ])


def wrap_copy(at, width):
    """The game's 0x8005705c: (a0 text, a1 buffer, a2 columns of 8 px) -> v0 = lines. It broke lines after a number of
    bytes; this one breaks at the last space when a line gets wider than the columns (+ 8 px, for our own wrapping).
    Like the original it drops ESC (1a / 1b), its next byte and one hex digit after that."""
    hi, lo = asm.hi, asm.lo
    return asm.assemble(at, [
        ('sll', 'a2', 'a2', 3),
        ('addiu', 'a2', 'a2', 8),                  # limit
        ('addiu', 'v0', 'zero', 1),                # lines
        'line:',
        ('addu', 'a3', 'zero', 'zero'),            # x
        ('addu', 't1', 'zero', 'zero'),            # last space of the line (buffer), x after it in t2
        'next:',
        ('lbu', 'v1', 0, 'a0'),
        ('addiu', 'a0', 'a0', 1),
        ('beqz', 'v1', 'end'),
        ('addiu', 't0', 'v1', -0x1a),
        ('sltiu', 'at', 't0', 2),
        ('bnez', 'at', 'esc'),
        ('addiu', 'at', 'zero', 0x0a),
        ('sb', 'v1', 0, 'a1'),
        ('addiu', 'a1', 'a1', 1),
        ('bne', 'v1', 'at', 'char'),
        ('addiu', 't0', 'v1', -0x81),
        ('b', 'line'),
        ('addiu', 'v0', 'v0', 1),
        'char:',
        ('sltiu', 'at', 't0', 0x1f),
        ('bnez', 'at', 'full'),
        ('addiu', 't0', 'v1', -0xe0),
        ('sltiu', 'at', 't0', 0x1d),
        ('bnez', 'at', 'full'),
        ('lui', 'at', hi(width)),
        ('addu', 'at', 'at', 'v1'),
        ('lbu', 't0', lo(width), 'at'),
        ('addiu', 'at', 'zero', 0x20),
        ('bne', 'v1', 'at', 'wide'),
        ('addu', 'a3', 'a3', 't0'),
        ('addiu', 't1', 'a1', -1),
        ('b', 'next'),
        ('addu', 't2', 'a3', 'zero'),
        'full:',
        ('lbu', 'v1', 0, 'a0'),
        ('addiu', 'a3', 'a3', 16),
        ('beqz', 'v1', 'end'),
        ('nop',),
        ('sb', 'v1', 0, 'a1'),
        ('addiu', 'a1', 'a1', 1),
        ('addiu', 'a0', 'a0', 1),
        'wide:',
        ('sltu', 'at', 'a2', 'a3'),
        ('beqz', 'at', 'next'),
        ('nop',),
        ('beqz', 't1', 'next'),
        ('addiu', 'at', 'zero', 0x0a),
        ('sb', 'at', 0, 't1'),
        ('subu', 'a3', 'a3', 't2'),
        ('addu', 't1', 'zero', 'zero'),
        ('b', 'next'),
        ('addiu', 'v0', 'v0', 1),
        'esc:',
        ('lbu', 't0', 0, 'a0'),
        ('nop',),
        ('beqz', 't0', 'next'),
        ('nop',),
        ('lbu', 't0', 1, 'a0'),
        ('addiu', 'a0', 'a0', 1),
        ('addiu', 't3', 't0', -0x30),
        ('sltiu', 'at', 't3', 10),
        ('bnez', 'at', 'hex'),
        ('addiu', 't3', 't0', -0x41),
        ('sltiu', 'at', 't3', 6),
        ('beqz', 'at', 'next'),
        ('nop',),
        'hex:',
        ('b', 'next'),
        ('addiu', 'a0', 'a0', 1),
        'end:',
        ('jr', 'ra'),
        ('sb', 'zero', 0, 'a1'),
    ])


def measure(at, width):
    """The game's 0x8008d690: (a0 -> u32 line count, a1 text) -> v0 = widest line in 8-px units, here
    from pixels, rounded up. Full-width characters 16 px; ESC + 2 bytes and voicing marks print nothing."""
    hi, lo = asm.hi, asm.lo
    return asm.assemble(at, [
        ('addiu', 't1', 'zero', 7),                # rounding (strlen_px enters after this)
        ('addu', 'v0', 'zero', 'zero'),            # widest
        ('addu', 'a3', 'zero', 'zero'),            # this line
        ('addu', 'a2', 'zero', 'zero'),            # lines
        'next:',
        ('lbu', 'v1', 0, 'a1'),
        ('addiu', 'a1', 'a1', 1),
        ('beqz', 'v1', 'end'),
        ('addiu', 'at', 'zero', 0x0a),
        ('beq', 'v1', 'at', 'line'),
        ('addiu', 'at', 'zero', 0x0d),
        ('beq', 'v1', 'at', 'cr'),
        ('addiu', 'at', 'zero', 0x1b),
        ('beq', 'v1', 'at', 'esc'),
        ('addiu', 'at', 'zero', CELL_CODE),
        ('beq', 'v1', 'at', 'cell'),
        ('addiu', 't0', 'v1', -0x81),
        ('sltiu', 'at', 't0', 0x1f),
        ('bnez', 'at', 'full'),
        ('addiu', 't0', 'v1', -0xe0),
        ('sltiu', 'at', 't0', 0x1d),
        ('bnez', 'at', 'full'),
        ('addiu', 't0', 'v1', -0xde),
        ('sltiu', 'at', 't0', 2),
        ('bnez', 'at', 'next'),
        ('lui', 'at', hi(width)),
        ('addu', 'at', 'at', 'v1'),
        ('lbu', 't0', lo(width), 'at'),
        ('b', 'next'),
        ('addu', 'a3', 'a3', 't0'),
        'esc:',
        ('b', 'next'),
        ('addiu', 'a1', 'a1', 2),
        'cell:',
        ('lbu', 'a3', 0, 'a1'),
        ('lbu', 't0', 1, 'a1'),
        ('addiu', 'a1', 'a1', 2),
        ('andi', 'a3', 'a3', 63),
        ('sll', 'a3', 'a3', 6),
        ('andi', 't0', 't0', 63),
        ('b', 'next'),
        ('addu', 'a3', 'a3', 't0'),
        'full:',
        ('lbu', 'v1', 0, 'a1'),
        ('addiu', 'a3', 'a3', 16),
        ('beqz', 'v1', 'end'),
        ('nop',),
        ('b', 'next'),
        ('addiu', 'a1', 'a1', 1),
        'cr:',
        ('lbu', 'v1', 0, 'a1'),
        ('addiu', 'at', 'zero', 0x0a),
        ('bne', 'v1', 'at', 'line'),
        ('nop',),
        ('addiu', 'a1', 'a1', 1),
        'line:',
        ('sltu', 'at', 'v0', 'a3'),
        ('beqz', 'at', 'keep'),
        ('addiu', 'a2', 'a2', 1),
        ('addu', 'v0', 'a3', 'zero'),
        'keep:',
        ('b', 'next'),
        ('addu', 'a3', 'zero', 'zero'),
        'end:',
        ('beqz', 'a3', 'done'),
        ('sltu', 'at', 'v0', 'a3'),
        ('beqz', 'at', 'done'),
        ('addiu', 'a2', 'a2', 1),
        ('addu', 'v0', 'a3', 'zero'),
        'done:',
        ('sw', 'a2', 0, 'a0'),
        ('addu', 'v0', 'v0', 't1'),
        ('addu', 't2', 'v0', 'zero'),              # pixels + rounding (strlen_exact)
        ('jr', 'ra'),
        ('srl', 'v0', 'v0', 3),
    ])


def strlen_px(at, fn, nearest):
    """strlen's interface on measure() (entered after its default rounding), to the nearest 8 px for
    centred text, else rounded up."""
    return asm.assemble(at, [
        ('addiu', 'sp', 'sp', -0x20),
        ('sw', 'ra', 0x18, 'sp'),
        ('addu', 'a1', 'a0', 'zero'),
        ('addiu', 't1', 'zero', 3 if nearest else 7),
        ('jal', fn + 4),
        ('addiu', 'a0', 'sp', 0x10),
        ('lw', 'ra', 0x18, 'sp'),
        ('addiu', 'sp', 'sp', 0x20),
        ('jr', 'ra'),
        ('nop',),
    ])


def strlen_exact(at, fn):
    """strlen's interface on measure(): pixels."""
    return asm.assemble(at, [
        ('addiu', 'sp', 'sp', -0x20),
        ('sw', 'ra', 0x18, 'sp'),
        ('addu', 'a1', 'a0', 'zero'),
        ('addu', 't1', 'zero', 'zero'),
        ('jal', fn + 4),
        ('addiu', 'a0', 'sp', 0x10),
        ('lw', 'ra', 0x18, 'sp'),
        ('addu', 'v0', 't2', 'zero'),
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x20),
    ])


def exact_xy(at, point):
    """set_xy (a1 x, a2 y; point: a1 -> x, y) without its rounding of x down to 4 px."""
    return asm.assemble(at, ([('lw', 'a2', 4, 'a1'), ('lw', 'a1', 0, 'a1'), ('nop',)] if point else []) + [
        ('sw', 'a1', GP_X + 8, 'gp'),
        ('sw', 'a1', GP_X, 'gp'),
        ('jr', 'ra'),
        ('sw', 'a2', GP_X + 4, 'gp'),
    ])


def bare_clan(at):
    """CLAN without its last word (narrow column)."""
    return asm.assemble(at, [
        ('addiu', 'sp', 'sp', -0x18),
        ('sw', 'ra', 0x14, 'sp'),
        ('jal', CLAN),
        ('nop',),
        ('addu', 't0', 'v0', 'zero'),
        ('addu', 't2', 'zero', 'zero'),            # last space
        ('addiu', 'at', 'zero', 0x20),
        'next:',
        ('lbu', 't1', 0, 't0'),
        ('nop',),
        ('beqz', 't1', 'end'),
        ('nop',),
        ('bne', 't1', 'at', 'next'),
        ('addiu', 't0', 't0', 1),
        ('b', 'next'),
        ('addiu', 't2', 't0', -1),
        'end:',
        ('beqz', 't2', 'out'),
        ('lw', 'ra', 0x14, 'sp'),
        ('sb', 'zero', 0, 't2'),
        'out:',
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x18),
    ])


def fit(at, width):
    """List cell: s2 + 0x286 = text (58 bytes), s0 = column width in 8-px characters. The game ends the text after s0
    bytes; this ends it before the first character that passes s0 * 8 pixels, then fills the column with spaces (8 px each at
    the end of a string): a shorter name must wipe the longer one of the page before. Keeps a0 (set in the delay slot)."""
    hi, lo = asm.hi, asm.lo
    return asm.assemble(at, [
        ('addiu', 't0', 's2', CELL_TEXT),
        ('sll', 't1', 's0', 3),
        'next:',
        ('lbu', 'v1', 0, 't0'),
        ('addiu', 't3', 'zero', 1),                # bytes
        ('beqz', 'v1', 'done'),
        ('addiu', 't2', 'v1', -0x81),
        ('sltiu', 'at', 't2', 0x1f),
        ('bnez', 'at', 'full'),
        ('addiu', 't2', 'v1', -0xe0),
        ('sltiu', 'at', 't2', 0x1d),
        ('bnez', 'at', 'full'),
        ('lui', 'at', hi(width)),
        ('addu', 'at', 'at', 'v1'),
        ('lbu', 't2', lo(width), 'at'),
        ('b', 'sub'),
        ('nop',),
        'full:',
        ('addiu', 't3', 'zero', 2),
        ('addiu', 't2', 'zero', 16),
        'sub:',
        ('subu', 't1', 't1', 't2'),
        ('bgez', 't1', 'next'),
        ('addu', 't0', 't0', 't3'),
        ('subu', 't0', 't0', 't3'),
        ('addu', 't1', 't1', 't2'),
        ('addiu', 'at', 'zero', 0x20),             # cut inside a word: end it with "."
        ('beq', 'v1', 'at', 'done'),
        ('addiu', 'at', 'zero', 1),
        ('bne', 't3', 'at', 'done'),
        ('addiu', 'v1', 'zero', 0x2e),
        ('sltiu', 'at', 't1', DOT),
        ('bnez', 'at', 'dot'),                     # no room: in place of the last letter
        ('nop',),
        ('addiu', 't0', 't0', 1),
        ('addiu', 't1', 't1', -DOT),
        'dot:',
        ('sb', 'v1', -1, 't0'),
        'done:',                                   # t0 = end of the text, t1 = pixels left in the column
        ('ori', 'at', 'zero', 0xffff),
        ('beq', 's3', 'at', 'end'),                # header row: centred by its width
        ('addiu', 'v1', 'zero', 0x20),
        ('addiu', 't1', 't1', 11),                 # the first space after a word is narrow (4 px); round up
        'pad:',
        ('addiu', 't1', 't1', -8),
        ('bltz', 't1', 'end'),
        ('nop',),
        ('sb', 'v1', 0, 't0'),
        ('b', 'pad'),
        ('addiu', 't0', 't0', 1),
        'end:',
        ('jr', 'ra'),
        ('sb', 'zero', 0, 't0'),
    ])


def pad(at, width):
    """sprintf(a0, "%-Ns", a2) in pixels: a2, blanks up to a1 pixels (rounded up to 8), then x = start + a1."""
    hi, lo = asm.hi, asm.lo
    return asm.assemble(at, [
        ('addu', 't1', 'a1', 'zero'),              # pixels left
        'next:',
        ('lbu', 'v1', 0, 'a2'),
        ('addiu', 'a2', 'a2', 1),
        ('beqz', 'v1', 'blank'),
        ('addiu', 't2', 'v1', -0x81),
        ('sltiu', 'at', 't2', 0x1f),
        ('bnez', 'at', 'full'),
        ('addiu', 't2', 'v1', -0xe0),
        ('sltiu', 'at', 't2', 0x1d),
        ('bnez', 'at', 'full'),
        ('lui', 'at', hi(width)),
        ('addu', 'at', 'at', 'v1'),
        ('lbu', 't2', lo(width), 'at'),
        ('b', 'sub'),
        ('nop',),
        'full:',
        ('sb', 'v1', 0, 'a0'),
        ('lbu', 'v1', 0, 'a2'),
        ('addiu', 'a0', 'a0', 1),
        ('addiu', 'a2', 'a2', 1),
        ('addiu', 't2', 'zero', 16),
        'sub:',
        ('sb', 'v1', 0, 'a0'),
        ('addiu', 'a0', 'a0', 1),
        ('b', 'next'),
        ('subu', 't1', 't1', 't2'),
        'blank:',
        ('addiu', 'v1', 'zero', WIDE_SPACE),
        'more:',
        ('blez', 't1', 'end'),
        ('addiu', 't1', 't1', -8),
        ('sb', 'v1', 0, 'a0'),
        ('b', 'more'),
        ('addiu', 'a0', 'a0', 1),
        'end:',
        ('addiu', 'v1', 'zero', CELL_CODE),
        ('sb', 'v1', 0, 'a0'),
        ('srl', 'v1', 'a1', 6),
        ('ori', 'v1', 'v1', 0x40),
        ('sb', 'v1', 1, 'a0'),
        ('andi', 'v1', 'a1', 63),
        ('ori', 'v1', 'v1', 0x40),
        ('sb', 'v1', 2, 'a0'),
        ('jr', 'ra'),
        ('sb', 'zero', 3, 'a0'),
    ])


def digits(at):
    """print_string (a0, a1) with 8 px for each character, 1 px to the right (middle of the number box's cursor)."""
    return asm.assemble(at, [
        ('addiu', 'sp', 'sp', -0x28),
        ('sw', 'ra', 0x24, 'sp'),
        ('sw', 's0', 0x20, 'sp'),
        ('sw', 's1', 0x1c, 'sp'),
        ('sw', 'a0', 0x18, 'sp'),
        ('lw', 's1', GP_X, 'gp'),
        ('addu', 's0', 'a1', 'zero'),
        ('addiu', 's1', 's1', 1),
        'next:',
        ('lbu', 'v1', 0, 's0'),
        ('addiu', 's0', 's0', 1),
        ('beqz', 'v1', 'end'),
        ('sb', 'zero', 0x11, 'sp'),
        ('sb', 'v1', 0x10, 'sp'),
        ('sw', 's1', GP_X, 'gp'),
        ('lw', 'a0', 0x18, 'sp'),
        ('jal', PRINT_STRING),
        ('addiu', 'a1', 'sp', 0x10),
        ('b', 'next'),
        ('addiu', 's1', 's1', 8),
        'end:',
        ('lw', 'ra', 0x24, 'sp'),
        ('lw', 's0', 0x20, 'sp'),
        ('lw', 's1', 0x1c, 'sp'),
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x28),
    ])


def full_stops(at):
    """End of an expanded message: "raise you to Cmdr.." -> one dot (a run of 2 dots loses one, 4 -> 3; "..." stays)."""
    return asm.assemble(at, [
        ('addiu', 'sp', 'sp', -0x18),
        ('sw', 'ra', 0x14, 'sp'),
        ('jal', PUT_BYTE),
        ('nop',),
        ('lui', 't0', asm.hi(MESSAGE)),
        ('addiu', 't0', 't0', asm.lo(MESSAGE)),    # from
        ('addu', 't1', 't0', 'zero'),              # to
        ('addu', 't2', 'zero', 'zero'),            # dots so far
        ('addiu', 't4', 'zero', 0x2e),
        'next:',
        ('lbu', 't3', 0, 't0'),
        ('addiu', 't0', 't0', 1),
        ('beq', 't3', 't4', 'copy'),
        ('addiu', 't2', 't2', 1),
        ('addiu', 't2', 't2', -1),
        ('addiu', 'at', 'zero', 2),
        ('beq', 't2', 'at', 'drop'),
        ('addiu', 'at', 'zero', 4),
        ('bne', 't2', 'at', 'keep'),
        ('nop',),
        'drop:',
        ('addiu', 't1', 't1', -1),
        'keep:',
        ('addu', 't2', 'zero', 'zero'),
        'copy:',
        ('sb', 't3', 0, 't1'),
        ('bnez', 't3', 'next'),
        ('addiu', 't1', 't1', 1),
        ('lw', 'ra', 0x14, 'sp'),
        ('nop',),
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x18),
    ])


def apply(exe, overlays):
    """Patch the program and the overlays ({name: bytearray}); returns the Heap of the freed font."""
    def want(img, va, *words, base=EXE_BASE):
        have = tuple(word(img, va + 4 * i, base) for i in range(len(words)))
        if have != words:
            raise ValueError('unexpected code at %x: %s' % (va, ' '.join('%08x' % w for w in have)))

    def hook(va, fn, *first):                      # function entry -> j fn
        want(exe, va, *first)
        put(exe, va, asm.assemble(va, [('j', fn), ('nop',)]))

    entry = (0x27bdffe8, 0xafbf0014)               # addiu sp, -0x18; sw ra, 0x14(sp)
    heap = Heap(exe, SMALL_L1, SMALL_L1_END)
    ix, wd, art = tables()
    index, width, art = heap.put(ix), heap.put(wd), heap.put(art)
    hook(HALF16, heap.code(half_glyph, index, art, False, HALF16 + 8), *entry)
    hook(HALF11, heap.code(half_glyph, index, art, True, HALF11 + 8), *entry)
    pairs = [(r * 15 // 11, max(r * 15 // 11, (r + 1) * 15 // 11 - 1)) for r in range(11)]
    rows = heap.put(bytes(2 * r for p in pairs for r in p))
    squeeze = heap.put(bytes((n >> 1 & 4) | (2 if n & 6 else 0) | n & 1 for n in range(16)))
    hook(SMALL_KANJI, heap.code(small_kanji, rows, squeeze, SMALL_KANJI + 8), *entry)

    last = heap.alloc(16 + 2 * LAST_BUF)
    want(exe, UPLOAD_CALL, jal(UPLOAD))
    put(exe, UPLOAD_CALL, struct.pack('<I', jal(heap.code(vblit, index, width, last))))
    want(exe, HALF_ADV_AT, 0x8f820000 | GP_X & 0xFFFF, 0, 0x20420008, 0xaf820000 | GP_X & 0xFFFF)
    put(exe, HALF_ADV_AT, struct.pack('<3I', jal(heap.code(half_adv, index, width)), 0, 0))
    count = heap.alloc(4)
    want(exe, SPACE_CALL, jal(DRAW_CHAR))
    put(exe, SPACE_CALL, struct.pack('<I', jal(heap.code(space, count))))
    for n in 0, 1:
        want(exe, ICON_SET[n], 0xaf850000 | ICON_X[n] & 0xFFFF, 0xaf840000 | ICON_ID[n] & 0xFFFF)
        put(exe, ICON_SET[n], asm.assemble(ICON_SET[n], [('j', heap.code(icon_set, n)), ('nop',)]))
        column, line = ICON_MUL[n]
        want(exe, column, 0x000210c0)
        put(exe, column, bytes(4))
        want(exe, line, 0x00031080, 0x00431020, 0x00021080)
        put(exe, line, asm.assemble(line, [('addu', 'v0', 'v1', 'zero'), ('nop',), ('nop',)]))
        want(exe, MARKS[n], jal(DRAW_MARK))
        put(exe, MARKS[n], struct.pack('<I', jal(heap.code(mark, n))))
    want(exe, WINDOW_PRINT, jal(PRINT_STRING))
    put(exe, WINDOW_PRINT, struct.pack('<I', jal(heap.code(window_print, count))))

    fn = heap.code(measure, width)
    hook(MEASURE, fn, 0x00003821, 0x00001021)
    hook(WRAP_COPY, heap.code(wrap_copy, width), 0x27bdffd8, 0xafbf0024)
    want(exe, WINDOW_SIZE, 0x02402821, 0x00008021)
    put(exe, WINDOW_SIZE, asm.assemble(WINDOW_SIZE, [
        ('addiu', 'a0', 'sp', 0x38),
        ('jal', fn),
        ('addu', 'a1', 's2', 'zero'),
        ('addiu', 's0', 'v0', 1),
        ('lhu', 'v0', 0x214, 's1'),
        ('lw', 'v1', 0x38, 'sp'),                  # lines
        ('andi', 'v0', 'v0', 2),                   # buttons: placed at (width - 112) / 2, three at width / 2 - 84, unsigned
        ('beqz', 'v0', WINDOW_SIZE_END),
        ('lw', 'a0', 0x30, 'sp'),                  # the caller tells three buttons from two
        ('lui', 'a1', THREE_BUTTONS >> 16),
        ('ori', 'a1', 'a1', THREE_BUTTONS & 0xffff),
        ('bne', 'a0', 'a1', WINDOW_SIZE + 14 * 4),
        ('addiu', 'a2', 'zero', 14),               # = 120 px at least
        ('addiu', 'a2', 'zero', 21),               # = 176 px
        ('slt', 'v0', 's0', 'a2'),
        ('beqz', 'v0', WINDOW_SIZE_END),
        ('nop',),
        ('b', WINDOW_SIZE_END),
        ('addu', 's0', 'a2', 'zero'),
    ]))
    centre, flow = heap.code(strlen_px, fn, True), heap.code(strlen_px, fn, False)
    for name, sites in STRLEN_PX.items():
        img, base = (exe, EXE_BASE) if name == 'prog' else (overlays[name], OVL_BASE)
        for va in sites:
            want(img, va, jal(STRLEN), base=base)
            put(img, va, struct.pack('<I', jal(flow if va in FLOW else centre)), base)
    exact = struct.pack('<I', jal(heap.code(strlen_exact, fn)))
    for va in (BUTTON_CENTRE, HEADER_CENTRE, SMALL_CENTRE):
        want(exe, va, jal(STRLEN))
        put(exe, va, exact)
    for va, old, point in ((BUTTON_XY, 0x80031db0, True), (HEADER_XY, 0x80031d8c, False)):
        want(exe, va, jal(old))
        put(exe, va, struct.pack('<I', jal(heap.code(exact_xy, point))))
    want(exe, BUTTON_CENTRE + 12, 0x000210c0)
    put(exe, BUTTON_CENTRE + 12, bytes(4))
    want(exe, HEADER_CENTRE + 12, 0x000210c0)
    put(exe, HEADER_CENTRE + 12, bytes(4))
    # small: v0 * 3 / 2 * 4 (6 px a byte) -> t9 = pixels
    want(exe, SMALL_CENTRE + 8, 0x00021840, 0x00621020, 0x04410003, 0x0002c843)
    put(exe, SMALL_CENTRE + 8, asm.assemble(SMALL_CENTRE + 8, [('addu', 't9', 'v0', 'zero'), ('nop',)]))
    put(exe, SMALL_CENTRE + 20, bytes(4))
    want(exe, SMALL_CENTRE + 0x24, 0x00191880)
    put(exe, SMALL_CENTRE + 0x24, asm.assemble(SMALL_CENTRE + 0x24, [('addu', 'v1', 't9', 'zero')]))
    for name, va, old, imm in LAYOUT:
        img, base = (exe, EXE_BASE) if name == 'prog' else (overlays[name], OVL_BASE)
        want(img, va, old, base=base)
        put(img, va, struct.pack('<I', old & 0xFFFF0000 | imm & 0xFFFF), base)
    want(exe, CLAN_CELL, jal(CLAN))
    put(exe, CLAN_CELL, struct.pack('<I', jal(heap.code(bare_clan))))
    want(exe, CELL_CUT, 0xa0400000 | CELL_TEXT, 0x27a40050)
    put(exe, CELL_CUT, struct.pack('<I', jal(heap.code(fit, width))))
    fn = heap.code(pad, width)
    for load, old, call, px in PADDED:
        want(exe, load, old)
        put(exe, load, struct.pack('<I', 0x24050000 | px))      # li a1, px
        want(exe, call, jal(SPRINTF))
        put(exe, call, struct.pack('<I', jal(fn)))
    blank = heap.put(bytes([WIDE_SPACE]) * 15 + b'\0')
    want(exe, BLANK[0], BLANK[1])
    want(exe, BLANK[2], BLANK[3])
    put(exe, BLANK[0], struct.pack('<I', 0x3c050000 | asm.hi(blank)))
    put(exe, BLANK[2], struct.pack('<I', 0x24a50000 | asm.lo(blank) & 0xFFFF))
    want(exe, PANEL_CASTLE, jal(CASTLE_TYPE))
    put(exe, PANEL_CASTLE, struct.pack('<I', jal(CASTLE)))
    want(exe, NUMBER_PRINT, jal(PRINT_STRING))
    put(exe, NUMBER_PRINT, struct.pack('<I', jal(heap.code(digits))))
    want(exe, MESSAGE_END, jal(PUT_BYTE))
    put(exe, MESSAGE_END, struct.pack('<I', jal(heap.code(full_stops))))
    return heap
