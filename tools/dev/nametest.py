"""Run the patched name getters of the built program in a CPU simulator over every person, castle, treasure and office
of the 11 SNDATA files, plus all generated names, and compare with tl/names. Also: the untouched getters of the RAW
callers, the list cell cut and the princess getter."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_LITTLE_ENDIAN
from unicorn import mips_const as M
import iso, names, namehook as H, pixfont, setup

built = iso.Disc(sys.argv[1] if len(sys.argv) > 1 else os.path.join(setup.ROOT, 'build', setup.STEM + '_en_track01.bin'))
exe = built.file(iso.EXE_NAME, built.records())
clean = iso.Disc(setup.CLEAN)
recs = clean.records()
sn = [clean.file(n, recs) for n in names.SN]
T = names.load(clean.file(iso.EXE_NAME, recs), sn)
uc = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_LITTLE_ENDIAN)
uc.mem_map(0, 0x200000)                       # KSEG0 0x80000000 is translated to 0 by the MMU model
uc.mem_write(0x10000, exe[0x800:])
REC, STOP, SP = 0x801f0000, 0x801e0000, 0x801ef000
w = lambda a, b: uc.mem_write(a & 0x1fffffff, b)


def r(a):
    return bytes(uc.mem_read(a & 0x1fffffff, 80)).split(b'\0')[0]


def call(fn, a0, a1=0, **regs):
    for k, v in dict(gp=0x800dfa90, sp=SP, ra=STOP, a0=a0, a1=a1, **regs).items():
        uc.reg_write(getattr(M, 'UC_MIPS_REG_' + k.upper()), v)
    keep = {k: uc.reg_read(getattr(M, 'UC_MIPS_REG_S%d' % k)) for k in range(8)}
    uc.emu_start(fn, STOP, count=20000)
    assert uc.reg_read(M.UC_MIPS_REG_PC) & 0xffffffff == STOP, 'no return from %x' % fn
    assert uc.reg_read(M.UC_MIPS_REG_SP) & 0xffffffff == SP
    assert keep == {k: uc.reg_read(getattr(M, 'UC_MIPS_REG_S%d' % k)) for k in range(8)}
    return uc.reg_read(M.UC_MIPS_REG_V0) & 0xffffffff


def record(f, g):
    w(REC, bytes(0x5c))
    w(REC, f), w(REC + 7, g), w(REC + 14, f + g)


bad = n = 0


def check(what, have, want):
    global bad, n
    n += 1
    if have != pixfont.encode(want):
        bad += 1
        print('BAD', what, have, want)


fam, giv = names.table(sn, names.PEOPLE), names.table(sn, (names.PEOPLE[0] + 8,) + names.PEOPLE[1:])
for row in names.rows('officers'):
    for k in range(11):
        f, g = fam[row['id']][k], giv[row['id']][k]
        en = row.get('s%d' % (k + 1), row['en'])
        record(f, g)
        check('family', r(call(H.SUR, REC)), en[0])
        check('given', r(call(H.GIV, REC)), en[1])
        check('full', r(call(H.FULL, REC)), ' '.join(en))
for a, b in (('first', 'end'), ('first2', 'end2')):
    for f, ef in T[a].items():
        for g, eg in T[b].items():
            record('農民'.encode('cp932'), f + g)
            check('generated', r(call(H.FULL, REC)), 'Peasant ' + ef + eg)
record('姫'.encode('cp932'), '茜'.encode('cp932'))
check('full', r(call(H.FULL, REC)), 'Princess Akane')
print('princess getter:', r(call(0x80016720, REC)))
record('謎'.encode('cp932'), '男'.encode('cp932'))
assert call(H.FULL, REC) == REC + 14 and call(H.SUR, REC) == REC and call(H.GIV, REC) == REC + 7
w(REC, bytes(0x5c))
assert r(call(H.FULL, REC)) == b''
for t, fn in (('treasure', H.TREASURE), ('office', H.OFFICE)):
    for k, en in T[t].items():
        w(REC, k + b'\0')
        check(t, r(call(fn, REC)), en)
# RAW callers' targets return the record itself
for fn, sites in H.RAW.items():
    for name, va in sites:
        if name == 'prog':
            t = (struct.unpack_from('<I', exe, va - names.EXE_BASE)[0] & 0x3ffffff) << 2 | 0x80000000
            record(b'\x90\xd0', b'\x92\x6a')
            if fn != H.CASTLE:
                assert call(t, REC) in (REC, REC + 7, REC + 14), hex(va)
print('%d checks, %d bad' % (n, bad))
sys.exit(bad > 0)
