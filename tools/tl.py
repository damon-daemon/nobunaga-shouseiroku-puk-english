"""Translation files for the message blocks: show, apply, check, stats; used by build.py.

tl/msg/BB.txt holds the English (no Japanese) of block BB, one entry per segment (text.py):

    # comment (a line starting with #)
    @<id>            segment 0 of message <id> (= block * 1000 + index)
    @<id>.<n>        segment n (an entry holds alternatives, one segment each)
    English text, possibly over several physical lines (joined with spaces).

Inline syntax: see text.py. Block 50 is a copy of block 0 (its calls + 50000) and is built from it.
Translation memory: a segment without English takes the English of a segment with the same Japanese
(explicit English always wins).

usage:
    tl.py show  BB [from] [to] [--todo]   # Japanese segments (from/to = entry indexes)
    tl.py apply BB batch.txt              # validate a batch, merge it into tl/msg/BB.txt
    tl.py check [BB]                      # validate everything in tl/ (and the block sizes)
    tl.py stats
"""
import os, re, struct, sys

sys.path.insert(0, os.path.dirname(__file__))
import msgfile, setup, text

TL_MSG = os.path.join(setup.TL, 'msg')
COPY = 50                              # block 50 = block 0
_REC = re.compile(r'@(\d+)(?:\.(\d+))?\s*$')
_JP = {}


def load():
    """{block: [entry bytes]} of the clean game (extract/ or the clean disc)."""
    if not _JP:
        src = [os.path.join(setup.ROOT, 'extract', n) for n in (*msgfile.NAMES, msgfile.EXE)]
        if all(map(os.path.exists, src)):
            *files, exe = [open(p, 'rb').read() for p in src]
        else:
            import iso
            disc = iso.Disc(setup.CLEAN)
            recs = disc.records()
            *files, exe = [disc.file(n, recs) for n in (*msgfile.NAMES, iso.EXE_NAME)]
        _JP.update(msgfile.parse(files, exe))
    return _JP


def block_no(s):
    if not s.isdigit() or int(s) not in load() or int(s) == COPY:
        sys.exit('no translatable block %r' % s)
    return int(s)


def blocks():
    return [b for b in load() if b != COPY]


def jp_block(b):
    """{(id, n): segment tokens} of block b."""
    return {(b * 1000 + i, n): seg for i, e in enumerate(load()[b]) for n, seg in enumerate(text.segments(e))}


def box(k):
    b, i = divmod(k[0], 1000)
    return text.box_of(b, i, load()[b])


# ---------------------------------------------------------------- tl files
def tl_path(b):
    return os.path.join(TL_MSG, '%02d.txt' % b)


def parse_tl(path):
    """-> {(id, n): English}"""
    out, k, buf = {}, None, []

    def flush():
        if k is not None:
            out[k] = ' '.join(x.strip() for x in buf if x.strip())
    if not os.path.exists(path):
        return out
    for ln in open(path, encoding='utf-8'):
        ln = ln.rstrip('\n')
        if ln.startswith('#'):
            continue
        m = _REC.match(ln)
        if m:
            flush()
            k, buf = (int(m.group(1)), int(m.group(2) or 0)), []
            if k in out:
                raise ValueError('%s: @%d.%d twice' % (path, *k))
        elif k is not None:
            buf.append(ln)
        elif ln.strip():
            raise ValueError('%s: text before the first @ line: %r' % (path, ln))
    flush()
    return out


def write_tl(b, recs):
    os.makedirs(TL_MSG, exist_ok=True)
    with open(tl_path(b), 'w', encoding='utf-8') as f:
        for mid, n in sorted(recs):
            f.write('@%d%s\n%s\n\n' % (mid, '.%d' % n if n else '', recs[(mid, n)]))


def load_tls():
    return {b: parse_tl(tl_path(b)) for b in blocks()}


def memory(tls):
    """{Japanese string: English} from every explicit segment (not from emptied grammar fragments: the same
    word can be a whole line elsewhere)."""
    tm = {}
    for b, recs in tls.items():
        jp = jp_block(b) if recs else {}
        for k, en in recs.items():
            if k in jp and en != '~':
                tm.setdefault(text.seg_str(jp[k]), en)
    return tm


# ---------------------------------------------------------------- build
def copy_entry(e):
    """Block 0 entry -> its block 50 copy (call / jump ids + 50000)."""
    return b''.join(v[:2] + struct.pack('<H', text.call_id(v) + COPY * 1000) if v[:2] in (b'\x01C', b'\x01J') else v
                    for _, v in msgfile.tokens(e))


def english_blocks(tls=None, reuse=True):
    """-> ({block: [entry bytes]} with the English segments, translated count, errors).
    reuse: fill gaps from the translation memory."""
    tls = tls if tls is not None else load_tls()
    tm = memory(tls) if reuse else {}
    out, errs, done = {}, [], 0
    for b, ents in load().items():
        if b == COPY:
            continue
        en_b, new, seen = tls.get(b, {}), [], set()
        for i, e in enumerate(ents):
            its, n = text.items(e), 0
            for j, (kind, v) in enumerate(its):
                if kind != 'seg':
                    continue
                k = (b * 1000 + i, n)
                n += 1
                seen.add(k)
                en = en_b.get(k, tm.get(text.seg_str(v)))
                if en is None:
                    continue
                es = text.check(v, en)
                errs += ['@%d.%d: %s' % (*k, x) for x in es]
                if not es:
                    its[j] = ('code', text.guard(its[j - 1][1] if j else b'', text.encode(v, en, box(k), k[0] // 1000 in text.TUTORIAL)))
                    done += 1
            new.append(text.join(its))
            if new[-1] != e and text.structure(new[-1]) != text.structure(e):
                errs.append('@%d: the English changes the entry structure' % (b * 1000 + i))
        errs += ['@%d.%d: no such segment' % k for k in en_b if k not in seen]
        out[b] = new
    out[COPY] = [copy_entry(e) for e in out[0]]
    for b, ents in out.items():
        n, cap = len(msgfile.build_block(ents)), msgfile.BLOCK0_MAX if b == 0 else msgfile.BLOCK_MAX
        if n > cap:
            errs.append('block %d: %d bytes > %d' % (b, n, cap))
    return {b: out[b] for b in load()}, done, errs


# ---------------------------------------------------------------- commands
def legend(c, tm, tls, depth=0):
    """What call c prints: its alternatives (English if translated); an entry without text of its own
    shows where it branches."""
    b, i = divmod(c, 1000)
    if b not in load() or i >= len(load()[b]):
        return '?'
    alts = [tls.get(b, {}).get((c, n)) or tm.get(text.seg_str(t), text.seg_str(t))
            for n, t in enumerate(text.segments(load()[b][i]))]
    if alts:
        return ' | '.join(alts)
    if depth > 1:
        return '?'
    toks = msgfile.tokens(load()[b][i])
    outs = dict.fromkeys(text.call_id(v) for _, v in toks if v[:2] in (b'\x01C', b'\x01J'))
    if not outs:
        return 'a name/value: ' + ' | '.join(dict.fromkeys('{%s}' % v.hex() for k, v in toks if k == 'print'))
    return 'branches to ' + ', '.join('C%d = %s' % (o, legend(o, tm, tls, depth + 1)[:60]) for o in outs)


def show(b, a=0, z=None, todo=False):
    tls = load_tls()
    tm = memory(tls)
    calls = set()
    for (mid, n), toks in jp_block(b).items():
        if mid % 1000 < a or (z is not None and mid % 1000 > z):
            continue
        s = text.seg_str(toks)
        if todo and ((mid, n) in tls[b] or s in tm):
            continue
        print('@%d%s\n%s\n' % (mid, '.%d' % n if n else '', s))
        calls.update(text.call_id(v) for k, v in toks if k == 'call')
    if calls:
        print('# calls:')
        for c in sorted(calls):
            print('#   {C%d} = %s' % (c, legend(c, tm, tls)[:240]))


def warn(k, toks, en):
    for w in text.warnings(toks, en, box(k)):
        print('warning @%d.%d: %s' % (*k, w))


def apply(b, batch):
    jp, new, errs = jp_block(b), parse_tl(batch), []
    for k, en in new.items():
        errs += ['@%d.%d: %s' % (*k, x) for x in (text.check(jp[k], en) if k in jp else ['no such segment'])]
    if errs:
        sys.exit('\n'.join(errs) + '\n%d errors, nothing written' % len(errs))
    for k, en in new.items():
        warn(k, jp[k], en)
    recs = parse_tl(tl_path(b))
    recs.update(new)
    write_tl(b, recs)
    print('block %d: %d segments merged (%d in file)' % (b, len(new), len(recs)))


def check(only=None):
    tls = load_tls()
    for b, recs in tls.items():
        if recs and only in (None, b):
            jp = jp_block(b)
            for k, en in sorted(recs.items()):
                if k in jp and en:
                    warn(k, jp[k], en)
    _, done, errs = english_blocks(tls)
    print('\n'.join(errs + ['%d segments translated, %d errors' % (done, len(errs))]))
    return not errs


def stats():
    tls = load_tls()
    tm, tot, done = memory(tls), 0, 0
    for b in blocks():
        jp = jp_block(b)
        d = sum(k in tls[b] or text.seg_str(t) in tm for k, t in jp.items())
        tot, done = tot + len(jp), done + d
        print('%02d: %5d / %5d' % (b, d, len(jp)))
    print('all: %5d / %5d (%.1f%%)' % (done, tot, 100.0 * done / tot))


def main():
    a = sys.argv[1:]
    nums = [x for x in a[1:] if not x.startswith('--')]
    if a[:1] == ['show'] and nums:
        show(block_no(nums[0]), *map(int, nums[1:3]), todo='--todo' in a)
    elif a[:1] == ['apply'] and len(nums) == 2:
        apply(block_no(nums[0]), nums[1])
    elif a[:1] == ['check']:
        sys.exit(0 if check(block_no(nums[0]) if nums else None) else 1)
    elif a[:1] == ['stats']:
        stats()
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
