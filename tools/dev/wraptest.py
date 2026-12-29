"""wraptest.py: runs the patched 0x8005705c (vwf.wrap_copy) of the built program over every biography, wrapped and unwrapped."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import iso, pixfont, setup, text, tl
from unicorn import *
from unicorn.mips_const import *

def program():
    img = open(os.path.join(setup.ROOT, 'build', setup.STEM + '_en_track01.bin'), 'rb')
    n = os.path.getsize(os.path.join(setup.ROOT, 'extract/SLPM_861.94'))
    clean = open(os.path.join(setup.ROOT, 'extract/SLPM_861.94'), 'rb').read(2048)
    for lba in range(16, 2000):
        img.seek(lba * 2352 + 24)
        if img.read(2048)[:0x800] == clean:
            out = b''
            for i in range((n + 2047) // 2048):
                img.seek((lba + i) * 2352 + 24); out += img.read(2048)
            return out[:n]
    raise SystemExit('program not found')

exe = program()
mu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_LITTLE_ENDIAN)
mu.mem_map(0, 0x200000)
mu.mem_write(0x10000, exe[0x800:])
SRC, DST, STOP = 0x1f0000, 0x1f1000, 0x1f2000
A = lambda a: a - 0x80000000 if a >= 0x80000000 else a

def run(data, cols):
    mu.mem_write(SRC, data + b'\0'); mu.mem_write(DST, b'\xcc' * 1024)
    for r, v in ((UC_MIPS_REG_A0, 0x80000000 | SRC), (UC_MIPS_REG_A1, 0x80000000 | DST), (UC_MIPS_REG_A2, cols), (UC_MIPS_REG_RA, 0x80000000 | STOP)):
        mu.reg_write(r, v)
    mu.emu_start(0x8005705c, 0x80000000 | STOP, count=200000)
    out = bytes(mu.mem_read(DST, 1024))
    return out[:out.index(0)], mu.reg_read(UC_MIPS_REG_V0)

adv = {pixfont.encode(c)[0]: a for c, (_, a) in pixfont.glyphs().items()}
wide = lambda ln: sum(adv.get(c, 8) for c in ln)
en, bad, n, over = tl.load_tls(), 0, 0, 0
for b in range(2, 14):
    for (i, _), e in en[b].items():
        if i % 2 == 0: continue
        n += 1
        d = pixfont.encode(text.layout(e, text.BOX[b]))
        out, lines = run(d, 36)
        if out != d or lines != d.count(b'\n') + 1:
            bad += 1; print('changed', i, out)
        flat = pixfont.encode(e.replace('\\n', ' '))
        out, lines = run(flat, 36)
        if out.replace(b'\n', b' ') != flat or lines != out.count(b'\n') + 1: bad += 1; print('lost text', i, out)
        if max(map(wide, out.split(b'\n'))) > 36 * 8 + 8 + 8: bad += 1; print('too wide', i)
        over += lines > 4
print(run(b'\x1b\x48\x31abc \x1a\x4bzz', 36), n, 'biographies,', bad, 'errors;', over, 'over 4 lines when unwrapped')
