"""Icon calls (0x800502d4 / 0x800502e4: icon, column, line) with the message shown next, against the {B} of the text."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, 'tools')
import disasm, tl, text
JAL = lambda t: 0x0c000000 | (t & 0xfffffff) >> 2
SET = {JAL(0x800502d4): 1, JAL(0x800502e4): 2}
SHOW = {JAL(a): hex(a) for a in (0x8004fdac, 0x8004fe3c, 0x80045920, 0x80045ab4, 0x80045ae0, 0x80045b14, 0x80045b5c)}


def const(d, o, reg):
    """Value of a0-a2 at the call at o (delay slot, then backwards)."""
    for p in [o + 4] + list(range(o - 4, max(o - 80, 0), -4)):
        w = disasm.W(d, p)
        op, rs, rt, im = w >> 26, w >> 21 & 31, w >> 16 & 31, w & 0xffff
        if op in (9, 13) and rt == reg and rs == 0:
            return im
        if op == 0 and w & 0x3f in (0x21, 0x25) and w >> 11 & 31 == reg and not rs and not rt:
            return 0
        if op in (9, 13, 35, 37, 15) and rt == reg or op == 0 and w >> 11 & 31 == reg:
            return None
        if op == 3 and p != o + 4:
            return None


def main():
    jp, seen = {}, {}
    for b in (*range(0, 50), 51, 52, 53):
        if b in tl.load():
            for k, seg in tl.jp_block(b).items():
                jp[k] = text.seg_str(seg)
    for n, (d, b) in disasm.L.items():
        pend = []
        for o in range(0, len(d) - 3, 4):
            w = disasm.W(d, o)
            if w in SET:
                pend.append((SET[w], hex(o + b), *(const(d, o, r) for r in (4, 5, 6))))
            elif w in SHOW and pend:
                m = const(d, o, 4)
                seen.setdefault(m, []).append((n, hex(o + b), SHOW[w], pend))
                pend = []
    for m, l in seen.items():
        have = [(k, s) for k, s in jp.items() if k[0] == m]
        nb = sum(s.count('{B}') for _, s in have)
        want = max(len(x[3]) for x in l)
        print(m, 'OK' if nb == want else 'DIFF', nb, l, '' if nb == want else have)
    print('--- {B} without a call')
    for k, s in jp.items():
        if '{B}' in s and k[0] not in seen:
            print(k, s)


main()
