"""DATA/MESSAGE.NB7 + DATA/MESSAGE2.NB7: blocks of message entries, the block tables in the
program, and the entry grammar.

File = blocks, each on a 2 KB boundary (zero padding). The program holds the byte size of every
block (SIZES, u32 x 43) and its byte offset (OFFSETS, u32 x 45: every file's list ends with the
end offset). Block = u16 n, n u16 offsets (from the block start), then the entries.
Message id = block * 1000 + index. MESSAGE2 blocks are 50-53; block 50 = a copy of block 0.

Entry = bytecode. Bytes >= 0x20 are text (Shift-JIS kanji, half-width kana = hiragana, ASCII):
  01 'C'/'J' u16   call / jump to another message       01 'S' expr   select
  01 'I' conds     if                                   02 ...        expression (value printed)
  05 05 05         end of a part (parts of I / S follow each other)
  0A newline       1B x  mode switch (K H k; C + colour digit)
Expression = term (03 op term)*; condition = expression (04 op expression)?; conds joined by 06 op.
"""
import os, struct, sys

NAMES = ('DATA/MESSAGE.NB7', 'DATA/MESSAGE2.NB7')
EXE = 'SLPM_861.94'
EXE_BASE = 0x80010000 - 0x800      # va - file offset
SIZES = 0x800CFC30
OFFSETS = 0x800CFCDC
COUNT = (39, 4)                    # blocks per file
FIRST = (0, 50)                    # first block number of each file
ALIGN = 2048
BLOCK0_MAX = 0x1E8F                # slot of block 0 in the 64 KB message window (0x8014c218)
BLOCK_MAX = 0x10000 - BLOCK0_MAX   # rest of the window: the current block


def tables(exe):
    """-> [(sizes, offsets incl. end)] per file."""
    s, o, out = SIZES - EXE_BASE, OFFSETS - EXE_BASE, []
    for n in COUNT:
        out.append((list(struct.unpack_from('<%dI' % n, exe, s)), list(struct.unpack_from('<%dI' % (n + 1), exe, o))))
        s, o = s + 4 * n, o + 4 * (n + 1)
    return out


def set_tables(exe, tabs):
    s, o = SIZES - EXE_BASE, OFFSETS - EXE_BASE
    for n, (sizes, offs) in zip(COUNT, tabs):
        assert len(sizes) == n and len(offs) == n + 1 and not any(x % ALIGN for x in offs)
        struct.pack_into('<%dI' % n, exe, s, *sizes)
        struct.pack_into('<%dI' % (n + 1), exe, o, *offs)
        s, o = s + 4 * n, o + 4 * (n + 1)


def parse_block(data):
    """Block bytes (exact size) -> list of entry bytes."""
    n = struct.unpack_from('<H', data, 0)[0]
    offs = struct.unpack_from('<%dH' % n, data, 2) + (len(data),)
    assert offs[0] == 2 + 2 * n and list(offs) == sorted(offs), 'entry offsets'
    return [data[offs[i]:offs[i + 1]] for i in range(n)]


def build_block(ents):
    out = bytearray(struct.pack('<H', len(ents)) + bytes(2 * len(ents)))
    for i, e in enumerate(ents):
        if len(out) > 0xFFFF:
            raise ValueError('block offset %d > 64 KB' % len(out))
        struct.pack_into('<H', out, 2 + 2 * i, len(out))
        out += e
    return bytes(out)


def parse(files, exe):
    """files: [MESSAGE, MESSAGE2] bytes -> {block number: [entry bytes]}"""
    out = {}
    for data, first, (sizes, offs) in zip(files, FIRST, tables(exe)):
        for i, size in enumerate(sizes):
            out[first + i] = parse_block(data[offs[i]:offs[i] + size])
    return out


def build(blocks, clean, exe):
    """-> ([file bytes], tables). clean = the clean files, exe = clean program: an unchanged
    block keeps its padding bytes and an unchanged tail is kept (byte-identical rebuild)."""
    files, tabs = [], []
    for data, first, (sizes, offs) in zip(clean, FIRST, tables(exe)):
        out, ns, no = bytearray(), [], []
        for i in range(len(sizes)):
            old = data[offs[i]:offs[i + 1]]
            blk = build_block(blocks[first + i])
            no.append(len(out))
            ns.append(len(blk))
            out += old if old[:sizes[i]] == blk else blk + bytes(-len(blk) % ALIGN)
        no.append(len(out))
        out += data[offs[-1]:]
        files.append(bytes(out))
        tabs.append((ns, no))
    return files, tabs


# ---- entry grammar ----
class GrammarError(ValueError):
    pass


def _digits(e, i):
    j = i
    while j < len(e) and j - i < 10 and 0x30 <= e[j] <= 0x39:
        j += 1
    return j


def _obj(e, i):
    """Object reference with an optional nested object."""
    if e[i] == 0x0B:
        return _sub(e, i + 1)
    return i + 2 if e[i] == 0x0C else i + 1


def _sub(e, i):
    return _obj(e, i + 1) if e[i] == 2 else i + 1


def _term(e, i):
    c = e[i]
    if c == 2:
        a, i = e[i + 1], i + 2
        if a < 0x0B:
            return _obj(e, i)
        if a < 0x10:
            return i + 1
        if a < 0x15:
            return _sub(e, i)
        if a < 0x1F:
            return i
        if a < 0x21:
            return _expr(e, i)
        if a < 0x26:
            return i + 4
        if a == 0x28:
            return i + 2
        if a < 0x30:
            return i
        raise GrammarError('operand %02x at %d' % (a, i))
    if c == 0x25:
        return _digits(e, i + 1)
    if 0x30 <= c <= 0x39:
        return _digits(e, i)
    raise GrammarError('term byte %02x at %d' % (c, i))


def _expr(e, i):
    i = _term(e, i)
    while i < len(e) and e[i] == 3:
        i = _term(e, i + 2)
    return i


def _conds(e, i):
    while True:
        i = _expr(e, i)
        if i < len(e) and e[i] == 4:
            i = _expr(e, i + 2)
        if i >= len(e) or e[i] != 6:
            return i
        i += 2


def tokens(e):
    """Entry bytes -> [(kind, bytes)]: 'text', 'call', 'print', 'mode', 'struct'
    (jump, select, if) and 'end' (05 05 05)."""
    out, i, text = [], 0, bytearray()

    def code(j, kind):
        if text:
            out.append(('text', bytes(text)))
            text.clear()
        out.append((kind, e[i:j]))
        return j
    while i < len(e):
        c = e[i]
        if c >= 0x20 or c == 0x0A:
            n = 2 if (0x81 <= c <= 0x9F or 0xE0 <= c <= 0xFC) else 1
            text += e[i:i + n]
            i += n
        elif c == 1:
            k = e[i + 1]
            if k in b'CJ':
                i = code(i + 4, 'call' if k == 0x43 else 'struct')
            elif k == 0x53:
                i = code(_expr(e, i + 2), 'struct')
            elif k == 0x49:
                i = code(_conds(e, i + 2), 'struct')
            else:
                raise GrammarError('01 %02x at %d' % (k, i))
        elif c == 2:
            i = code(_expr(e, i), 'print')
        elif c == 5:
            if e[i:i + 3] != b'\5\5\5':
                raise GrammarError('05 at %d' % i)
            i = code(i + 3, 'end')
        elif c == 0x1B:
            i = code(i + (3 if e[i + 1] == 0x43 else 2), 'mode')
        else:
            raise GrammarError('control %02x at %d' % (c, i))
    if text:
        out.append(('text', bytes(text)))
    if b''.join(v for _, v in out) != e:
        raise GrammarError('operand runs past the end')
    return out


def _selftest():
    from collections import Counter
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    rd = lambda n: open(os.path.join(root, 'extract', n), 'rb').read()
    exe, files = rd(EXE), [rd(n) for n in NAMES]
    blocks = parse(files, exe)
    bad, kinds, ctl, noend, badtext = 0, Counter(), Counter(), 0, 0
    for b, ents in blocks.items():
        for i, e in enumerate(ents):
            try:
                t = tokens(e)
            except (GrammarError, IndexError) as x:
                bad += 1
                if bad <= 20:
                    print('error', b * 1000 + i, x, e.hex(' ')[:200])
                continue
            noend += bool(e) and t[-1][0] != 'end'
            for k, v in t:
                kinds[k] += 1
                if k in ('mode', 'struct'):
                    ctl[v[:2]] += 1
                if k == 'text':
                    try:
                        v.decode('cp932')
                    except UnicodeDecodeError:
                        badtext += 1
                        if badtext <= 10:
                            print('undecodable', b * 1000 + i, v.hex(' '))
    print('blocks %d entries %d errors %d; entries without end %d; bad text %d' % (
        len(blocks), sum(map(len, blocks.values())), bad, noend, badtext), dict(kinds), dict(ctl))
    out, tabs = build(blocks, files, exe)
    e2 = bytearray(exe)
    set_tables(e2, tabs)
    print('rebuild identical:', out == files and bytes(e2) == exe, '| block 50 == 0:', blocks[50] == blocks[0],
          '| tail', [len(d) - t[1][-1] for d, t in zip(files, tables(exe))])


if __name__ == '__main__':
    _selftest()
