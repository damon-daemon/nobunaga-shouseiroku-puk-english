"""Message entries <-> translation segments, English encoding and build-time word wrap.

An entry (msgfile.tokens) is a chain of structural codes (05 05 05 ends, 01 I/S/J) and segments:
maximal runs of text and inline codes (02 expressions = names/numbers, 01 C calls, ESC modes) that hold
at least one text token. The English replaces a whole segment; the structure is kept.

English syntax (tl/msg/*.txt, see tl.py):
  {C6}  {C16005}      call message 6 / 16005: must be in the Japanese segment
  {020101}            expression from the Japanese segment (hex as shown), e.g. a person's name
  %s %d               sprintf slots: exactly the Japanese segment's, in the same order (no other '%')
  \\n                  forced line break; \\p page break; \\s a space kept at a segment edge
  ~                   (whole segment) empty
  {B}                 button icon (blocks 51-53): the Japanese leaves blanks there and the program draws the icon over them
The game does not wrap: the Japanese carries its own newlines (0a). The English is wrapped here at the
box of its entry (BOX overrides, else a guess from the Japanese lines).
"""
import os, re, struct, sys, unicodedata

sys.path.insert(0, os.path.dirname(__file__))
import msgfile, pixfont

FULL, HALF = 16, 8                     # advance of full-width / half-width characters (font modes 3-5: 12 / 8)
# block -> (px, lines) of its text box; None = no wrap. Blocks not listed: guess_box. The sizes are the
# Japanese layout (18 full-width characters a line); to be measured in the emulator (G)
BOX = {**{b: (18 * FULL, 4) for b in (*range(2, 14), 30, 31, 32, 33, 34)}, 36: (18 * FULL, 7),
       0: None, 50: None}
TITLES = {*range(2, 14), 30, 31, 32, 33, 34}   # even entries = "name  reading  years" headers: no wrap
MIN_BOX = (13 * FULL, 4)               # smallest guessed box (the dialogue blocks 17, 22, 28: 10-13 chars x 4)
MAX_PX = 19 * FULL
TUTORIAL, TUT_PX = (51, 52, 53), 17 * FULL     # portrait box (208 x 4) or a window sized to its text, + the page cursor (tail)
# guessed English widths / printed bytes of the 02 expressions. 02 <object 1-9> <field>: field 01 full name,
# 04 family name, 07 given name / person as addressed, 0b + 0c + sub field = clan / castle (G)
NAME = {0x01: 16, 0x04: 8, 0x07: 10, 0x0b: 10, 0x0c: 12}
STR_C, NUM_C, CALL_C = 12, 4, 6
EXPAND_MAX = 253                       # expansion buffer 0x8014c118 (error flag once 0xfe bytes are written,
                                       # the final NUL included)
# px that 90 / 97 % of the names in tl/names need ("lord" = "Lord Yoshitatsu", calls that print it)
WIDE = {'full': (97, 104), 'family': (48, 54), 'given': (50, 52), 'lord': (75, 77), 'clan': (72, 78), 'castle': (96, 108)}
LORD_CALLS = {4, 5, 6, 7, 9, 13, 22000, 24008}                  # 24008 has no text of its own: it only branches to 4 and 7
ADV = {c: a for c, (_, a) in pixfont.glyphs().items()}
AVG = 6                                # px of a guessed name / number character
_TOK = re.compile(r'\{C(\d+)\}|\{(02[0-9a-f]+)\}')
_FMT = re.compile(r'%[sdu]')
# 2-3 blanks before kana = the place of a button icon (longer runs or before kanji: columns; after a "！": 18048)
_ICON = re.compile(r'(?<![！ ]) {2,3}(?=[ぁ-んァ-ヶ])|(?<=\\n)\u3000(?=ボタン)')
ICON = '{B}'
ICON_CODE = 0x7f                       # tools/vwf.py: takes 16 px and tells the program where to draw the icon
ICON_PX = 16


# ---------------------------------------------------------------- Japanese side
def kana(s, kata):
    """Half-width kana -> full-width hiragana (game default) or katakana (after ESC K/k)."""
    out = ''
    for ch in s:
        if 'ｦ' <= ch <= 'ﾟ':
            ch = unicodedata.normalize('NFKC', ch)
            if not kata and 'ァ' <= ch <= 'ヶ':
                ch = chr(ord(ch) - 0x60)
        out += ch
    # NFKC leaves the voicing marks separate: compose them
    return unicodedata.normalize('NFC', out.replace('゛', '\u3099').replace('゜', '\u309a'))


def items(ent):
    """Entry -> [('code', bytes) | ('seg', [tokens])]."""
    out, run = [], []

    def flush():
        if any(k == 'text' for k, _ in run):
            out.append(('seg', list(run)))
        else:
            out.extend(('code', v) for _, v in run)
        run.clear()
    for k, v in msgfile.tokens(ent):
        if k in ('struct', 'end'):
            flush()
            out.append(('code', v))
        else:
            run.append((k, v))
    flush()
    return out


def join(its):
    return b''.join(v if k == 'code' else b''.join(x for _, x in v) for k, v in its)


def segments(ent):
    return [v for k, v in items(ent) if k == 'seg']


def call_id(v):
    return struct.unpack_from('<H', v, 2)[0]


def inline(tokens):
    """The {C..}/{02..} tags a segment offers (list, with repeats)."""
    return ['{C%d}' % call_id(v) if k == 'call' else '{%s}' % v.hex() for k, v in tokens if k in ('call', 'print')]


def fmt_slots(tokens):
    return _FMT.findall(b''.join(v for k, v in tokens if k == 'text').decode('cp932', 'replace'))


def seg_str(tokens):
    """Readable Japanese of a segment (ESC K / k text as katakana, also the readings in name headers)."""
    s, kata = '', False
    for k, v in tokens:
        if k == 'text':
            s += kana(v.decode('cp932', 'replace'), kata).replace('\n', '\\n')
        elif k == 'mode':
            if v[1:2] in (b'K', b'k', b'H'):
                kata = v[1:2] != b'H'
            else:
                s += '{%s}' % v.hex()
        elif k == 'call':
            s += '{C%d}' % call_id(v)
        else:
            s += '{%s}' % v.hex()
    return _ICON.sub(ICON, s)


def jp_lines(tokens):
    """Widths (px) of the Japanese lines of a segment (names guessed: 4 kanji, family / given 2)."""
    out, x = [], 0
    for k, v in tokens:
        if k == 'text':
            for i, part in enumerate(v.decode('cp932', 'replace').split('\n')):
                if i:
                    out.append(x)
                    x = 0
                x += sum(0 if c in 'ﾞﾟ' else HALF if c < '\x80' else FULL for c in part)
        elif k in ('call', 'print'):
            x += FULL * (4 if v[2:3] == b'\1' and v[1] < 0x0b else 2)
    return out + [x]


def box_of(b, i, ents):
    """Box (px, lines) of entry i of block b; None = no wrap."""
    if b in TITLES and i % 2 == 0:
        return None
    if b in BOX:
        return BOX[b]
    w, n = 0, 0
    for seg in segments(ents[i]):
        ls = jp_lines(seg)
        if b in TUTORIAL and seg and seg[-1][0] == 'text':  # not the blanks under the page cursor (portrait box: 208 px)
            v = seg[-1][1]
            ls[-1] -= HALF * (len(v) - len(v.rstrip(b' ')))
        w, n = max(w, *ls), max(n, len(ls))
    return min(max(w, MIN_BOX[0]), TUT_PX if b in TUTORIAL else MAX_PX), max(n, MIN_BOX[1])


# ---------------------------------------------------------------- English side
def encode_text(s):
    """Plain English -> bytes (macron letters have single-byte codes in tools/pixfont.py)."""
    return bytes([ICON_CODE]).join(pixfont.encode(p) for p in s.split(ICON))


def tag_len(t):
    """Guessed printed characters of a tag."""
    if t.startswith('{C'):
        return CALL_C
    v = bytes.fromhex(t[1:-1])
    if v[1] < 0x0b:
        return NAME.get(v[2], NUM_C)
    return STR_C if v[1] in (0x0b, 0x0c, 0x15) else NUM_C


def printed(s):
    """Guessed printed characters of a string with tags and slots."""
    n = sum(tag_len(m.group()) for m in _TOK.finditer(s))
    s = _TOK.sub('', s)
    return n + sum(STR_C if f == '%s' else NUM_C for f in _FMT.findall(s)) + len(_FMT.sub('', s))


_PHRASES, _CALL_PX = {}, {}


def call_px(n, wide, depth=0):
    """Pixels of the widest English a call {Cn} can print (tl/msg; calls inside it included)."""
    if not _PHRASES:
        d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tl', 'msg')
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.endswith('.txt'):
                for m in re.finditer(r'(?m)^@(\d+)(?:\.\d+)?\n(?!@)(.+)$', open(os.path.join(d, f), encoding='utf-8').read()):
                    _PHRASES.setdefault(int(m[1]), []).append('' if m[2] == '~' else m[2])
        _PHRASES.setdefault(-1, [])
    if (n, wide) not in _CALL_PX:
        if depth > 5:                                                # a phrase that calls itself
            return 0
        _CALL_PX[n, wide] = max([sum(call_px(int(m[1]), wide, depth + 1) if m[1] else tag_px(m[0], wide) for m in _TOK.finditer(s)) +
                                 word_px(_TOK.sub('', s)) for s in _PHRASES.get(n, [])] or [0])
    return _CALL_PX[n, wide]


def tag_px(t, wide):
    """Pixels of a tag: guessed length; wide 1 / 2 = 90 / 97 % of the 600 officers and 40 castles are not wider."""
    kind = None
    if t.startswith('{C'):
        kind = 'lord' if int(t[2:-1]) in LORD_CALLS else None
        if wide and not kind:
            return max(CALL_C * AVG, call_px(int(t[2:-1]), wide))
    else:
        v = bytes.fromhex(t[1:-1])
        sub = v[3:] if v[1] < 0x0b else v[2:]
        f = v[2] if v[1] < 0x0b else v[1]
        kind = {0x01: 'full', 0x04: 'family', 0x07: 'given', 0x0c: 'castle', 0x10: 'clan'}.get(f)
        if v[1] >= 0x0b and f in (0x01, 0x04, 0x07):
            kind = None
        if f == 0x10 and v[1] < 0x0b:
            kind = None                                             # age
        if f == 0x0b:
            kind = ('castle' if sub[:1] == b'\1' else 'clan') if v[1] >= 0x0b else \
                {b'\1': 'clan', b'\3': 'full'}.get(sub[:1], 'family')
    return max(tag_len(t) * AVG, WIDE[kind][wide - 1] if wide and kind else 0)


def word_px(w, wide=0):
    """Pixels of a word: tools/pixfont.py's advances; tags and slots by their guessed length."""
    icons, w = w.count(ICON), w.replace(ICON, '')
    tags = sum(tag_px(m.group(), wide) for m in _TOK.finditer(w))
    w = _TOK.sub('', w)
    n = sum(STR_C if f == '%s' else NUM_C for f in _FMT.findall(w))
    return icons * ICON_PX + tags + n * AVG + sum(ADV[c] for c in _FMT.sub('', w) if c in ADV)


def wrap(en, px, wide=0):
    """English -> list of pages, each a list of lines (wide: tag_px)."""
    pages = []
    for p in en.split('\\p'):
        lines = []
        for para in p.strip(' ').split('\\n'):
            cur, x = [], 0
            for w in para.strip(' ').split(' '):
                add = word_px(w, wide) + (word_px(' ') if cur else 0)
                if cur and x + add > px:
                    lines.append(' '.join(cur))
                    cur, x = [w], word_px(w, wide)
                else:
                    cur.append(w)
                    x += add
            lines.append(' '.join(cur))
        pages.append(lines)
    return pages


def layout(en, box):
    """Wrapped English as the game string; \\p pads the page with empty lines."""
    if not box:
        return en.replace('\\p', '\n\n').replace('\\n', '\n')
    for wide in (2, 1, 0):                                          # room for long names, unless it takes too many lines
        pages = wrap(en, box[0], wide)
        if max(map(len, pages)) <= box[1]:
            break
    for p in pages[:-1]:
        p += [''] * (-len(p) % box[1])
    return '\n'.join(ln for p in pages for ln in p)


def tail(tokens, page=False):
    """Half-width spaces that end the Japanese (block 51-53 pages) = room for the page cursor: 16 px after the English.
    page: a tutorial page; where its Japanese has no blanks the last line was short, the English one may not be."""
    v = b''.join(v for k, v in tokens if k == 'text')
    if page and '\\n' in seg_str(tokens) and not seg_str(tokens).endswith('\\n\\n'):
        return bytes([ICON_CODE])
    return bytes([ICON_CODE]) if v.endswith(b'  ') else v[len(v.rstrip(b' ')):]


def guard(before, s):
    """ESC H (the default kana mode, prints nothing) between an expression that ends in a digit and text
    that starts with one: the game would read the text's digits as part of the number."""
    return b'\x1bH' + s if before[-1:].isdigit() and s[:1].isdigit() else s


def encode(tokens, en, box, page=False):
    """English segment -> segment bytes (after check)."""
    if en == '~':
        return b''
    s = layout(en.replace('\\s', '\x00'), box).replace('\x00', ' ')
    out, pos = bytearray(), 0
    for m in _TOK.finditer(s):
        out += guard(out if pos else b'', encode_text(s[pos:m.start()]))
        out += b'\x01C' + struct.pack('<H', int(m.group(1))) if m.group(1) else bytes.fromhex(m.group(2))
        pos = m.end()
    return bytes(out + guard(out if pos else b'', encode_text(s[pos:])) + tail(tokens, page))


def structure(ent):
    """The entry without its text, modes and inline codes: must not change in translation."""
    return [v for k, v in msgfile.tokens(ent) if k in ('struct', 'end')]


def check(tokens, en):
    """Errors of one English segment against its Japanese tokens."""
    want = fmt_slots(tokens)
    if en == '~':
        return ['empty, but the Japanese has %s slots' % ' '.join(want)] if want else []
    if not en:
        return ['no English (use ~ for an empty segment)']
    errs = []
    n = seg_str(tokens).count(ICON)
    if en.count(ICON) != n:
        errs.append('%d button icons {B}, Japanese has %d' % (en.count(ICON), n))
    en = en.replace(ICON, '')
    plain = re.sub(r'\\[nps]', '', _TOK.sub('', en))
    bad = sorted(set(c for c in plain if not (' ' <= c <= '~' or c in pixfont.EXTRA) or c in '{}\\'))
    if bad:
        errs.append('characters not allowed: %s' % ''.join(bad))
    have, used = inline(tokens), [m.group() for m in _TOK.finditer(en)]
    for t in sorted(set(used)):
        if used.count(t) > have.count(t):
            errs.append('%s used %d times, Japanese has %d' % (t, used.count(t), have.count(t)))
    if _FMT.findall(plain) != want or plain.count('%') != len(want):
        errs.append('sprintf slots %s, Japanese has %s' % (' '.join(_FMT.findall(plain)) or 'none',
                                                          ' '.join(want) or 'none'))
    body = re.sub(r'(\\n)+$', '', en) if seg_str(tokens).endswith('\\n\\n') else en  # room for buttons (51059)
    if '\\n\\n' in body:
        errs.append('use \\p for a page break')
    return errs


def warnings(tokens, en, box):
    """Layout warnings: too many lines for the box, a word wider than it, buffer overflow."""
    if en == '~':
        return []
    out = []
    if box:
        pages, jl = wrap(en, box[0]), len(jp_lines(tokens))
        n, cap = max(map(len, pages)), max(box[1], jl)
        if len(pages) > 1 or n > cap:
            out.append('%s > %d (paging not confirmed)' % ('%d pages' % len(pages) if len(pages) > 1
                                                          else '%d lines' % n, cap))
        out += ['line wider than the box: %s' % ln for p in pages for ln in p if word_px(ln) > box[0]]
    n = printed(layout(en, box)) + len(tail(tokens))
    if n > EXPAND_MAX:
        out.append('~%d bytes printed > %d' % (n, EXPAND_MAX))
    return out
