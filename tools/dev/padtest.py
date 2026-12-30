"""padtest.py: runs two patches of the built program (vwf.full_stops, vwf.pad) in an emulated CPU."""
import json, os, struct
from wraptest import mu, exe, A, wide            # loads the built program; its own test runs first
from unicorn.mips_const import *
import names, pixfont, vwf

GP, SP, BUF, SRC = 0x800dfa90, 0x801f8000, 0x801f4000, 0x801f5000


def run(start, stop, **regs):
    for r, v in dict(regs, GP=GP, SP=SP).items():
        mu.reg_write(globals()['UC_MIPS_REG_' + r], v)
    mu.emu_start(start, stop, count=200000)


def text_at(a):
    return bytes(mu.mem_read(A(a), 512)).split(b'\0')[0]


bad = 0
for s, want in ((b'raise you to Cmdr..', b'raise you to Cmdr.'), (b'to Sr.Eld.. Let this', b'to Sr.Eld. Let this'),
                (b'still only Cmdr....', b'still only Cmdr....'[:-1]), (b'I see... So.', b'I see... So.'), (b'...', b'...'),
                (b'a.. b.. c...', b'a. b. c...'), (b'', b''), (b'No dots', b'No dots'), (b'to Captain.\nNext..', b'to Captain.\nNext.')):
    mu.mem_write(A(vwf.MESSAGE), s + b'\0' + b'\xcc' * 40)
    mu.mem_write(0, bytes(16))
    run(vwf.MESSAGE_END, vwf.MESSAGE_END + 8)
    got = text_at(vwf.MESSAGE)
    if got != want:
        bad += 1; print('full_stops', s, got)
n = 0
cs = [c for r in names.rows('castles') for c in (r['en'], r.get('alt')) if c]
for load, _, call, px in vwf.PADDED:
    for c in cs + ['Matsudaira Motoyasu', 'Tachibanayama Castle', '']:
        d = pixfont.encode(c)
        mu.mem_write(A(SRC), d + b'\0'); mu.mem_write(A(BUF), b'\xcc' * 256)
        w = struct.unpack_from('<I', exe, call - vwf.EXE_BASE)[0]
        run(0x80000000 | (w & 0x3ffffff) << 2, 0x801f2000, A0=BUF, A1=px, A2=SRC, RA=0x801f2000)
        got = text_at(BUF); n += 1
        body, cell = got[:-3], got[-3:]
        room = px - wide(d)
        ok = body.startswith(d) and set(body[len(d):]) <= {vwf.WIDE_SPACE} and max(room, 0) <= 8 * (len(body) - len(d)) < max(room, 0) + 8
        if not ok or cell != bytes([vwf.CELL_CODE, 0x40 | px >> 6, 0x40 | px & 63]):
            bad += 1; print('pad', c, got)
print('padtest: 9 messages, %d names, %d bad' % (n, bad))
